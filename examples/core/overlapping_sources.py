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


def reflected_voices(*, fading=False):
    """A solo and the same signal with a quieter voice at 105°."""
    rng = np.random.default_rng(612 if fading else 239)
    frequency = np.fft.rfftfreq(6400, 1 / 16000)

    def voice(bearing):
        # A harmonic envelope with three broad resonances and four early echoes.
        pitch = rng.uniform(95, 210)
        shape = sum(
            np.exp(-(((frequency - pitch * h) / 20) ** 2)) for h in range(2, 32)
        )
        shape *= sum(
            np.exp(-(((frequency - center) / 200) ** 2))
            for center in rng.uniform(350, 2400, 3)
        )
        spectrum = shape * np.exp(2j * np.pi * rng.random(len(frequency)))
        samples = _wave(spectrum, frequency, bearing)
        for delay in (0.003, 0.007, 0.012, 0.021):
            samples += 0.25 * _wave(spectrum, frequency, rng.uniform(0, 360), delay)
        return samples[:, 1600:4800] * 4

    first = voice(15)
    time = np.linspace(0, 1, 3200)
    other = voice(105) * (1 - 0.75 * time if fading else time)
    return first.astype(np.float32), (first + 0.35 * other).astype(np.float32)


def fading_or_stopped():
    """Identical first 100 ms, then fading speech or the primary alone."""
    solo, fading = reflected_voices(fading=True)
    stopped = fading.copy()
    stopped[:, 1600:] = solo[:, 1600:]
    return fading, stopped


def soft_return_or_stop():
    """A second voice trails off, then returns softly or stays silent."""
    rng = np.random.default_rng(1)
    frequency = np.fft.rfftfreq(6400, 1 / 16000)
    time = (np.arange(6400) - 1600) / 16000

    def voice(bearing, envelope):
        spectrum = np.fft.rfft(rng.standard_normal(6400))
        spectrum *= (frequency >= 350) & (frequency <= 2200)
        pitch = 190 if bearing else 135
        spectrum *= 0.04 + np.exp(
            -(((frequency - pitch * np.round(frequency / pitch)) / 24) ** 2)
        )
        direct = _wave(spectrum, frequency, bearing)
        direct *= envelope
        # Opposite-wall image, delayed by 10 ms.
        reflected = _wave(spectrum, frequency, bearing + 180)
        return (direct + 0.18 * np.roll(reflected * envelope, 160, axis=1))[
            :, 1600:4800
        ]

    loud = voice(0, np.interp(time, [0, 0.08, 0.14, 0.2], [0.5, 1, 1, 0.45]))
    loud += rng.normal(0, 0.01, loud.shape)
    weak = voice(90, np.interp(time, [0.04, 0.09, 0.15, 0.17], [0.35, 0, 0, 0.12]))
    # The first syllable and its echo have ended by 100 ms. Only the
    # softer second syllable starts at 150 ms.
    stopped = weak.copy()
    stopped[:, 2400:] = 0
    return tuple((0.05 * (loud + x)).astype(np.float32) for x in (weak, stopped))


if __name__ == "__main__":
    solo, pair = reflected_voices()
    fading, stopped = fading_or_stopped()
    returned, ended = soft_return_or_stop()
    mixtures = {
        "Original": microphone_signals(),
        "Quieter, overlapping bands": microphone_signals(
            reflection=0.2, second_gain=0.1, second_high=1600
        ),
        "Reflected solo": microphone_signals(1),
        "Shared spectrum, independent": shared_spectrum(),
        "Shared spectrum, echo": shared_spectrum(echo=True),
        "Four echoes, solo": solo,
        "Four echoes, rising quieter voice": pair,
        "Quieter voice fading": fading,
        "Quieter voice stopped": stopped,
        "Quieter voice returning softly": returned,
        "Same pause without a return": ended,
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
