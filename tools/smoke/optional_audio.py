from __future__ import annotations

import json
import tempfile
from pathlib import Path

import numpy as np
import pyroomacoustics as pra
import scipy
import soundfile

from isaac_audio_sensors.core.acoustics import (
    polygon_prism_environment,
    shoebox_environment,
)
from isaac_audio_sensors.core.backends.analytic import AnalyticAcoustics
from isaac_audio_sensors.core.io.waveforms import WaveformWriteResult
from isaac_audio_sensors.core.microphone_array import create_microphone_array
from isaac_audio_sensors.core.perception import AudioPerceptionPipeline
from isaac_audio_sensors.core.plugins._multisource_sparse import _dereverberate
from isaac_audio_sensors.core.simulation import simulate_frame
from isaac_audio_sensors.core.types import (
    AudioSceneSnapshot,
    AudioSourceSpec,
    AudioTimeWindow,
    SourceOcclusion,
)


class _CaptureSink:
    def __init__(self) -> None:
        self.mixture: np.ndarray | None = None

    def write_signal_block(self, *, frame_id, block) -> WaveformWriteResult:
        del frame_id
        self.mixture = np.asarray(block.samples, dtype=float).copy()
        return WaveformWriteResult(paths=("memory://optional.wav",))

    def close(self) -> None:
        return None


def main() -> int:
    samples = np.linspace(-0.5, 0.5, 256, dtype=np.float32)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "codec.flac"
        soundfile.write(path, samples, 16_000, format="FLAC")
        restored, sample_rate_hz = soundfile.read(path, dtype="float32")
    room = pra.ShoeBox((3.0, 3.0, 2.5), fs=16_000, max_order=0)
    room.add_source((1.0, 1.0, 1.0), signal=samples)
    room.add_microphone((2.0, 1.0, 1.0))
    room.simulate()
    assert sample_rate_hz == 16_000
    assert restored.shape == samples.shape
    np.testing.assert_allclose(restored, samples, atol=1 / 32768)
    assert np.max(np.abs(room.mic_array.signals)) > 0
    mixture = np.random.default_rng(0).normal(0, 0.1, (4, 12000))
    processed = _dereverberate(mixture, 16000)
    assert processed.shape == mixture.shape and np.isfinite(processed).all()
    assert not np.array_equal(processed, mixture)
    analytic_solvers = _exercise_analytic_rooms()
    print(
        json.dumps(
            {
                "pyroomacoustics": pra.__version__,
                "scipy": scipy.__version__,
                "soundfile": soundfile.__version__,
                "analytic_solvers": analytic_solvers,
                "wpe_shape": list(processed.shape),
                "status": "passed",
            },
            sort_keys=True,
        )
    )
    return 0


def _exercise_analytic_rooms() -> list[str]:
    array = create_microphone_array(
        array_id="rig",
        prim_path="/World/Rig",
        layout_name="quad_front",
        position_world=(1.0, 1.0, 1.0),
        sample_rate_hz=16_000,
    )
    source = AudioSourceSpec(
        source_id="speaker",
        prim_path="/World/Speaker",
        class_label="Speech",
        audio_asset_path="generated://impulse",
        position_world=(2.0, 1.0, 1.0),
        orientation_world_quat=None,
        start_time_s=0.0,
        duration_s=0.05,
        gain_db=0.0,
    )
    window = AudioTimeWindow(
        start_time_s=0.0,
        end_time_s=0.05,
        frame_index=0,
    )
    environments = (
        shoebox_environment(
            environment_id="optional_shoebox",
            dimensions_m=(4.0, 3.0, 2.5),
            absorption=0.3,
        ),
        polygon_prism_environment(
            environment_id="optional_concave_prism",
            floor_vertices_local_m=(
                (0.0, 0.0, 0.0),
                (4.0, 0.0, 0.0),
                (4.0, 3.0, 0.0),
                (2.0, 2.0, 0.0),
                (0.0, 3.0, 0.0),
            ),
            height_m=2.5,
            absorption="pra.rough_concrete",
        ),
    )
    solver_ids: list[str] = []
    for environment in environments:
        scene = AudioSceneSnapshot(
            stage_id="optional_audio_smoke",
            sources=(source,),
            arrays=(array,),
            environment=environment,
        )
        direct_frame, direct = _render(scene, window, max_order=0)
        frame, full = _render(scene, window, max_order=1)
        mic_ids = tuple(microphone.mic_id for microphone in array.microphones)
        occlusion = SourceOcclusion(
            array_id=array.array_id,
            source_id=source.source_id,
            per_mic_blocked={mic_id: True for mic_id in mic_ids},
            per_mic_attenuation_db={mic_id: 20.0 for mic_id in mic_ids},
        )
        occluded_scene = AudioSceneSnapshot(
            stage_id=scene.stage_id,
            sources=scene.sources,
            arrays=scene.arrays,
            environment=scene.environment,
            occlusion=(occlusion,),
        )
        _occluded_frame, occluded = _render(
            occluded_scene,
            window,
            max_order=1,
        )
        sample_count = max(direct.shape[1], full.shape[1], occluded.shape[1])
        direct = _pad(direct, sample_count)
        full = _pad(full, sample_count)
        occluded = _pad(occluded, sample_count)
        np.testing.assert_allclose(
            occluded,
            0.1 * direct + (full - direct),
            rtol=2e-6,
            atol=5e-8,
        )
        solver_ids.append(str(frame.diagnostics["analytic_solver"]["solver_id"]))
        assert direct_frame.aggregate_per_mic_rms
        assert frame.observations == ()
        assert all(value > 0.0 for value in frame.aggregate_per_mic_rms.values())
    return solver_ids


def _render(
    scene: AudioSceneSnapshot,
    window: AudioTimeWindow,
    *,
    max_order: int,
) -> tuple[object, np.ndarray]:
    sink = _CaptureSink()
    frame, block = simulate_frame(
        AnalyticAcoustics(
            max_order=max_order,
            speed_of_sound_mps=330.0,
        ),
        scene,
        "rig",
        window,
        perception=AudioPerceptionPipeline(),
        waveform_sink=sink,
    )
    assert sink.mixture is not None
    np.testing.assert_array_equal(sink.mixture, block.samples)
    return frame, sink.mixture


def _pad(waveform: np.ndarray, sample_count: int) -> np.ndarray:
    padded = np.zeros((waveform.shape[0], sample_count), dtype=waveform.dtype)
    padded[:, : waveform.shape[1]] = waveform
    return padded


if __name__ == "__main__":
    raise SystemExit(main())
