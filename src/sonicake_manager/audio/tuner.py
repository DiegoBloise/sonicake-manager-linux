"""Pitch detection for guitar, using a YIN-style difference function.

Pure NumPy: no PortAudio, no compiled extensions, and no device-side tuner
SysEx needed.  The input is a short mono float window (normalized to -1..1).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


@dataclass(frozen=True)
class PitchReading:
    note: str
    octave: int
    cents: float
    frequency: float
    confidence: float

    @property
    def label(self) -> str:
        return f"{self.note}{self.octave}"


def analyze_pitch(
    samples: np.ndarray,
    sample_rate: int,
    *,
    min_freq: float = 65.0,
    max_freq: float = 1100.0,
    gate: float = 0.008,
) -> PitchReading | None:
    """Return the nearest note and its deviation in cents, or None if silent.

    ``gate`` is an RMS threshold: pickup noise below it is ignored.  The
    YIN cumulative-mean difference rejects noise and selects the first
    plausible period, which avoids the octave errors of a plain FFT peak.
    """
    x = np.asarray(samples, dtype=np.float64).ravel()
    if x.size < 512 or not np.isfinite(x).all():
        return None
    x = x - x.mean()
    rms = float(np.sqrt(np.mean(x * x)))
    if rms < gate:
        return None

    min_tau = max(2, int(sample_rate / max_freq))
    max_tau = min(x.size - 3, int(sample_rate / min_freq))
    if max_tau <= min_tau + 2:
        return None

    # Autocorrelation via FFT, then YIN's cumulative mean normalized difference.
    fft_size = 1 << (2 * x.size - 1).bit_length()
    spectrum = np.fft.rfft(x, fft_size)
    autocorr = np.fft.irfft(spectrum * np.conj(spectrum), fft_size)[: x.size]
    energy = autocorr[0] / x.size
    if energy <= 1e-12:
        return None
    taus = np.arange(max_tau + 1)
    difference = 2.0 * (energy - autocorr[taus] / (x.size - taus))
    difference[0] = 1.0
    cumulative = np.cumsum(difference)
    cmnd = difference / np.maximum(cumulative / np.arange(1, max_tau + 2), 1e-12)
    window = cmnd[min_tau : max_tau + 1]

    threshold = 0.18
    candidates = np.flatnonzero(
        (window <= threshold) & (window <= np.roll(window, 1)) & (window <= np.roll(window, -1))
    )
    candidates = candidates[(candidates > 0) & (candidates < window.size - 1)]
    if candidates.size:
        best = int(candidates[0] + min_tau)
    else:
        best = int(np.argmin(window) + min_tau)
    # Parabolic interpolation needs both neighbours inside the CMND array.
    best = int(np.clip(best, 1, cmnd.size - 2))
    confidence = float(1.0 - cmnd[best])
    if confidence < 0.55:
        return None

    # Parabolic interpolation around the minimum (sub-sample period).
    left, centre, right = float(cmnd[best - 1]), float(cmnd[best]), float(cmnd[best + 1])
    denominator = left - 2.0 * centre + right
    shift = 0.0 if denominator == 0 else 0.5 * (left - right) / denominator
    period = best + float(np.clip(shift, -1.0, 1.0))
    frequency = sample_rate / period
    midi = 69.0 + 12.0 * np.log2(frequency / 440.0)
    nearest = int(round(midi))
    return PitchReading(
        note=NOTE_NAMES[nearest % 12],
        octave=nearest // 12 - 1,
        cents=float((midi - nearest) * 100.0),
        frequency=float(frequency),
        confidence=confidence,
    )
