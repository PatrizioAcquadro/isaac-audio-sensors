"""Receiver-clock convolution with bounded source history and causal IR updates."""

import numpy as np


class ConvolutionStream:
    """Apply native impulse responses without pre-rendering future PCM."""

    def __init__(self, microphones, history_samples, transition_samples):
        self.microphones = microphones
        self.history = np.zeros(history_samples, np.float32)
        self.transition_samples = transition_samples
        self.current = None
        self.previous = None
        self._spectrum = None
        self.transition = transition_samples

    def update(self, responses):
        length = max(map(len, responses))
        if length > len(self.history) + 1:
            raise ValueError("Native impulse response exceeds the configured history.")
        if len(responses) != self.microphones:
            raise ValueError("Native response microphone count changed.")
        impulse = np.zeros((self.microphones, length), dtype=np.float32)
        for channel, row in zip(impulse, responses, strict=True):
            channel[: len(row)] = row
        if self.current is not None and np.array_equal(self.current, impulse):
            return
        if self.previous is not None and self.transition < self.transition_samples:
            weight = self.transition / self.transition_samples
            size = max(self.previous.shape[1], self.current.shape[1])
            self.current = (1 - weight) * np.pad(
                self.previous, ((0, 0), (0, size - self.previous.shape[1]))
            ) + weight * np.pad(
                self.current, ((0, 0), (0, size - self.current.shape[1]))
            )
        self.previous = self.current
        self.current = impulse
        self.transition = 0 if self.previous is not None else self.transition_samples

    def process(self, samples):
        from scipy.fft import irfft, next_fast_len, rfft

        values = np.asarray(samples, dtype=np.float32)
        if self.current is None:
            raise RuntimeError("Native impulse responses are not initialized.")
        count = len(values)
        if count == 0:
            return np.zeros((self.microphones, 0), np.float32)
        extended = np.concatenate((self.history, values))

        def render(impulse):
            length = impulse.shape[1]
            if length == 1:
                return impulse * values
            # Use the same real FFT length as full fftconvolve. Reuse the
            # last immutable response on static reads and during crossfades.
            size = next_fast_len(count + 2 * length - 2, real=True)
            cached = self._spectrum
            if cached is None or cached[0] is not impulse or cached[1] != size:
                self._spectrum = (impulse, size, rfft(impulse, size))
            signal = rfft(extended[None, -(count + length - 1) :], size)
            return irfft(signal * self._spectrum[2], size)[
                :, length - 1 : length - 1 + count
            ]

        if self.previous is not None and self.transition < self.transition_samples:
            weight = np.minimum(
                1.0,
                (self.transition + np.arange(1, count + 1)) / self.transition_samples,
            )
            output = (1 - weight)[None] * render(self.previous) + weight[None] * render(
                self.current
            )
            self.transition += count
            if self.transition >= self.transition_samples:
                self.previous = None
        else:
            output = render(self.current)
        self.history[:] = extended[-len(self.history) :]
        return output.astype(np.float32)
