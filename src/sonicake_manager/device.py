"""High-level device API: read presets, names, globals over a transport."""

from __future__ import annotations

from typing import Any

from .decode import (
    decode_clone_names,
    decode_globals,
    decode_ir_names,
    decode_preset_names,
    decode_state,
    is_ack,
    is_nack,
    is_preset_modified,
    is_preset_saved,
)
from .logging_setup import LOGGER
from .protocol import REQUESTS, PacketReassembler, parse_frame
from . import writes as _writes


class DeviceError(RuntimeError):
    """Raised when the device does not respond or answers with NACK."""


class SonicakeDevice:
    """Speaks to one Sonicake processor over a transport."""

    def __init__(self, transport) -> None:
        self._transport = transport

    # -- transport plumbing ---------------------------------------------------

    def request_payload(
        self,
        request_name: str,
        *,
        timeout: float = 5.0,
        idle_timeout: float = 0.6,
        prefix: bytes | None = None,
    ) -> bytes:
        """Send a documented read request, reassemble any dump, return logical payload.

        The device also broadcasts a live-state dump after some queries;
        ``prefix`` lets callers pick the reply they actually asked for.
        """
        if request_name not in REQUESTS:
            raise KeyError(f"unknown request: {request_name!r}")
        frame = bytes.fromhex(REQUESTS[request_name])
        messages = self._transport.request(frame, timeout=timeout, idle_timeout=idle_timeout)
        if not messages:
            raise DeviceError(f"no response to request {request_name!r}")

        reassembler = PacketReassembler()
        payload: bytes | None = None
        for message in messages:
            try:
                parsed = parse_frame(message)
            except ValueError:
                continue  # ignore non-Sonicake traffic / stray bytes
            try:
                result = reassembler.add(parsed)
            except ValueError as exc:
                LOGGER.warning("ignoring stray frame in %s reply: %s", request_name, exc)
                reassembler.reset()
                continue
            if result is not None and (prefix is None or result.startswith(prefix)):
                payload = result
        if payload is None:
            raise DeviceError(f"incomplete dump for request {request_name!r}")
        return payload

    def wait_ack(self, timeout: float = 2.0, idle_timeout: float = 0.3) -> str:
        """Wait for an ACK/NACK/notification and return its kind."""
        messages = self._transport.recv(timeout=timeout, idle_timeout=idle_timeout)
        for message in messages:
            try:
                parsed = parse_frame(message)
            except ValueError:
                continue
            payload = parsed.payload
            if is_ack(payload):
                return "ack"
            if is_nack(payload):
                return "nack"
            if is_preset_modified(payload):
                return "preset-modified"
            if is_preset_saved(payload):
                return "preset-saved"
        return "timeout"

    def _send_and_wait_ack(self, frame: bytes) -> str:
        self._transport.send(frame)
        return self.wait_ack(timeout=2.0, idle_timeout=0.3)

    def write_batch(self, frames: list[bytes]) -> str:
        """Send a group of edit-buffer writes and wait for the device once."""
        if not frames:
            return "ack"
        send_many = getattr(self._transport, "send_frames", None)
        if send_many is not None:
            send_many(frames)
        else:
            for frame in frames:
                self._transport.send(frame)
        return self.wait_ack(timeout=2.5, idle_timeout=0.6)

    # -- live MIDI controls -----------------------------------------------------
    # These are fire-and-forget: the pedal does not ACK short MIDI messages.

    def send_control(self, cc: int, value: int, channel: int = 0) -> None:
        """Send a MIDI CC (tuner, looper, and similar live controls)."""
        self._transport.send_control(cc, value, channel)

    # -- write commands ----------------------------------------------------------
    # Edits apply to the device's edit buffer; call ``save_preset`` to persist.

    def set_preset_volume(self, value: int) -> str:
        return self._send_and_wait_ack(_writes.preset_volume_frame(value))

    def set_bpm(self, value: int) -> str:
        """Note: the device accepts BPM frames but does not persist the value."""
        return self._send_and_wait_ack(_writes.preset_bpm_frame(value))

    def set_module_state(self, module: str | int, on: bool) -> str:
        return self._send_and_wait_ack(_writes.module_state_frame(module, on))

    def set_amp_mode(self, clone: bool) -> str:
        return self._send_and_wait_ack(_writes.amp_mode_frame(clone))

    def set_effect_type(self, module: str | int, effect_id: int) -> str:
        return self._send_and_wait_ack(_writes.effect_type_frame(module, effect_id))

    def set_parameter(self, module: str | int, alg_id: int, value) -> str:
        return self._send_and_wait_ack(_writes.parameter_frame(module, alg_id, value))

    def set_chain(self, chain: list[str]) -> str:
        return self._send_and_wait_ack(_writes.chain_frame(chain))

    def select_preset(self, number: int, factory: bool = False) -> str:
        return self._send_and_wait_ack(_writes.preset_select_frame(number, factory))

    def set_footswitch(self, module: str | int, fs2: bool, on: bool) -> str:
        return self._send_and_wait_ack(_writes.footswitch_frame(module, fs2, on))

    def save_preset(self, name: str, slot: int) -> str:
        """Persist the current edit buffer into user slot 1..50."""
        return self._send_and_wait_ack(_writes.save_preset_frame(name, slot))

    def set_global(self, command: str, value) -> str:
        return self._send_and_wait_ack(_writes.global_command_frame(command, value))

    # -- read-only queries ------------------------------------------------------

    def preset_number_raw(self) -> bytes:
        """Current preset number as reported by the device (echo stripped)."""
        payload = self.request_payload(
            "numero", timeout=2.0, idle_timeout=0.3, prefix=b"\x12\x43"
        )
        return payload[2:] if payload[:2] == b"\x12\x43" else payload

    def preset_modified(self) -> bool:
        """True if the edit buffer has unsaved changes."""
        payload = self.request_payload(
            "modificado", timeout=2.0, idle_timeout=0.3, prefix=b"\x12\x45"
        )
        if is_preset_modified(payload):
            return True
        if is_preset_saved(payload):
            return False
        raise DeviceError(f"unexpected preset-modified response: {payload.hex()}")

    def preset_names(self) -> list[str]:
        payload = self.request_payload("nomes", timeout=10.0, idle_timeout=0.6)
        if len(payload) < 2002:
            # Occasionally the first packet is lost; retry once.
            LOGGER.warning("preset-name dump too short (%d bytes); retrying", len(payload))
            payload = self.request_payload("nomes", timeout=12.0, idle_timeout=0.8)
        return decode_preset_names(payload)

    def state(self) -> dict[str, Any]:
        payload = self.request_payload("estado", timeout=6.0, idle_timeout=0.8)
        try:
            return decode_state(payload)
        except ValueError as exc:
            # A packet in the multi-frame dump can be lost; retry once.
            LOGGER.warning("%s; retrying estado dump", exc)
            payload = self.request_payload("estado", timeout=8.0, idle_timeout=1.0)
            return decode_state(payload)

    def globals(self) -> dict[str, Any]:
        payload = self.request_payload("globais", timeout=4.0, idle_timeout=0.4)
        return decode_globals(payload)

    def _slot_names(self, request: str, decoder) -> list[str]:
        payload = self.request_payload(request, timeout=4.0, idle_timeout=0.4)
        try:
            return decoder(payload)
        except ValueError as exc:
            LOGGER.warning("%s; retrying %s dump", exc, request)
            payload = self.request_payload(request, timeout=8.0, idle_timeout=0.8)
            return decoder(payload)

    def ir_names(self) -> bytes:
        """Raw payload of the IR-names dump (layout documented in docs/)."""
        return self.request_payload("nomes_ir", timeout=4.0, idle_timeout=0.4)

    def ir_name_list(self) -> list[str]:
        return self._slot_names("nomes_ir", decode_ir_names)

    def clone_names(self) -> bytes:
        return self.request_payload("nomes_clone", timeout=4.0, idle_timeout=0.4)

    def clone_name_list(self) -> list[str]:
        return self._slot_names("nomes_clone", decode_clone_names)

    def close(self) -> None:
        close = getattr(self._transport, "close", None)
        if callable(close):
            close()

    def __enter__(self) -> "SonicakeDevice":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
