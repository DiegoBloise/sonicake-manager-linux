"""Track manual edits against the values loaded from the pedal.

The device's ``preset-modified`` flag is sticky: moving a knob back to its
original value keeps the asterisk on the hardware.  The GUI compares the
current edit against a snapshot taken when the preset was loaded/saved, so
returning to the original value clears the unsaved state again.
"""

from __future__ import annotations

from typing import Any

from .common import effect_catalog, effect_id_from_name, effect_params

Key = tuple[str, ...]


def _normalize(value: Any) -> Any:
    """Numbers from the device and from the UI must compare equal."""
    try:
        return round(float(value), 3)
    except (TypeError, ValueError):
        return value


def _flatten(state: dict) -> tuple[dict[Key, Any], dict[str, int]]:
    values: dict[Key, Any] = {}
    for key, field in (("volume", "presetVolume"), ("bpm", "presetBpm")):
        if state.get(field) is not None:
            values[(key,)] = _normalize(state[field])
    values[("clone",)] = bool(state.get("cloneMode"))

    for module, on in (state.get("moduleStates") or {}).items():
        values[("module", str(module))] = bool(on)

    effects: dict[str, int] = {}
    parameters = state.get("parameters") or {}
    for module, effect_name in (state.get("selectedEffects") or {}).items():
        module = str(module)
        effect_id = next(
            (fid for fid, name in effect_catalog(module) if name == effect_name), None
        )
        if effect_id is None:
            # NR has no effectTypes table; the device fixes it to Gate (id 1).
            effect_id = effect_id_from_name(effect_name)
        if effect_id is None:
            continue
        effects[module] = effect_id
        values[("effect", module)] = effect_id
        for descriptor in effect_params(effect_id):
            name = descriptor.get("name")
            param_values = parameters.get(module) or {}
            if name in param_values:
                values[("param", module, int(descriptor.get("algId", 0)))] = _normalize(
                    param_values[name]
                )
    return values, effects


class ChangeTracker:
    """Sparse overrides on top of the last loaded/saved state."""

    def __init__(self) -> None:
        self.baseline: dict[Key, Any] = {}
        self.current: dict[Key, Any] = {}
        self.effects: dict[str, int] = {}

    def capture(self, state: dict) -> None:
        """Use ``state`` as the clean reference point."""
        self.baseline, self.effects = _flatten(state)
        self.current.clear()

    def accept(self) -> None:
        """Promote the current edits to the reference point (after a save)."""
        self.baseline.update(self.current)
        self.current.clear()

    def set_current_from_state(self, state: dict) -> bool:
        """Load device state as current values without changing the baseline."""
        self.current, self.effects = _flatten(state)
        return self.dirty()

    def reset(self) -> None:
        self.baseline.clear()
        self.current.clear()
        self.effects.clear()

    def set(self, key: Key, value: Any) -> bool:
        self.current[key] = _normalize(value)
        return self.dirty()

    def drop_parameters(self, module: str) -> None:
        """Forget manual param edits when their parent effect is switched."""
        for key in [k for k in self.current if k[0] == "param" and k[1] == module]:
            del self.current[key]

    def drop_module(self, module: str) -> None:
        """Forget every edit for one pedal after it was restored."""
        for key in [
            key
            for key in self.current
            if len(key) >= 2 and key[0] in {"module", "effect", "param"} and key[1] == module
        ]:
            del self.current[key]

    def value(self, key: Key) -> Any:
        return self.current[key] if key in self.current else self.baseline.get(key)

    def original(self, key: Key) -> Any:
        """The value captured when the preset was loaded or saved."""
        return self.baseline.get(key)

    def is_modified(self, key: Key) -> bool:
        return key in self.current and self.current[key] != self.baseline.get(key)

    def dirty(self) -> bool:
        for key, expected in self.baseline.items():
            if self.value(key) != expected:
                return True
        return any(key not in self.baseline for key in self.current)
