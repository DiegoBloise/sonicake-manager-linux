# Jam Session (experimental)

**Jam Session** is a toolbar button beside the settings gear, not a tab. It
opens a dedicated view for live use. The app starts idle: opening the view only
shows it, and audio starts only when **Monitor** is checked. Switching back to
presets keeps the audio running; closing the window stops everything.

A round red LED is always drawn on the **Jam Session** button. It lights up
while audio is live, so you can tell it is still active from any preset tab.
The button uses the same checked/unchecked style as the User/Factory preset
switch.

## What it does

- **Audio monitor** — captures the Pocket Master's USB audio input (the
  processed guitar sound) and plays it through the selected system output.
  Input/output, monitor gain and separate **vertical L/R level meters** are
  available; 44.1 kHz stereo 16-bit is used because both devices support it on
  the validated setup. One **Monitor** button opens and closes the device.
- **Tuner** — a large pedal-style display with YIN-style pitch detection on the
  same captured samples: big note, signed cents, frequency and a ±50-cent LED
  ladder instead of a thin progress bar. Pickup noise below an RMS gate is
  ignored. The **Pedal tuner** button sends CC 58 to the Pocket Master if it
  is connected.
- **Future tools** — the Metronome and Drum machine panels stay visible as
  disabled placeholders with the tooltip `em desenvolvimento`. They contain no
  timers, players, pattern data, MIDI notes or audio generation.

## Input and output devices

The Input/Output combos are populated as soon as Jam Session opens. The
circular arrow beside **Output** reloads them at any time without touching the
audio connection and tries to keep the current selections. Picking a different
Input or Output while **Monitor** is on switches the live stream immediately;
only changing the *backend* stops audio and needs **Monitor** pressed again. A
device whose name contains `Pocket` or `Sonicake` is preselected automatically
when the audio server exposes it. If both lists are empty, check that
PipeWire/PulseAudio (or JACK) is running. In the Flatpak build this also
requires the `--socket=pulseaudio` permission: without it QtMultimedia cannot
enumerate any device and the Pocket Master never appears. With no source or
sink available, the status shows `No audio devices available.` and **Monitor**
unchecks itself again.

In the panel, the backend/Input/Output combos share the same width on the
left, with the L/R meters beside them; **Monitor** and **Monitor gain** sit on
the row below, followed by the status and latency readouts.

## Audio backends and latency

The **Audio backend** combo offers two engines:

- **JACK (low latency)** — default when PipeWire-JACK / JACK is installed. A
  process callback runs at the server period instead of polling a Qt buffer,
  so monitoring and tuner audio follow the same timing model as a DAW. The
  estimated period is shown as **Estimated output latency**; on this setup it
  is roughly 2.7–5.3 ms at 48 kHz, depending on the PipeWire latency setting.
  Launching the app with `PIPEWIRE_LATENCY=128/48000` gets the lowest value.
  No new Python dependency is needed: the client is driven through `ctypes`.
  The Flatpak build also needs access to `xdg-run/pipewire-0`; without it the
  client cannot open and the view reports the reason before falling back to Qt.
- **Qt (compatible)** — QAudioSource/QAudioSink fallback at 44.1 kHz stereo
  16-bit, with a deliberately short 8 KiB sink buffer.

If JACK is present but cannot connect to the Pocket Master or output ports,
the Jam Session view falls back to the Qt backend and reports why. Changing
the backend closes the device; press **Monitor** again to resume. Switching to
preset tabs deliberately does not stop audio; the red dot on the toolbar button
shows that Session is still live.

MIDI CC support is fire-and-forget: the pedal does not ACK short messages.
SysEx preset editing is unchanged.

## Requirements

`numpy` (declared in `pyproject.toml`) is a runtime dependency for pitch
detection and metering. The Flatpak manifest no longer disables the BaseApp's
NumPy runtime. JACK/PipeWire-JACK is optional: if it is unavailable, the Qt
backend is selected automatically and the reason is kept in the status line.
MIDI SysEx preset editing works without an audio server; only Jam Session
needs one.
