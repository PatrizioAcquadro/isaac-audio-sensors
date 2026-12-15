"""Try a turning array, a stopped source and a brief cue with the room extra."""

import numpy as np

from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

POSITIONS = 0.033 * np.array([[-1, -1, 0], [-1, 1, 0], [1, 1, 0], [1, -1, 0]])


def received_samples(turn_deg_s):
    """Approximate a distant broadband source at 20° with changing channel delays."""
    time = np.arange(3200) / 16000
    bearing = np.deg2rad(20 - turn_deg_s * time)
    advance = POSITIONS[:, :2] @ np.stack([np.cos(bearing), np.sin(bearing)]) / 343
    source = np.random.default_rng(26).normal(0, 0.08, 3300)
    index = (time + advance) * 16000 + 50
    return np.interp(index, np.arange(len(source)), source).astype(np.float32)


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


if __name__ == "__main__":
    main()
