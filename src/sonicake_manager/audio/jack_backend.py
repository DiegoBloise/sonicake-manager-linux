"""Optional JACK backend for the Session tab (PipeWire-JACK or real JACK).

The QtMultimedia backend is portable, but its polling sink adds a whole audio
buffer of queueing.  JACK drives the mixer from a real-time process callback at
the server period (128 frames @ 48 kHz on PipeWire here, ≈2.7 ms), which is
what makes REAPER's monitoring feel instant.

Only ctypes and NumPy are used: no PortAudio, no compiled extension, and no
new runtime dependency.  If JACK is unavailable the caller falls back to the
Qt engine.
"""

from __future__ import annotations

import ctypes
import ctypes.util

import numpy as np
from PySide6.QtCore import QObject, Signal

from .engine import CHANNELS, FRAME_BYTES, _CaptureBuffer, _MixerDevice

# jack_port_flags, as seen from JACK's C API.
_JACK_PORT_IS_OUTPUT = 0x01
_JACK_PORT_IS_INPUT = 0x02
_JACK_DEFAULT_AUDIO_TYPE = b"32 bit float mono audio"

_CANDIDATES = (
    "/usr/lib64/pipewire-0.3/jack/libjack.so.0",
    "/usr/lib/x86_64-linux-gnu/pipewire-0.3/jack/libjack.so.0",
    "/usr/lib/pipewire-0.3/jack/libjack.so.0",
)


def _load_jack() -> ctypes.CDLL:
    paths: list[str] = []
    found = ctypes.util.find_library("jack")
    if found:
        paths.append(found)
    paths.extend(_CANDIDATES)
    for path in paths:
        try:
            return ctypes.CDLL(path)
        except OSError:
            continue
    raise RuntimeError("JACK shared library not found")


