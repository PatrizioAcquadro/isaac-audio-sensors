"""Run with the room extra. Compare 200 ms of the same four microphone channels."""

import numpy as np

from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

POSITIONS = np.array([[-1, -1, 0], [-1, 1, 0], [1, 1, 0], [1, -1, 0]]) * 0.033


def microphone_signals(count=2, reflection=0.4):
    """Independent noise bands with one delayed image per source, for illustration."""
    rng = np.random.default_rng(20)
    samples = np.zeros((4, 3200))
    frequency = np.fft.rfftfreq(3200, 1 / 16000)

    def wave(spectrum, bearing):
        angle = np.radians(bearing)
        advance = POSITIONS @ np.array([np.cos(angle), np.sin(angle), 0]) / 343
        return np.fft.irfft(
            spectrum * np.exp(2j * np.pi * frequency * advance[:, None])
        )

    sources = [(15, 400, 1500, 1), (125, 900, 2000, 0.35), (235, 1800, 2500, 0.35)]
    for bearing, low, high, gain in sources[:count]:
        spectrum = np.fft.rfft(rng.normal(0, 0.05, 3200))
        spectrum *= gain * ((frequency >= low) & (frequency <= high))
        samples += wave(spectrum, bearing)
        # A 9 ms reflection from a different bearing.
        samples[:, 144:] += reflection * wave(spectrum, 180 - bearing)[:, :-144]
    return samples.astype(np.float32)


if __name__ == "__main__":
    mixture = microphone_signals()
    for enabled in (False, True):
        estimator = MaintainedEventLocalizer(
            context_duration_s=0.2,
            dereverberation_enabled=False,
            spatial_coherence_threshold=0.98,
            peak_contrast=enabled,
        )
        events, _ = estimator.localize(mixture, POSITIONS, 16000)
        bearings = sorted(round(e.estimated_bearing_deg % 360, 1) for e in events)
        print(f"Peak contrast {enabled} | bearings in degrees {bearings}")
