"""Session configuration for live_waveform.py and standalone replay."""

from pathlib import Path

from isaac_audio_sensors import __version__
from isaac_audio_sensors.recording import (
    AsyncSessionRecorder,
    CreationProvenance,
    DeviceProvenance,
    SessionDataset,
    SessionRecorder,
)


def open_session(
    path,
    sensor,
    *,
    background=False,
    shard_frames=10,
    tool_name="live_waveform",
    session_id=None,
):
    audio = sensor.read_audio(1)
    width = audio.sample_rate_hz * sensor.cfg.update_period
    timing = (
        dict(window_sample_count=int(width), hop_sample_count=int(width))
        if float(width).is_integer() and width > 0
        else dict(variable_intervals=True)
    )
    recorder = AsyncSessionRecorder if background else SessionRecorder
    return recorder(
        path,
        dict(
            dataset_id=session_id or path.name,
            session_id=session_id or path.name,
            backend_id=sensor.cfg.backend,
            runtime_profile="waveform_fidelity",
            sample_rate_hz=audio.sample_rate_hz,
            channel_order=list(audio.microphone_ids),
            dtype="float32",
            session_seed=42,
            **timing,
            shard_max_frames=shard_frames,
            shard_episode_aligned=False,
            split_grouping_key="scene_id",
        ),
        creation=CreationProvenance(
            tool_name=tool_name,
            tool_version=__version__,
            backend_id=sensor.cfg.backend,
            estimator_id="lab",
        ),
        device=DeviceProvenance(
            device_id="example",
            device_type="synthetic",
            platform="isaac_lab",
            compute_device=sensor.device,
        ),
        license="CC0-1.0",
        source="Generated Lab probe",
        coordinate_frames=("world", "array"),
        time_base="simulation_time",
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    dataset = SessionDataset.open(parser.parse_args().session)
    print("Channel order", dataset.manifest.channel_order)
    for item in dataset.iter_records():
        pcm = dataset.read_frame_audio(item)
        print(
            item.episode_id, item.frame.start_time_s, pcm.shape, item.frame.observations
        )
