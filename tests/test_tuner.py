"""Pitch detection must be stable for guitar-range sine waves."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sonicake_manager.audio.tuner import analyze_pitch

SAMPLE_RATE = 44100
SAMPLES = 4096
TIME = np.arange(SAMPLES) / SAMPLE_RATE


def test_detects_open_strings_and_a4():
    for frequency, label in ((82.4069, "E2"), (110.0, "A2"), (220.0, "A3"), (440.0, "A4")):
        reading = analyze_pitch(0.3 * np.sin(2 * np.pi * frequency * TIME), SAMPLE_RATE)
        assert reading is not None
        assert reading.label == label
        assert abs(reading.cents) < 5


def test_reports_cents_for_a_detuned_note():
    frequency = 440.0 * 2 ** (25 / 1200)
    reading = analyze_pitch(0.3 * np.sin(2 * np.pi * frequency * TIME), SAMPLE_RATE)
    assert reading is not None
    assert reading.label == "A4"
    assert 20 <= reading.cents <= 30


def test_clamps_interpolation_at_the_last_tau(monkeypatch):
    # YIN's argmin can land on the final lag; parabolic interpolation must
    # still have a right-hand neighbour.  This used to crash the GUI timer.
    monkeypatch.setattr("sonicake_manager.audio.tuner.np.argmin", lambda array: array.size - 1)
    reading = analyze_pitch(0.3 * np.sin(2 * np.pi * 82.4069 * TIME), SAMPLE_RATE)
    assert reading is None or reading.label == "E2"


def test_48k_jack_capture_uses_the_right_rate():
    # JACK/PipeWire runs at 48 kHz; analyzing that same PCM as 44.1 kHz made
    # every reading about a semitone flat.
    rate = 48000
    samples = 0.3 * np.sin(2 * np.pi * 82.4069 * np.arange(SAMPLES) / rate)
    assert analyze_pitch(samples, rate).label == "E2"
    assert analyze_pitch(samples, 44100).label != "E2"


def test_ignores_silence_and_noise():
    assert analyze_pitch(np.zeros(SAMPLES), SAMPLE_RATE) is None
    noise = np.random.default_rng(7).normal(0.0, 0.3, SAMPLES)
    assert analyze_pitch(noise, SAMPLE_RATE) is None
