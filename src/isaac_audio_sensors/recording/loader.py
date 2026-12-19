"""Checked, incremental loading for finalized dataset sessions.

Record payloads are not opened by :meth:`SessionDataset.open`.  Each shard is
verified once, when iteration or an audio read first enters it, and JSONL
records are then reconstructed one line at a time.  Setting
``verify_checksums=False`` skips SHA-256 work for large trusted-data fast
paths; marker, size, header, record, join, and episode checks remain enabled.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np

from isaac_audio_sensors.core.exceptions import OptionalDependencyUnavailable
from isaac_audio_sensors.core.io.traces import frame_from_trace_dict
from isaac_audio_sensors.core.types import (
    AudioSensorFrame,
    AudioTimeWindow,
    MicrophoneSignalBlock,
)
from isaac_audio_sensors.recording import _shards
from isaac_audio_sensors.recording._intervals import sample_range, variable_intervals
from isaac_audio_sensors.recording._records import (
    DatasetLayoutError,
    canonical_configuration_bytes,
    configuration_sha256,
    parse_dataset_frame_record,
)
from isaac_audio_sensors.recording._shards import (
    classify_session_lifecycle,
    verify_shard_completion,
)
from isaac_audio_sensors.recording.constants import DATASET_MANIFEST_SCHEMA_VERSION
from isaac_audio_sensors.recording.manifest import (
    AudioDatasetManifest,
    EpisodeRecord,
    ShardRecord,
)
from isaac_audio_sensors.recording.serialization import read_dataset_manifest
from isaac_audio_sensors.recording.truth import AnnotationRecord, FrameTruth

_ROOT_ENTRIES = frozenset(
    {"manifest.json", "config", "calibration", "shards", "_staging"}
)
_WAV_HEADER_BYTES = 44
_FLOAT32_BYTES = 4


if sys.version_info >= (3, 11):
    _loaded_frame_dataclass = dataclass(frozen=True, slots=True, weakref_slot=True)
else:
    _loaded_frame_dataclass = dataclass(frozen=True)


@_loaded_frame_dataclass
class LoadedFrame:
    """One typed frame and its authoritative shard-audio join."""

    dataset_frame_index: int
    episode_id: str
    audio_start_sample: int
    audio_end_sample: int
    frame: AudioSensorFrame
    shard_id: str
    line_number: int
    truth: FrameTruth | None = None
    annotations: tuple[AnnotationRecord, ...] = ()
    episode_sample_range: tuple[int, int] | None = None
    _session_root: Path | None = field(default=None, repr=False, compare=False)


class SessionDataset:
    """Read-only checked access to one finalized dataset session."""

    def __init__(
        self,
        session_root: Path,
        manifest: AudioDatasetManifest,
        shards: tuple[ShardRecord, ...],
        *,
        lifecycle_state: str,
        verify_checksums: bool,
        configuration: dict[str, Any],
    ) -> None:
        self.session_root = session_root.resolve()
        self.manifest = manifest
        self.lifecycle_state = lifecycle_state
        self.verify_checksums = verify_checksums
        self.configuration = configuration
        self._shards = shards
        self._shards_by_id = {shard.shard_id: shard for shard in shards}
        self._verified_markers: dict[str, dict[str, Any]] = {}
        self._max_overlap_samples = _shards._find_overlap(configuration)

    @classmethod
    def open(
        cls,
        session_root: str | Path,
        *,
        allow_incomplete: bool = False,
        verify_checksums: bool = True,
    ) -> SessionDataset:
        """Open metadata without reading any JSONL or audio record payload."""

        if not isinstance(allow_incomplete, bool):
            raise TypeError("allow_incomplete must be a bool.")
        if not isinstance(verify_checksums, bool):
            raise TypeError("verify_checksums must be a bool.")
        root = Path(session_root)
        if root.is_symlink():
            raise DatasetLayoutError(
                f"session {root}: session root may not be a symlink."
            )
        if not root.is_dir():
            raise DatasetLayoutError(
                f"session {root}: session root is not a directory."
            )
        _shards._reject_symlinks(root)
        unknown = sorted(
            path.name for path in root.iterdir() if path.name not in _ROOT_ENTRIES
        )
        if unknown:
            raise DatasetLayoutError(f"session {root}: unknown root entries {unknown}.")

        manifest_path = root / "manifest.json"
        if not manifest_path.exists():
            lifecycle = classify_session_lifecycle(root)
            if lifecycle == "in-progress-or-aborted":
                raise DatasetLayoutError(
                    f"session {root}: in-progress or aborted session."
                )
        payload = _read_json_object(manifest_path, f"session {root} file manifest.json")
        version = payload.get("schema_version", "<missing>")
        if version != DATASET_MANIFEST_SCHEMA_VERSION:
            raise DatasetLayoutError(
                f"session {root} file manifest.json: schema_version {version!r}; "
                f"expected {DATASET_MANIFEST_SCHEMA_VERSION!r}.",
                code="unknown_version",
                location=f"session {root} file manifest.json",
            )
        try:
            manifest = read_dataset_manifest(manifest_path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise DatasetLayoutError(
                f"session {root} file manifest.json: invalid manifest: {exc}",
                code="invalid_manifest",
                location=f"session {root} file manifest.json",
            ) from exc

        lifecycle = classify_session_lifecycle(root)
        if lifecycle == "in-progress-or-aborted":
            raise DatasetLayoutError(
                f"session {root}: in-progress or aborted session.",
                code="lifecycle_violation",
                location=f"session {root}",
            )
        if lifecycle == "finalized-incomplete" and not allow_incomplete:
            raise DatasetLayoutError(
                f"session {root}: finalized-incomplete session refused.",
                code="lifecycle_violation",
                location=f"session {root}",
            )
        if manifest.runtime_profile != "waveform_fidelity":
            raise DatasetLayoutError(
                f"session {root} file manifest.json: unsupported runtime profile "
                "for dataset layout v1."
            )

        for ordinal, episode in enumerate(manifest.episodes):
            expected = f"episode_{ordinal:05d}"
            if episode.episode_id != expected:
                raise DatasetLayoutError(
                    f"session {root} episode {episode.episode_id}: expected {expected}."
                )
        for ordinal, shard in enumerate(manifest.shards):
            expected = f"shard_{ordinal:05d}"
            if shard.shard_id != expected:
                raise DatasetLayoutError(
                    f"session {root} shard {shard.shard_id}: expected {expected}."
                )
            if lifecycle == "complete" and shard.completion_state != "complete":
                raise DatasetLayoutError(
                    f"session {root} shard {shard.shard_id}: complete session "
                    "lists an incomplete shard."
                )

        configuration = _read_configuration(root, manifest)
        shards = tuple(
            shard for shard in manifest.shards if shard.completion_state == "complete"
        )
        _check_shard_directory_inventory(root, manifest.shards)
        _check_calibration_reference(root, manifest)
        return cls(
            root,
            manifest,
            shards,
            lifecycle_state=lifecycle,
            verify_checksums=verify_checksums,
            configuration=configuration,
        )

    def iter_records(self, episode_id: str | None = None) -> Iterator[LoadedFrame]:
        """Yield checked frames in exact dataset order, retaining only one record."""

        if episode_id is not None and episode_id not in {
            episode.episode_id for episode in self.manifest.episodes
        }:
            raise DatasetLayoutError(
                f"session {self.session_root} episode {episode_id}: "
                "absent from manifest."
            )
        for item in self._iter_all_records():
            if episode_id is None or item.episode_id == episode_id:
                yield item

    def iter_episodes(self) -> Iterator[tuple[EpisodeRecord, Iterator[LoadedFrame]]]:
        """Yield manifest episodes with their single-pass streamed frame iterator.

        The episode iterator shares the outer session stream and must be consumed
        before requesting the next episode.  Unconsumed frames are checked and
        drained when the outer iterator advances.
        """

        records = self._iter_all_records()
        for episode in self.manifest.episodes:
            remaining = episode.end_frame - episode.start_frame + 1

            def episode_frames(count: int = remaining) -> Iterator[LoadedFrame]:
                for _ in range(count):
                    yield next(records)

            frames = episode_frames()
            yield episode, frames
            for _ in frames:
                pass
        try:
            extra = next(records)
        except StopIteration:
            return
        raise DatasetLayoutError(
            f"session {self.session_root}: extra dataset record at frame "
            f"{extra.dataset_frame_index}."
        )

    def read_frame_audio(self, item: LoadedFrame) -> np.ndarray:
        """Read only ``item``'s half-open shard sample range."""

        if not isinstance(item, LoadedFrame):
            raise TypeError("item must be a LoadedFrame.")
        # Two rows often have identical shard names, indices and sample ranges.
        if item._session_root is not None and item._session_root != self.session_root:
            raise DatasetLayoutError("Cannot read audio for a different session.")
        if item.shard_id not in self._shards_by_id:
            raise DatasetLayoutError(
                f"session {self.session_root} shard {item.shard_id}: unknown shard "
                f"for frame {item.dataset_frame_index}."
            )
        return self.read_shard_audio(
            item.shard_id, item.audio_start_sample, item.audio_end_sample
        )

    def read_signal_block(self, item: LoadedFrame) -> MicrophoneSignalBlock:
        """Restore the observed mixture in manifest order, without supervision.

        Use a record from this session. Respect episode boundaries and reset
        markers separately from the producer's signal discontinuity flag.
        Older frames without signal metadata remain readable as raw audio.
        """
        samples = _float_pcm(self.read_frame_audio(item))
        frame = item.frame
        ids = self.manifest.channel_order
        try:
            signal = frame.diagnostics["signal"]
            if signal["amplitude_reference"] != 1.0:
                raise ValueError("Expected unit amplitude reference.")
            positions = signal["microphone_positions_m"]
            clipping = signal["channel_clipping"]
            return MicrophoneSignalBlock(
                samples=samples,
                microphone_ids=ids,
                microphone_positions_m=tuple(positions[m] for m in ids),
                channel_validity=tuple(frame.channel_validity[m] for m in ids),
                channel_clipping=tuple(clipping[m] for m in ids),
                array_id=frame.array_id,
                sample_rate_hz=frame.sample_rate_hz,
                time_window=AudioTimeWindow(
                    start_time_s=frame.start_time_s,
                    end_time_s=frame.end_time_s,
                    frame_index=frame.frame_index,
                ),
                clock_domain=signal["clock_domain"],
                discontinuity=signal["discontinuity"],
                producer_id=frame.producer_id,
                provenance=frame.provenance,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise DatasetLayoutError(
                f"Frame {item.dataset_frame_index} lacks usable signal metadata "
                f"or PCM ({exc}). Use read_frame_audio for raw samples."
            ) from exc

    def read_shard_audio(
        self, shard_id: str, start_sample: int, end_sample: int
    ) -> np.ndarray:
        """Seek-read one bounded channel-first WAV or FLAC sample window."""

        shard = self._shards_by_id.get(shard_id)
        if shard is None:
            raise DatasetLayoutError(
                f"session {self.session_root} shard {shard_id}: "
                "absent from loadable shards."
            )
        marker = self._ensure_shard(shard)
        location = f"shard {shard_id} file {marker['audio']['path']}"
        for name, value in (("start_sample", start_sample), ("end_sample", end_sample)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise DatasetLayoutError(
                    f"{location}: {name} must be a non-negative integer; got {value!r}."
                )
        if end_sample < start_sample:
            raise DatasetLayoutError(
                f"{location}: requested range [{start_sample}, {end_sample}) "
                "is inverted."
            )
        sample_count = marker["audio"]["sample_count"]
        if end_sample > sample_count:
            raise DatasetLayoutError(
                f"{location}: requested range [{start_sample}, {end_sample}) exceeds "
                f"sample_count {sample_count}."
            )
        channels = marker["audio"]["channels"]
        if start_sample == end_sample:
            return np.zeros(
                (channels, 0),
                dtype=_decoded_audio_dtype(marker["audio"]["dtype"]),
            )
        if marker["audio"]["path"] == "audio.flac":
            return _read_flac_range(
                self.session_root / "shards" / shard_id / "audio.flac",
                start_sample=start_sample,
                end_sample=end_sample,
                channels=channels,
                declared_dtype=str(marker["audio"]["dtype"]),
                location=location,
            )
        if (
            marker["audio"]["path"] != "audio.wav"
            or marker["audio"]["dtype"] != "float32"
        ):
            raise DatasetLayoutError(
                f"{location}: bounded range reads require float32 audio.wav."
            )
        path = self.session_root / "shards" / shard_id / "audio.wav"
        byte_count = (end_sample - start_sample) * channels * _FLOAT32_BYTES
        try:
            with path.open("rb") as stream:
                stream.seek(
                    _WAV_HEADER_BYTES + start_sample * channels * _FLOAT32_BYTES
                )
                payload = stream.read(byte_count)
        except OSError as exc:
            raise DatasetLayoutError(f"{location}: range read failed: {exc}") from exc
        if len(payload) != byte_count:
            raise DatasetLayoutError(
                f"{location}: truncated range payload "
                f"({len(payload)} != {byte_count} bytes)."
            )
        interleaved = np.frombuffer(payload, dtype="<f4")
        return np.ascontiguousarray(interleaved.reshape(-1, channels).T)

    def _iter_all_records(self) -> Iterator[LoadedFrame]:
        episodes = self.manifest.episodes
        expected_episode_start = 0
        for episode in episodes:
            if episode.start_frame != expected_episode_start:
                raise DatasetLayoutError(
                    f"session {self.session_root} episode {episode.episode_id}: "
                    f"start_frame {episode.start_frame} breaks episode tiling at "
                    f"frame {expected_episode_start}."
                )
            count = episode.end_frame - episode.start_frame + 1
            if len(episode.timestamps_ms) != count:
                raise DatasetLayoutError(
                    f"session {self.session_root} episode {episode.episode_id}: "
                    f"timestamps_ms length {len(episode.timestamps_ms)} != {count} "
                    f"at frame {episode.start_frame}."
                )
            reset_indices = set()
            for reset in episode.reset_markers:
                offset = reset.frame_index - episode.start_frame
                if reset.frame_index in reset_indices:
                    raise DatasetLayoutError(
                        f"episode {episode.episode_id}: duplicate reset at "
                        f"frame {reset.frame_index}."
                    )
                if reset.timestamp_ms != episode.timestamps_ms[offset]:
                    raise DatasetLayoutError(
                        f"episode {episode.episode_id}: reset timestamp mismatch "
                        f"at frame {reset.frame_index}."
                    )
                reset_indices.add(reset.frame_index)
            expected_episode_start = episode.end_frame + 1

        variable = self.configuration.get("variable_intervals", False)
        episode_end = 0
        expected_index = 0
        episode_ordinal = 0
        previous_timestamp: int | None = None
        producer_db = sqlite3.connect("")
        producer_db.execute("PRAGMA cache_size = -1024")
        producer_db.execute("PRAGMA temp_store = FILE")
        producer_db.execute(
            "CREATE TABLE producer_ids (episode_id TEXT NOT NULL, "
            "producer_frame_id TEXT NOT NULL, PRIMARY KEY "
            "(episode_id, producer_frame_id)) WITHOUT ROWID"
        )
        try:
            for shard_ordinal, shard in enumerate(self._shards):
                marker = self._ensure_shard(shard)
                expected_shard_id = f"shard_{shard_ordinal:05d}"
                if marker["shard_id"] != expected_shard_id:
                    raise DatasetLayoutError(
                        f"shard {marker['shard_id']}: expected ordinal id "
                        f"{expected_shard_id} at frame {expected_index}."
                    )
                if marker["start_frame"] != expected_index:
                    raise DatasetLayoutError(
                        f"shard {shard.shard_id}: start_frame {marker['start_frame']} "
                        f"breaks tiling at expected frame {expected_index}."
                    )
                frames_path = (
                    self.session_root / "shards" / shard.shard_id / "frames.jsonl"
                )
                shard_end = 0
                line_count = 0
                try:
                    stream = frames_path.open("rb")
                except OSError as exc:
                    raise DatasetLayoutError(
                        f"shard {shard.shard_id} file frames.jsonl: cannot open: {exc}"
                    ) from exc
                with stream:
                    for line_number, line in enumerate(stream, start=1):
                        line_count = line_number
                        location = (
                            f"shard {shard.shard_id} file frames.jsonl line "
                            f"{line_number}"
                        )
                        record = parse_dataset_frame_record(
                            line,
                            location=location,
                            sample_count=marker["audio"]["sample_count"],
                            session_root=self.session_root,
                        )
                        if record.dataset_frame_index != expected_index:
                            raise DatasetLayoutError(
                                f"{location}: dataset_frame_index "
                                f"{record.dataset_frame_index} != {expected_index}.",
                                code="index_gap",
                                location=location,
                            )
                        while (
                            episode_ordinal < len(episodes)
                            and expected_index > episodes[episode_ordinal].end_frame
                        ):
                            episode_ordinal += 1
                            previous_timestamp = None
                        if episode_ordinal >= len(episodes):
                            raise DatasetLayoutError(
                                f"session {self.session_root}: extra dataset record "
                                f"at frame {expected_index} ({location})."
                            )
                        episode = episodes[episode_ordinal]
                        if expected_index < episode.start_frame:
                            raise DatasetLayoutError(
                                f"session {self.session_root} episode "
                                f"{episode.episode_id}: missing record at frame "
                                f"{expected_index} ({location})."
                            )
                        if record.episode_id != episode.episode_id:
                            raise DatasetLayoutError(
                                f"session {self.session_root} episode "
                                f"{episode.episode_id}: boundary crossing by "
                                f"{record.episode_id} at frame {expected_index} "
                                f"({location})."
                            )
                        offset = expected_index - episode.start_frame
                        timestamp = record.frame.get("timestamp_ms")
                        if (
                            previous_timestamp is not None
                            and timestamp < previous_timestamp
                        ):
                            raise DatasetLayoutError(
                                f"session {self.session_root} episode "
                                f"{episode.episode_id}: non-monotonic timestamp at "
                                f"frame {expected_index} ({location}).",
                                code="non_monotonic_timestamp",
                                location=(
                                    f"session {self.session_root} episode "
                                    f"{episode.episode_id}"
                                ),
                            )
                        if timestamp != episode.timestamps_ms[offset]:
                            raise DatasetLayoutError(
                                f"session {self.session_root} episode "
                                f"{episode.episode_id}: timestamp mismatch at frame "
                                f"{expected_index} ({location}); record={timestamp!r}, "
                                f"manifest={episode.timestamps_ms[offset]!r}."
                            )
                        previous_timestamp = timestamp
                        producer_id = record.frame["frame_id"]
                        try:
                            producer_db.execute(
                                "INSERT INTO producer_ids VALUES (?, ?)",
                                (record.episode_id, producer_id),
                            )
                        except sqlite3.IntegrityError as exc:
                            raise DatasetLayoutError(
                                f"session {self.session_root} episode "
                                f"{episode.episode_id}: duplicate producer frame_id "
                                f"{producer_id!r} at frame {expected_index} "
                                f"({location})."
                            ) from exc
                        try:
                            frame = frame_from_trace_dict(record.frame)
                        except (KeyError, TypeError, ValueError) as exc:
                            raise DatasetLayoutError(
                                f"{location}.frame: cannot reconstruct "
                                f"AudioSensorFrame: {exc}"
                            ) from exc
                        if frame.sample_rate_hz != self.manifest.sample_rate_hz:
                            raise DatasetLayoutError(
                                f"{location}: frame sample_rate_hz "
                                "disagrees with manifest."
                            )
                        if set(frame.channel_validity) != set(
                            self.manifest.channel_order
                        ):
                            raise DatasetLayoutError(
                                f"{location}: frame channel IDs disagree with manifest."
                            )
                        interval = None
                        if variable:
                            try:
                                if record.audio_start_sample != shard_end:
                                    raise ValueError("noncontiguous shard PCM")
                                interval = sample_range(
                                    record.frame,
                                    episode_end if offset else 0,
                                    record.audio_end_sample - shard_end,
                                )
                            except (
                                KeyError,
                                TypeError,
                                ValueError,
                                OverflowError,
                            ) as exc:
                                raise DatasetLayoutError(
                                    f"{location}: invalid sample interval: {exc}"
                                ) from exc
                            episode_end = interval[1]
                            shard_end = record.audio_end_sample
                        yield LoadedFrame(
                            _session_root=self.session_root,
                            episode_sample_range=interval,
                            dataset_frame_index=expected_index,
                            episode_id=record.episode_id,
                            audio_start_sample=record.audio_start_sample,
                            audio_end_sample=record.audio_end_sample,
                            frame=frame,
                            truth=record.truth,
                            annotations=record.annotations,
                            shard_id=shard.shard_id,
                            line_number=line_number,
                        )
                        expected_index += 1
                if variable and shard_end != marker["audio"]["sample_count"]:
                    raise DatasetLayoutError(
                        f"shard {shard.shard_id}: unreferenced PCM"
                    )
                if line_count != marker["frame_count"]:
                    raise DatasetLayoutError(
                        f"shard {shard.shard_id} file frames.jsonl: line count "
                        f"{line_count} does not equal frame_count "
                        f"{marker['frame_count']}."
                    )
        finally:
            producer_db.close()

        expected_total = episodes[-1].end_frame + 1 if episodes else 0
        if expected_index != expected_total:
            episode_id = episodes[-1].episode_id if episodes else "<none>"
            raise DatasetLayoutError(
                f"session {self.session_root} episode {episode_id}: missing record "
                f"at frame {expected_index}; expected {expected_total} total records."
            )

    def _ensure_shard(self, shard: ShardRecord) -> dict[str, Any]:
        cached = self._verified_markers.get(shard.shard_id)
        if cached is not None:
            return cached
        shard_dir = self.session_root / "shards" / shard.shard_id
        verified = verify_shard_completion(
            shard_dir,
            manifest=self.manifest,
            max_overlap_samples=self._max_overlap_samples,
            verify_checksums=self.verify_checksums,
        )
        marker = verified.marker
        self._verified_markers[shard.shard_id] = marker
        return marker


def _float_pcm(audio: np.ndarray) -> np.ndarray:
    if audio.dtype == np.int16:
        audio = audio.astype(np.float32) / np.float32(32768)
    elif audio.dtype == np.int32:
        # The loader returns left-aligned PCM24 in int32 containers.
        audio = audio.astype(np.float32) / np.float32(2147483648)
    return audio


def _decoded_audio_dtype(declared_dtype: str) -> np.dtype[Any]:
    if declared_dtype == "float32":
        return np.dtype(np.float32)
    if declared_dtype == "int16":
        return np.dtype(np.int16)
    if declared_dtype == "int24":
        # libsndfile exposes 24-bit PCM left-aligned in int32 containers.
        return np.dtype(np.int32)
    raise DatasetLayoutError(f"unsupported replay dtype {declared_dtype!r}")


def _read_flac_range(
    path: Path,
    *,
    start_sample: int,
    end_sample: int,
    channels: int,
    declared_dtype: str,
    location: str,
) -> np.ndarray:
    try:
        import soundfile  # type: ignore
    except (ImportError, OSError) as exc:
        raise OptionalDependencyUnavailable(
            "FLAC dataset export and replay require soundfile from the 'room' extra."
        ) from exc
    dtype = "int16" if declared_dtype == "int16" else "int32"
    if declared_dtype not in {"int16", "int24"}:
        raise DatasetLayoutError(
            f"{location}: FLAC replay requires declared dtype int16 or int24."
        )
    try:
        with soundfile.SoundFile(path, mode="r") as stream:
            stream.seek(start_sample)
            data = stream.read(
                end_sample - start_sample,
                dtype=dtype,
                always_2d=True,
            )
    except (OSError, RuntimeError) as exc:
        raise DatasetLayoutError(f"{location}: FLAC range read failed: {exc}") from exc
    expected_shape = (end_sample - start_sample, channels)
    if data.shape != expected_shape:
        raise DatasetLayoutError(
            f"{location}: truncated FLAC range {data.shape} != {expected_shape}."
        )
    return np.ascontiguousarray(data.T)


def _read_json_object(path: Path, location: str) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_bytes())
    except FileNotFoundError as exc:
        raise DatasetLayoutError(
            f"{location}: missing file.", code="missing_asset", location=location
        ) from exc
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DatasetLayoutError(
            f"{location}: invalid JSON: {exc}",
            code="invalid_json",
            location=location,
        ) from exc
    if not isinstance(payload, dict):
        raise DatasetLayoutError(f"{location}: must be a JSON object.")
    return payload


def _read_configuration(root: Path, manifest: AudioDatasetManifest) -> dict[str, Any]:
    path = root / "config" / "session_config.json"
    location = f"session {root} file config/session_config.json"
    try:
        raw = path.read_bytes()
        payload = json.loads(raw)
    except FileNotFoundError as exc:
        raise DatasetLayoutError(f"{location}: missing file.") from exc
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DatasetLayoutError(f"{location}: invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise DatasetLayoutError(f"{location}: must be an object.")
    try:
        variable_intervals(payload)
        canonical = canonical_configuration_bytes(payload)
    except ValueError as exc:
        raise DatasetLayoutError(f"{location}: {exc}") from exc
    if canonical != raw:
        raise DatasetLayoutError(f"{location}: bytes are not canonical.")
    actual = configuration_sha256(raw)
    if actual != manifest.configuration_sha256:
        raise DatasetLayoutError(
            f"{location}: configuration_sha256 mismatch "
            f"({actual} != {manifest.configuration_sha256})."
        )
    if payload.get("runtime_profile") != "waveform_fidelity":
        raise DatasetLayoutError(
            f"{location}: unsupported runtime profile for dataset layout v1."
        )
    expected = {
        "dataset_id": manifest.dataset_id,
        "sample_rate_hz": manifest.sample_rate_hz,
        "channel_order": list(manifest.channel_order),
        "dtype": manifest.dtype,
    }
    for name, value in expected.items():
        if payload.get(name) != value:
            raise DatasetLayoutError(f"{location}: {name} disagrees with manifest.")
    if payload.get("session_id", payload.get("dataset_id")) != manifest.session_id:
        raise DatasetLayoutError(f"{location}: session_id disagrees with manifest.")
    return payload


def _check_shard_directory_inventory(
    root: Path, shards: tuple[ShardRecord, ...]
) -> None:
    shards_root = root / "shards"
    if not shards_root.exists():
        return
    if not shards_root.is_dir():
        raise DatasetLayoutError(f"session {root}: shards is not a directory.")
    entries = tuple(shards_root.iterdir())
    non_dirs = sorted(path.name for path in entries if not path.is_dir())
    if non_dirs:
        raise DatasetLayoutError(
            f"session {root}: non-directory entries under shards {non_dirs}."
        )
    listed = {shard.shard_id for shard in shards}
    unlisted = sorted(path.name for path in entries if path.name not in listed)
    if unlisted:
        raise DatasetLayoutError(
            f"session {root}: unlisted shard directories {unlisted}."
        )


def _check_calibration_reference(root: Path, manifest: AudioDatasetManifest) -> None:
    reference = manifest.calibration_profile
    if reference is None:
        return
    path = root.joinpath(*PurePosixPath(reference.path).parts)
    if not path.is_file():
        raise DatasetLayoutError(
            f"session {root} file {reference.path}: missing calibration profile."
        )
    if _shards._sha256_file(path) != reference.sha256:
        raise DatasetLayoutError(
            f"session {root} file {reference.path}: calibration sha256 mismatch."
        )
