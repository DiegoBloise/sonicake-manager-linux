"""Qt audio engine: capture the guitar and monitor it with low latency.

Only PySide6 (QtMultimedia) and NumPy are used.  QAudioSource is polled from a
QTimer into a small Python ring buffer; a QIODevice backed by that buffer feeds
a single QAudioSink.  The same captured samples drive the meter and the tuner,
so no second capture is made.
"""

from __future__ import annotations

import threading

import numpy as np
from PySide6.QtCore import QIODevice, QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudioDevice, QAudioFormat, QAudioSink, QAudioSource, QMediaDevices

from .tuner import analyze_pitch

SAMPLE_RATE = 44100
CHANNELS = 2
BYTES_PER_SAMPLE = 2
FRAME_BYTES = CHANNELS * BYTES_PER_SAMPLE
ANALYSIS_FRAMES = 4096
MAX_BUFFER_FRAMES = SAMPLE_RATE  # 1 s ceiling if the sink stalls
POLL_MS = 30


def audio_format() -> QAudioFormat:
    fmt = QAudioFormat()
    fmt.setSampleRate(SAMPLE_RATE)
    fmt.setChannelCount(CHANNELS)
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    return fmt


def input_devices() -> list[QAudioDevice]:
    return list(QMediaDevices.audioInputs())


def output_devices() -> list[QAudioDevice]:
    return list(QMediaDevices.audioOutputs())


def preferred_input() -> QAudioDevice | None:
    for device in input_devices():
        description = device.description().lower()
        if "pocket" in description or "sonicake" in description:
            return device
    return None


def _decode_int16(data: bytes) -> np.ndarray:
    samples = np.frombuffer(data, dtype="<i2")
    return samples.astype(np.float32) / 32768.0


def _encode_int16(samples: np.ndarray) -> bytes:
    clipped = np.clip(samples, -1.0, 1.0)
    return (clipped * 32767.0).astype("<i2").tobytes()


class _CaptureBuffer(QObject):
    """Thread-safe PCM buffer that also produces meter and pitch readings."""

    pitch_ready = Signal(str, float, float, float)
    levels_ready = Signal(float, float)

    def __init__(self, parent: QObject | None = None, sample_rate: int = SAMPLE_RATE) -> None:
        super().__init__(parent)
        self.sample_rate = sample_rate
        self._lock = threading.Lock()
        self._data = bytearray()
        self._pending = bytearray()

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._pending.clear()

    def read(self, count: int) -> bytes:
        with self._lock:
            size = min(count, len(self._data))
            chunk = bytes(self._data[:size])
            del self._data[:size]
        return chunk

    def push(self, data: bytes) -> None:
        if not data:
            return
        need = ANALYSIS_FRAMES * FRAME_BYTES
        with self._lock:
            self._data.extend(data)
            overflow = len(self._data) - MAX_BUFFER_FRAMES * FRAME_BYTES
            if overflow > 0:
                del self._data[:overflow]
            self._pending.extend(data)
        while len(self._pending) >= need:
            with self._lock:
                window = bytes(self._pending[-need:])
                self._pending.clear()
            self._analyse(window)

    def _analyse(self, window: bytes) -> None:
        samples = _decode_int16(window).reshape(-1, CHANNELS)
        left = float(np.max(np.abs(samples[:, 0]))) if samples.size else 0.0
        right = float(np.max(np.abs(samples[:, 1]))) if samples.size else 0.0
        self.levels_ready.emit(min(1.0, left), min(1.0, right))
        try:
            pitch = analyze_pitch(samples.mean(axis=1), self.sample_rate)
        except Exception:  # never let a DSP edge case kill the GUI timer
            pitch = None
        if pitch is None:
            self.pitch_ready.emit("–", 0.0, 0.0, 0.0)
        else:
            self.pitch_ready.emit(pitch.label, pitch.cents, pitch.frequency, pitch.confidence)


class _MixerDevice(QIODevice):
    """Pulls captured audio and feeds it to the output sink."""

    def __init__(
        self,
        capture: _CaptureBuffer,
        parent: QObject | None = None,
        sample_rate: int = SAMPLE_RATE,
    ) -> None:
        super().__init__(parent)
        self.capture = capture
        self.monitor_enabled = True
        self.gain = 1.0
        self.open(QIODevice.OpenModeFlag.ReadWrite)

    def isSequential(self) -> bool:  # noqa: N802 (Qt API)
        return True

    def bytesAvailable(self) -> int:  # noqa: N802 (Qt API)
        return 1 << 20  # never let the sink treat an empty pull as EOF

    def readData(self, maxlen: int) -> bytes:  # noqa: N802 (Qt API)
        frames = maxlen // FRAME_BYTES
        if frames <= 0:
            return b""
        audio = _decode_int16(self.capture.read(frames * FRAME_BYTES)).reshape(-1, CHANNELS)
        if audio.shape[0] < frames:
            silence = np.zeros((frames - audio.shape[0], CHANNELS), dtype=np.float32)
            audio = np.vstack((audio, silence))
        if self.monitor_enabled:
            audio *= self.gain
        else:
            audio.fill(0.0)
        return _encode_int16(audio)


class SessionAudioEngine(QObject):
    """Owns the capture source and the monitor output sink."""

    pitch_detected = Signal(str, float, float, float)
    levels_changed = Signal(float, float)
    error_occurred = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.capture = _CaptureBuffer(self)
        self.mixer = _MixerDevice(self.capture, self)
        self.capture.pitch_ready.connect(self.pitch_detected)
        self.capture.levels_ready.connect(self.levels_changed)
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self._poll_input)
        self._input_device: QIODevice | None = None
        self._source: QAudioSource | None = None
        self._sink: QAudioSink | None = None
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    def set_monitor(self, enabled: bool, gain: float = 1.0) -> None:
        self.mixer.monitor_enabled = bool(enabled)
        self.mixer.gain = max(0.0, float(gain))

    @property
    def latency_ms(self) -> float:
        if self._sink is None:
            return 0.0
        try:
            queued = max(0, self._sink.bufferSize() - self._sink.bytesFree())
        except (AttributeError, RuntimeError):
            return 0.0
        return queued / (SAMPLE_RATE * FRAME_BYTES) * 1000.0

    def start(self, input_device: QAudioDevice, output_device: QAudioDevice) -> None:
        if self._active:
            return
        fmt = audio_format()
        if not input_device.isFormatSupported(fmt) or not output_device.isFormatSupported(fmt):
            raise RuntimeError("audio devices do not support 44.1 kHz stereo 16-bit")
        self.capture.clear()
        self._source = QAudioSource(input_device, fmt, self)
        self._sink = QAudioSink(output_device, fmt, self)
        # Keep the output queue short so monitoring stays close to real time.
        try:
            self._sink.setBufferSize(8192)  # ≈46 ms at 44.1 kHz stereo int16
        except (AttributeError, RuntimeError):
            pass
        self._input_device = self._source.start()
        self._sink.start(self.mixer)
        self._timer.start()
        self._active = True

    def stop(self) -> None:
        self._timer.stop()
        self._input_device = None
        for component in (self._sink, self._source):
            if component is not None:
                try:
                    component.stop()
                except RuntimeError:
                    pass
                component.deleteLater()
        self._sink = None
        self._source = None
        self.capture.clear()
        self._active = False

    def _poll_input(self) -> None:
        if self._input_device is None:
            return
        self.capture.push(self._input_device.readAll().data())
        if self._sink is not None and self._sink.error().name != "NoError":
            self.error_occurred.emit(self._sink.error().name)
            self.stop()
