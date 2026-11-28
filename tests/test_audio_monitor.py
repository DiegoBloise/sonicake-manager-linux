"""Audio monitor plumbing and live CC controls (no hardware needed)."""

import sys
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sonicake_manager.audio.engine import _CaptureBuffer, _MixerDevice
from sonicake_manager.audio.jack_backend import JackAudioEngine
from sonicake_manager.device import SonicakeDevice
from sonicake_manager.transport.fake import FakeTransport


def test_mixer_honours_monitor_gain_and_mute():
    app = QApplication.instance() or QApplication([])
    capture = _CaptureBuffer()
    mixer = _MixerDevice(capture, app)
    capture.push((np.ones((4410, 2), dtype="<i2") * 10000).tobytes())

    mixer.monitor_enabled = True
    mixer.gain = 0.5
    half = np.frombuffer(mixer.readData(4410 * 4), dtype="<i2").reshape(-1, 2)
    assert 4000 < half[0, 0] < 6000

    capture.push((np.ones((4410, 2), dtype="<i2") * 10000).tobytes())
    mixer.monitor_enabled = False
    muted = np.frombuffer(mixer.readData(4410 * 4), dtype="<i2").reshape(-1, 2)
    assert np.count_nonzero(muted) == 0


def test_capture_feeds_both_level_meters():
    app = QApplication.instance() or QApplication([])
    capture = _CaptureBuffer(app)
    levels: list[tuple[float, float]] = []
    capture.levels_ready.connect(lambda left, right: levels.append((left, right)))
    frame = np.zeros((4096, 2), dtype="<i2")
    frame[:, 0] = 16000
    frame[:, 1] = 8000
    capture.push(frame.tobytes())
    assert levels
    assert abs(levels[-1][0] - 16000 / 32768) < 0.01
    assert abs(levels[-1][1] - 8000 / 32768) < 0.01


def test_jack_backend_is_optional_and_idle_latency_is_zero():
    app = QApplication.instance() or QApplication([])
    engine = JackAudioEngine(app)
    assert engine.active is False
    assert engine.latency_ms == 0.0
    assert isinstance(JackAudioEngine.is_available(), bool)


def test_device_sends_live_control_messages():
    transport = FakeTransport()
    device = SonicakeDevice(transport)
    device.send_control(58, 127)
    device.send_control(58, 0)
    assert transport.controls == [(58, 127, 0), (58, 0, 0)]
