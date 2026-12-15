"""Optional room-acoustics integration tests."""

from __future__ import annotations

import sys
from dataclasses import replace

import numpy as np
import pytest

from isaac_audio_sensors.core.backends.analytic import AnalyticAcoustics
from isaac_audio_sensors.core.exceptions import OptionalDependencyUnavailable
from isaac_audio_sensors.core.types import SourceOcclusion
from tests.helpers import (
    CaptureSink,
    FakeShoeBox,
    install_fake_pyroom,
    quad_array,
    room_scene,
    run_frame_pipeline,
    time_window,
)
from tests.helpers import source as _source


def test_backend_selects_canonical_array_state_from_snapshot(monkeypatch) -> None:
    install_fake_pyroom(monkeypatch)
    first = replace(quad_array(), array_id="first", prim_path="/World/Rig/first")
    selected = replace(
        first,
        array_id="selected",
        prim_path="/World/Rig/Selected",
        position_world=(1.0, 0.5, 0.25),
    )
    scene = replace(
        room_scene(_source("speaker"), array=first), arrays=(first, selected)
    )

    frame, block = run_frame_pipeline(
        AnalyticAcoustics(), scene, "selected", time_window(end_time_s=0.1)
    )

    assert frame.array_id == "selected"
    assert frame.array_pose is not None
    assert frame.array_pose.position_m == selected.position_world
    assert frame.producer_id == "analytic_acoustics"
    assert frame.observations == ()
    assert frame.channel_validity == {
        microphone.mic_id: True for microphone in selected.microphones
    }
    assert block.array_id == "selected"


def test_backend_rejects_array_id_absent_from_snapshot(monkeypatch) -> None:
    install_fake_pyroom(monkeypatch)
    array = quad_array()
    with pytest.raises(KeyError, match="AudioSceneSnapshot has no array 'missing'"):
        AnalyticAcoustics().propagate(
            room_scene(_source("speaker"), array=array),
            "missing",
            time_window(end_time_s=0.1),
        )


def test_room_path_keeps_waveform_and_rms_but_emits_no_oracle_observations(
    monkeypatch,
) -> None:
    install_fake_pyroom(monkeypatch)
    array = quad_array()
    scene = room_scene(_source("speaker"), array=array)
    sink = CaptureSink()

    frame, block = run_frame_pipeline(
        AnalyticAcoustics(max_order=1),
        scene,
        array.array_id,
        time_window(),
        waveform_sink=sink,
    )

    assert frame.producer_id == "analytic_acoustics"
    assert frame.observations == ()
    assert frame.diagnostics["analytic_solver"]["provider"] == "pyroomacoustics"
    assert frame.diagnostics["analytic_solver"]["provider_version"] == "0.10.1+fixture"
    assert sink.calls[0]["block"] is block
    assert all(value > 0.0 for value in frame.aggregate_per_mic_rms.values())
    mixture = sink.calls[0]["mixture"]
    for index, microphone in enumerate(array.microphones):
        assert frame.aggregate_per_mic_rms[microphone.mic_id] == pytest.approx(
            np.sqrt(np.mean(mixture[index] ** 2))
        )
    assert FakeShoeBox.instances[-1].max_order == 1


def test_observation_cap_never_changes_rendered_soundscape(monkeypatch) -> None:
    install_fake_pyroom(monkeypatch)
    array = quad_array()
    scene = room_scene(
        _source("weak", gain_db=-20.0),
        _source("strong", position=(0.0, 3.0, 0.0), gain_db=20.0),
        array=array,
    )
    frames = []
    mixtures = []
    for cap in (None, 1, 0):
        sink = CaptureSink()
        frame, _ = run_frame_pipeline(
            AnalyticAcoustics(),
            scene,
            array.array_id,
            time_window(end_time_s=0.1),
            waveform_sink=sink,
            max_observations=cap,
        )
        frames.append(frame)
        mixtures.append(sink.calls[0]["mixture"])

    assert np.array_equal(mixtures[0], mixtures[1])
    assert np.array_equal(mixtures[0], mixtures[2])
    assert all(frame.observations == () for frame in frames)
    assert [frame.max_observations for frame in frames] == [None, 1, 0]


def test_room_occlusion_replaces_only_affected_source_stem(monkeypatch) -> None:
    install_fake_pyroom(monkeypatch)
    array = quad_array()
    first = _source("first")
    second = _source("second", position=(0.0, 3.0, 0.0))
    scene = room_scene(first, second, array=array)

    def render(selected_scene, max_order):
        sink = CaptureSink()
        run_frame_pipeline(
            AnalyticAcoustics(max_order=max_order),
            selected_scene,
            array.array_id,
            time_window(end_time_s=0.1),
            waveform_sink=sink,
        )
        return sink.calls[0]["mixture"]

    direct_first = render(replace(scene, sources=(first,)), 0)
    full_first = render(replace(scene, sources=(first,)), 1)
    full_second = render(replace(scene, sources=(second,)), 1)
    baseline = render(scene, 1)
    occlusion = SourceOcclusion(
        array_id=array.array_id,
        source_id=first.source_id,
        per_mic_blocked={mic.mic_id: True for mic in array.microphones},
        per_mic_attenuation_db={mic.mic_id: 20.0 for mic in array.microphones},
    )
    observed = render(replace(scene, occlusion=(occlusion,)), 1)
    sample_count = max(
        item.shape[1]
        for item in (direct_first, full_first, full_second, baseline, observed)
    )

    def pad(waveform):
        padded = np.zeros((waveform.shape[0], sample_count), dtype=waveform.dtype)
        padded[:, : waveform.shape[1]] = waveform
        return padded

    direct_first, full_first, full_second, baseline, observed = map(
        pad, (direct_first, full_first, full_second, baseline, observed)
    )
    np.testing.assert_allclose(baseline, full_first + full_second, rtol=1e-6, atol=1e-8)
    np.testing.assert_allclose(
        observed,
        0.1 * direct_first + (full_first - direct_first) + full_second,
        rtol=1e-6,
        atol=3e-8,
    )


def test_room_rejects_non_public_file_asset_paths(monkeypatch, tmp_path) -> None:
    install_fake_pyroom(monkeypatch)
    array = quad_array()
    source = _source("speaker", audio_asset_path=str(tmp_path / "private.wav"))
    with pytest.raises(ValueError, match="relative public package path"):
        AnalyticAcoustics().propagate(
            room_scene(source, array=array), array.array_id, time_window()
        )


def test_room_rejects_malformed_pyroom_rirs(monkeypatch) -> None:
    fake_pra = install_fake_pyroom(monkeypatch)
    fake_pra.ShoeBox = _MalformedSignalShoeBox
    array = quad_array()
    with pytest.raises(ValueError, match="unexpected mic RIR shape"):
        AnalyticAcoustics().propagate(
            room_scene(_source("speaker"), array=array), array.array_id, time_window()
        )


def test_room_unavailable_error_is_clear(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "pyroomacoustics", None)
    array = quad_array()
    with pytest.raises(OptionalDependencyUnavailable, match="room"):
        AnalyticAcoustics().propagate(
            room_scene(_source("speaker"), array=array), array.array_id, time_window()
        )


class _MalformedSignalShoeBox(FakeShoeBox):
    def compute_rir(self):
        self.rir = []