class JackAudioEngine(QObject):
    """Same public surface as ``SessionAudioEngine``, backed by JACK."""

    pitch_detected = Signal(str, float, float, float)
    levels_changed = Signal(float, float)
    error_occurred = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lib: ctypes.CDLL | None = None
        self._client: int | None = None
        self._ports: dict[str, int] = {}
        self._callback: object | None = None  # must stay alive while JACK runs
        self._active = False
        # Placeholder rate; start() recreates this with JACK's actual rate.
        self._capture = _CaptureBuffer(self, sample_rate=48000)
        self._mixer: _MixerDevice | None = None
        self._capture.pitch_ready.connect(self.pitch_detected)
        self._capture.levels_ready.connect(self.levels_changed)

    @staticmethod
    def is_available() -> bool:
        try:
            _load_jack()
        except RuntimeError:
            return False
        return True

    @property
    def active(self) -> bool:
        return self._active

    @property
    def latency_ms(self) -> float:
        if not self._active or self._lib is None or self._client is None:
            return 0.0
        try:
            frames = self._lib.jack_get_buffer_size(self._client)
            rate = self._lib.jack_get_sample_rate(self._client)
        except (AttributeError, RuntimeError):
            return 0.0
        return frames / rate * 1000.0 if rate else 0.0

    def set_monitor(self, enabled: bool, gain: float = 1.0) -> None:
        if self._mixer is not None:
            self._mixer.monitor_enabled = bool(enabled)
            self._mixer.gain = max(0.0, float(gain))

    def _bind(self) -> ctypes.CDLL:
        lib = self._lib
        assert lib is not None
        signatures = (
            ("jack_client_open", [ctypes.c_char_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_int)], ctypes.c_void_p),
            ("jack_client_close", [ctypes.c_void_p], ctypes.c_int),
            ("jack_get_buffer_size", [ctypes.c_void_p], ctypes.c_uint),
            ("jack_get_sample_rate", [ctypes.c_void_p], ctypes.c_uint),
            ("jack_port_register", [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulong, ctypes.c_void_p], ctypes.c_void_p),
            ("jack_port_get_buffer", [ctypes.c_void_p, ctypes.c_uint], ctypes.c_void_p),
            ("jack_port_name", [ctypes.c_void_p], ctypes.c_char_p),
            ("jack_connect", [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p], ctypes.c_int),
            ("jack_get_ports", [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulong], ctypes.POINTER(ctypes.c_char_p)),
            ("jack_activate", [ctypes.c_void_p], ctypes.c_int),
            ("jack_deactivate", [ctypes.c_void_p], ctypes.c_int),
            ("jack_set_process_callback", [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p], ctypes.c_int),
        )
        for name, argtypes, restype in signatures:
            fn = getattr(lib, name)
            fn.argtypes = argtypes
            fn.restype = restype
        return lib

    def _all_ports(self, lib: ctypes.CDLL) -> list[str]:
        assert self._client is not None
        result: list[str] = []
        names = lib.jack_get_ports(self._client, None, None, 0)
        if not names:
            return result
        index = 0
        while names[index]:
            result.append(names[index].decode(errors="replace"))
            index += 1
        return result

    @staticmethod
    def _pick(ports: list[str], needles: tuple[str, ...], side: str) -> str | None:
        matches = [
            name for name in ports
            if all(needle.lower() in name.lower() for needle in needles) and side in name
        ]
        return matches[0] if matches else None

    def _connect(self, lib: ctypes.CDLL, source: str, destination: str) -> None:
        assert self._client is not None
        rc = lib.jack_connect(self._client, source.encode(), destination.encode())
        if rc != 0:
            raise RuntimeError(f"JACK could not connect {source} → {destination} (errno {rc})")

    def start(self, input_device: object | None = None, output_device: object | None = None) -> None:
        if self._active:
            return
        lib = _load_jack()
        self._lib = lib
        lib = self._bind()
        status = ctypes.c_int(0)
        self._client = lib.jack_client_open(b"sonicake-manager", 0, ctypes.byref(status))
        if not self._client or status.value & 1:
            raise RuntimeError(
                "could not open a JACK client (check the PipeWire/JACK server and its socket permission)"
            )

        rate = int(lib.jack_get_sample_rate(self._client))
        self._capture = _CaptureBuffer(self, sample_rate=rate)
        self._capture.pitch_ready.connect(self.pitch_detected)
        self._capture.levels_ready.connect(self.levels_changed)
        self._mixer = _MixerDevice(self._capture, self, sample_rate=rate)

        # PipeWire-JACK exposes physical ports with inverted JACK flags: a
        # Pocket Master capture port is a JACK input feeding our JACK output,
        # and an HDMI playback port is a JACK output fed by our JACK input.
        for name, flags in (
            ("capture_L", _JACK_PORT_IS_OUTPUT),
            ("capture_R", _JACK_PORT_IS_OUTPUT),
            ("playback_L", _JACK_PORT_IS_INPUT),
            ("playback_R", _JACK_PORT_IS_INPUT),
        ):
            self._ports[name] = lib.jack_port_register(
                self._client, name.encode(), _JACK_DEFAULT_AUDIO_TYPE, flags, None
            )

        all_ports = self._all_ports(lib)
        pedal_l = self._pick(all_ports, ("pocket master", "capture_fl"), "capture_FL")
        pedal_r = self._pick(all_ports, ("pocket master", "capture_fr"), "capture_FR")
        if not pedal_l or not pedal_r:
            raise RuntimeError("Pocket Master capture ports not found in JACK")

        description = ""
        if output_device is not None:
            description = str(getattr(output_device, "description", lambda: "")())
        sink_l = self._pick(all_ports, (description, "playback_fl"), "playback_FL") if description else None
        sink_r = self._pick(all_ports, (description, "playback_fr"), "playback_FR") if description else None
        if not sink_l or not sink_r:
            sink_l = self._pick(all_ports, ("hdmi", "playback_fl"), "playback_FL")
            sink_r = self._pick(all_ports, ("hdmi", "playback_fr"), "playback_FR")
        if not sink_l or not sink_r:
            sink_l = self._pick(all_ports, ("pocket master", "playback_fl"), "playback_FL")
            sink_r = self._pick(all_ports, ("pocket master", "playback_fr"), "playback_FR")
        if not sink_l or not sink_r:
            raise RuntimeError("no JACK playback ports found")

        PROCESS = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_uint, ctypes.c_void_p)

        @PROCESS
        def process(frames: int, _arg: object) -> int:
            try:
                self._process(lib, frames)
            except Exception as exc:  # a Python exception must not kill JACK
                self.error_occurred.emit(str(exc))
                return 0
            return 0

        # Keep a reference: ctypes callbacks are garbage-collected otherwise.
        self._callback = PROCESS(process)
        if lib.jack_set_process_callback(self._client, self._callback, None) != 0:
            raise RuntimeError("could not install the JACK process callback")

        names = {key: lib.jack_port_name(port).decode() for key, port in self._ports.items()}
        for source, destination in (
            (pedal_l, names["capture_L"]),
            (pedal_r, names["capture_R"]),
            (names["playback_L"], sink_l),
            (names["playback_R"], sink_r),
        ):
            self._connect(lib, source, destination)
        if lib.jack_activate(self._client) != 0:
            raise RuntimeError("could not activate the JACK client")
        self._active = True

    def _process(self, lib: ctypes.CDLL, frames: int) -> None:
        mixer = self._mixer
        if mixer is None:
            return
        capture_l = self._ports["capture_L"]
        capture_r = self._ports["capture_R"]
        left = np.ctypeslib.as_array(
            ctypes.cast(lib.jack_port_get_buffer(capture_l, frames), ctypes.POINTER(ctypes.c_float)),
            shape=(frames,),
        )
        right = np.ctypeslib.as_array(
            ctypes.cast(lib.jack_port_get_buffer(capture_r, frames), ctypes.POINTER(ctypes.c_float)),
            shape=(frames,),
        )
        interleaved = np.empty((frames, CHANNELS), dtype=np.float32)
        interleaved[:, 0] = left
        interleaved[:, 1] = right
        pcm = np.clip(interleaved, -1.0, 1.0)
        self._capture.push((pcm * 32767.0).astype("<i2").tobytes())

        mixed = np.frombuffer(mixer.readData(frames * FRAME_BYTES), dtype="<i2").reshape(-1, CHANNELS)
        out_l = np.ctypeslib.as_array(
            ctypes.cast(lib.jack_port_get_buffer(self._ports["playback_L"], frames), ctypes.POINTER(ctypes.c_float)),
            shape=(frames,),
        )
        out_r = np.ctypeslib.as_array(
            ctypes.cast(lib.jack_port_get_buffer(self._ports["playback_R"], frames), ctypes.POINTER(ctypes.c_float)),
            shape=(frames,),
        )
        out_l[:] = mixed[:, 0] / 32768.0
        out_r[:] = mixed[:, 1] / 32768.0

    def stop(self) -> None:
        if self._active and self._lib is not None and self._client is not None:
            try:
                self._lib.jack_deactivate(self._client)
                self._lib.jack_client_close(self._client)
            except (AttributeError, RuntimeError):
                pass
        self._active = False
        self._client = None
        self._ports.clear()
        self._callback = None
        self._mixer = None
