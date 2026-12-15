"""Run with the room extra. Compare 200 ms of the same four microphone channels."""

import numpy as np

from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

POSITIONS = np.array([[-1, -1, 0], [-1, 1, 0], [1, 1, 0], [1, -1, 0]]) * 0.033


def _wave(spectrum, frequency, bearing, delay=0):
    angle = np.radians(bearing)
    advance = POSITIONS @ np.array([np.cos(angle), np.sin(angle), 0]) / 343
    shift = 2 * np.pi * frequency * (advance[:, None] - delay)
    return np.fft.irfft(spectrum * np.exp(1j * shift))


def shared_spectrum(*, echo=False):
    """Two arrivals with the same spectral envelope and a 42 ms offset."""
    rng = np.random.default_rng(254)
    frequency = np.fft.rfftfreq(8000, 1 / 16000)
    band = (frequency > 350) & (frequency < 3200)
    phases = rng.uniform(0, 2 * np.pi, (2, len(frequency)))
    first, second = band * np.exp(1j * phases)
    direct = _wave(first, frequency, 15)
    other = _wave(first if echo else second, frequency, 125, delay=0.042)
    # Stay inside the synthesized interval for both arrivals.
    return (direct + 0.35 * other)[:, 2400:5600].astype(np.float32)


def microphone_signals(count=2, reflection=0.4, *, second_gain=0.35, second_high=2000):
    """Independent noise bands with one delayed image per source, for illustration."""
    rng = np.random.default_rng(20)
    samples = np.zeros((4, 3200))
    frequency = np.fft.rfftfreq(3200, 1 / 16000)

    sources = [
        (15, 400, 1500, 1),
        (125, 900, second_high, second_gain),
        (235, 1800, 2500, 0.35),
    ]
    for bearing, low, high, gain in sources[:count]:
        spectrum = np.fft.rfft(rng.normal(0, 0.05, 3200))
        spectrum *= gain * ((frequency >= low) & (frequency <= high))
        samples += _wave(spectrum, frequency, bearing)
        # A 9 ms reflection from a different bearing.
        samples[:, 144:] += (
            reflection * _wave(spectrum, frequency, 180 - bearing)[:, :-144]
        )
    return samples.astype(np.float32)


if __name__ == "__main__":
    mixtures = {
        "Original": microphone_signals(),
        "Quieter, overlapping bands": microphone_signals(
            reflection=0.2, second_gain=0.1, second_high=1600
        ),
        "Reflected solo": microphone_signals(1),
        "Shared spectrum, independent": shared_spectrum(),
        "Shared spectrum, echo": shared_spectrum(echo=True),
    }
    for enabled in (False, True):
        estimator = MaintainedEventLocalizer(
            context_duration_s=0.2,
            dereverberation_enabled=False,
            spatial_coherence_threshold=0.98,
            peak_contrast=enabled,
        )
        for name, mixture in mixtures.items():
            events, _ = estimator.localize(mixture, POSITIONS, 16000)
            bearings = sorted(round(e.estimated_bearing_deg % 360, 1) for e in events)
            print(f"{name} | peak contrast {enabled} | bearings in degrees {bearings}")
