"""Try a turning array, a stopped source and a brief cue with the room extra."""

import numpy as np

from isaac_audio_sensors.core.perception import AudioPerceptionPipeline
from isaac_audio_sensors.core.plugins.auditok import AuditokActivityDetector
from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer
from isaac_audio_sensors.core.types import (
    AudioTimeWindow,
    MicrophoneArraySpec,
    MicrophoneSignalBlock,
    MicrophoneSpec,
)

POSITIONS = 0.033 * np.array([[-1, -1, 0], [-1, 1, 0], [1, 1, 0], [1, -1, 0]])


def received_samples(turn_deg_s):
    """Approximate a distant broadband source at 20° with changing channel delays."""
    time = np.arange(3200) / 16000
    bearing = np.deg2rad(20 - turn_deg_s * time)
    advance = POSITIONS[:, :2] @ np.stack([np.cos(bearing), np.sin(bearing)]) / 343
    source = np.random.default_rng(26).normal(0, 0.08, 3300)
    index = (time + advance) * 16000 + 50
    return np.interp(index, np.arange(len(source)), source).astype(np.float32)


def observe(samples, estimator, detector):
    """Read consecutive microphone blocks at 10 Hz, including warm-up."""
    array = MicrophoneArraySpec(
        array_id="rig",
        prim_path="/Array",
        position_world=(0, 0, 0),
        orientation_world_quat=(0, 0, 0, 1),
        sample_rate_hz=16000,
        microphones=tuple(
            MicrophoneSpec(mic_id=str(i), relative_position_m=tuple(p))
            for i, p in enumerate(POSITIONS)
        ),
    )
    pipeline = AudioPerceptionPipeline(
        activity_detector=detector, event_localizer=estimator
    )
    for step, start in enumerate(range(0, samples.shape[1], 1600)):
        chunk = samples[:, start : start + 1600].copy()
        chunk.setflags(write=False)
        block = MicrophoneSignalBlock(
            samples=chunk,
            microphone_ids=tuple(m.mic_id for m in array.microphones),
            microphone_positions_m=tuple(map(tuple, POSITIONS)),
            array_id=array.array_id,
            sample_rate_hz=16000,
            time_window=AudioTimeWindow(
                start_time_s=step / 10, end_time_s=(step + 1) / 10, frame_index=step
            ),
            clock_domain="audio",
            discontinuity=False,
            channel_validity=(True,) * 4,
            channel_clipping=(False,) * 4,
            producer_id="example",
            provenance="synthetic/core",
        )
        yield pipeline.process(block, array, frame_id=f"frame_{step}")


def main():
    steady = received_samples(0)
    stopped = steady.copy()
    stopped[:, 1600:] = 0
    cue = np.zeros_like(steady)
    cue[:, 1600:2240] = steady[:, 1600:2240]
    cases = {"turn to 320°": received_samples(300), "stop": stopped, "40 ms cue": cue}
    for dynamic in (False, True):
        estimator = MaintainedEventLocalizer(
            context_duration_s=0.2,
            dereverberation_enabled=False,
            spatial_coherence_threshold=0.98,
            peak_contrast=True,
            dynamic=dynamic,
        )
        for label, samples in cases.items():
            events, _ = estimator.localize(samples, POSITIONS, 16000)
            print(
                label,
                f"dynamic={dynamic}",
                [round(e.estimated_bearing_deg) for e in events],
            )
        late = np.zeros_like(steady)
        late[:, -480:] = steady[:, -480:]
        detector = AuditokActivityDetector(energy_threshold_dbfs=-60)
        _, frame = observe(late, estimator, detector)
        print(
            "30 ms late arrival at the 200 ms read",
            f"dynamic={dynamic}",
            [round(o.doa.estimated_bearing_deg) for o in frame.observations if o.doa],
        )


if __name__ == "__main__":
    main()
