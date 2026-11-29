# Sonicake Manager for Linux

[![tests](https://github.com/DiegoBloise/sonicake-manager-linux/actions/workflows/tests.yml/badge.svg)](https://github.com/DiegoBloise/sonicake-manager-linux/actions/workflows/tests.yml)

Open-source desktop manager for [Sonicake](https://www.sonicake.com/) guitar processors — for Linux, built on a clean, documented implementation of the device's published SysEx payload format and public protocol notes. No firmware internals involved.

Source: [github.com/DiegoBloise/sonicake-manager-linux](https://github.com/DiegoBloise/sonicake-manager-linux)

The goal is a fully native Linux experience for editing Sonicake processors: a PySide6 GUI, a scriptable CLI, and a reusable Python protocol library.

## Features (implemented)

![Current-preset editor](docs/screenshots/v0.2.0/editor.png)

- USB-MIDI connection through the ALSA sequencer (ctypes over `libasound` — no compiled dependencies, works alongside PipeWire/JACK)
- Device auto-discovery (Pocket Master and Q-series by name), or `SONICAKE_MIDI_ADDRESS=client:port`
- Preset number, 100 preset names (50 user + 50 factory), 5 user IR slot names, 5 user clone profile names, current preset state, global settings
- State decode: volume, BPM, module on/off, selected effects, per-module parameters, signal chain, footswitch assignments
- Edit the edit buffer: module on/off, effect selection, parameters, chain order, preset volume, amp mode, footswitch assignment
- Save the buffer to any of the 50 user slots
- Preset JSON export/import from the GUI (icon buttons beside BPM) or CLI (`export` / `import-preset --yes`); GUI imports are validated before any write reaches the pedal
- Whole-bank backup export (backup-only): `backup-all backup.json --bank all --yes`
- PySide6 GUI (current-preset editor, preset browser, IR/clone slot listing, global settings, unsaved-changes indicator) with English and Portuguese translations
- Experimental **Jam Session** view (toolbar pair beside settings): live guitar monitoring with optional low-latency JACK backend and software tuner; metronome/drum panels are visual placeholders (see [docs/session.md](docs/session.md))
- CLI (`sonicake-manager`) for scripting and debugging
- Packaged effect/parameter data tables; CRC-verified frames

## Not yet implemented

- IR upload and clone profile (NAM) management
- Restore-all from a full backup (backup-only export exists; factory writes are not supported)
- BLE-MIDI transport
- Factory preset writing (read/select only)

Contributions welcome — see [docs/architecture.md](docs/architecture.md).

## Supported devices

See [docs/devices.md](docs/devices.md). Developed and verified against a **Pocket Master**.

## Requirements

- Linux with ALSA (any distribution)
- Python ≥ 3.11 (`PySide6` and `numpy` are installed as package dependencies)
- `libasound` (always present on ALSA systems)
- For Jam Session: a running audio server (PipeWire/PulseAudio or JACK). Low-latency monitoring uses PipeWire-JACK/JACK when available; the Qt backend works without it.

## Install from source

```bash
git clone https://github.com/DiegoBloise/sonicake-manager-linux.git
cd sonicake-manager-linux
python3 -m venv .venv
.venv/bin/pip install .
.venv/bin/sonicake-manager-gui    # desktop app
.venv/bin/sonicake-manager --help # CLI
```

Or install directly into the current environment:

```bash
pip install git+https://github.com/DiegoBloise/sonicake-manager-linux.git
```

The GUI starts disconnected; pick your device in the toolbar combo (auto-detected) or set `SONICAKE_MIDI_ADDRESS=24:0`.

Once connected, the two icon buttons beside BPM export the edit buffer to JSON and import a validated JSON file back into it. Import asks for confirmation, replaces the current edit buffer, and leaves the result unsaved until you save a slot. See [docs/preset-files.md](docs/preset-files.md) for the format and validation rules.

The toolbar pair on the right switches between **Presets** and the experimental **Jam Session** view. Opening Jam Session does not start audio: choose Input/Output, then press **Monitor**. The Pocket Master's USB audio input is preselected when available; see [docs/session.md](docs/session.md).

CLI quick reference:

```bash
sonicake-manager list                 # list sequencer ports (* = device)
sonicake-manager info                 # current preset slot
sonicake-manager modified             # unsaved changes in the edit buffer?
sonicake-manager state                # full state dump, decoded (JSON)
sonicake-manager names                # list the 100 preset names
sonicake-manager ir-names             # list the 5 user IR slot names
sonicake-manager clone-names          # list the 5 user clone profile slot names
sonicake-manager select P03           # select user preset 3
sonicake-manager set DRV 0 40         # parameter: module, algId, value
sonicake-manager set-module DRV on    # toggle a module
sonicake-manager export preset.json   # export the edit buffer to JSON
sonicake-manager import-preset preset.json --yes   # replay it into the buffer
sonicake-manager backup-all backup.json --bank all --yes  # back up all slots
sonicake-manager save 1 --name TONE   # save edit buffer to user slot 1
```

## Flatpak

A Flatpak manifest lives in [`packaging/flatpak/`](packaging/flatpak/) and uses the `io.qt.PySide.BaseApp` base (Qt 6.11 / KDE Platform), so build times stay small and no PySide6 sources are compiled. Build and install locally with:

```bash
# flatpak-builder, if installed on the host:
flatpak-builder --user --install --force-clean build-dir packaging/flatpak/io.github.diegobloise.sonicake-manager-linux.yml

# or, on hosts without flatpak-builder (e.g. immutable systems):
flatpak --user install flathub org.kde.Sdk//6.11 io.qt.PySide.BaseApp//6.11 org.flatpak.Builder//stable
flatpak run org.flatpak.Builder --user --install --force-clean build-dir packaging/flatpak/io.github.diegobloise.sonicake-manager-linux.yml
```

USB-MIDI needs `/dev/snd/seq`; Flatpak has no dedicated sound-only device permission, so the manifest uses `--device=all`. Jam Session's input/output lists come from QtMultimedia, which needs the PulseAudio/PipeWire socket: the manifest also declares `--socket=pulseaudio` — without it both lists stay empty and the Pocket Master never appears. The low-latency JACK backend connects to the native `pipewire-0` socket, so the manifest additionally allows `xdg-run/pipewire-0`; without it JACK fails to open and the app falls back to Qt. No broad host filesystem permission is requested. The manifest has been built and smoke-tested locally (CLI runs, GUI imports with `QT_QPA_PLATFORM=offscreen`, the Pocket Master is enumerated as input and output, and the JACK client opens); it has not yet been submitted to Flathub. Other formats (AppImage, RPM, DEB) are planned.

## Protocol and data tables

The wire format (uniform nibble expansion, CRC-8/SMBUS, BLE-style `8080` header) is documented in [docs/protocol.md](docs/protocol.md) and [docs/protocol-requests.md](docs/protocol-requests.md). Preset JSON export/import is described in [docs/preset-files.md](docs/preset-files.md); the experimental Jam Session audio layer is described in [docs/session.md](docs/session.md). Repository layout, dependencies and packaging are in [docs/architecture.md](docs/architecture.md). The effect/parameter tables in `src/sonicake_manager/data/` are packaged JSON derived from the documented payload catalog.

## License

MIT. See [LICENSE](LICENSE).

This project is independent and not affiliated with Sonicake.

## Screenshots

The current-preset editor in different themes, captured from a Pocket Master. These captures predate the current UI: the live build also has icon-only Import/Export buttons beside BPM and the Presets/Jam Session toolbar pair.

![Metal Riff theme](docs/screenshots/v0.2.0/editor-metal-aggressive.png)

![Midnight Neon theme](docs/screenshots/v0.2.0/editor-midnight.png)

![Cyber PM theme](docs/screenshots/v0.2.0/editor-cyber-soft.png)

![Jazz Lounge theme](docs/screenshots/v0.2.0/editor-jazz-retro.png)

![Punk Magenta theme](docs/screenshots/v0.2.0/editor-punk-balanced.png)

![Sonicake Classic theme](docs/screenshots/v0.2.0/editor-classic.png)
