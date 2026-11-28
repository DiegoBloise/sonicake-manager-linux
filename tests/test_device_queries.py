"""The pedal broadcasts state dumps alongside short query replies."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sonicake_manager.device import SonicakeDevice
from sonicake_manager.preset_file import preset_index_from_raw
from sonicake_manager.protocol import build_frame
from sonicake_manager.transport import FakeTransport

STATE_DUMP = build_frame(bytes([0x12, 0x41]) + b"\x00" * 10)
PRESET_NUMBER = build_frame(bytes([0x12, 0x43, 0x10, 0x00]))  # P17
MODIFIED = build_frame(bytes([0x12, 0x45, 0x01]))


def test_preset_number_ignores_state_broadcast():
    for responses in ([PRESET_NUMBER, STATE_DUMP], [STATE_DUMP, PRESET_NUMBER]):
        dev = SonicakeDevice(FakeTransport(responses))
        raw = dev.preset_number_raw()
        assert raw == b"\x10\x00", raw.hex()
        assert preset_index_from_raw(raw) == 16


def test_modified_status_ignores_state_broadcast():
    dev = SonicakeDevice(FakeTransport([STATE_DUMP, MODIFIED]))
    assert dev.preset_modified() is True
