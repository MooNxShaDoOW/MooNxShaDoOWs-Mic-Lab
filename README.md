# MooNxShaDoOW's Mic Lab

[![Download](https://img.shields.io/github/v/release/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab?label=download&color=8b5cf6)](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/releases/latest) [![Downloads](https://img.shields.io/github/downloads/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/total?color=22d3ee)](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/releases/latest) [![Tests](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/actions/workflows/tests.yml/badge.svg)](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

A small, free mic app for Windows: it **cleans your voice live** (keyboard, fans, AC, street and room noise gone),
then lets you shape it - **voice tone presets, bass / clarity / air, pitch, auto-level** - and sends it to Discord,
OBS or any game as a normal microphone. Everything runs on your PC, on the CPU. No GPU, no account, nothing uploaded.

![Mic Lab](docs/screenshot.png)

- **Studio sound** - one click gives your mic a high-end, broadcast-style vocal chain: clean, warm, clear and even
- **Voice cleaner** - an AI noise remover made for live speech (DeepFilterNet3): about 30 ms of delay, a few percent
  of one CPU core, with a Light ↔ Strong slider. Quiet mics are lifted first, so soft voices never get cut.
- **Voice meter** - your mic and what others hear, with peak markers, a voice light, clip warnings and
  "too quiet / too loud / good level" hints
- **Voice tone** - Natural, Warm, Clear, Radio, Podcast, Phone, Studio, Broadcast - plus Bass, Clarity and Air sliders
  and a rumble filter
- **Mic quality** (Voicemeeter-style) - Gate, Compressor, De-esser (softens sharp "s") and Warmth (tape-style richness),
  each showing live what it's doing - and **total silence between words** (on by default): when you stop talking the mic
  fades out smoothly and sends true digital silence, not faint hiss
- **Pitch** - deeper or higher (±12 semitones), keeping your voice's character instead of a chipmunk / slowed-tape sound
- **Auto-level** - the same loudness whether you whisper or shout, and a limiter so it never clips
- **Hear yourself** - listen to the cleaned mic live on your headphones
- **Tray icon** - lives next to the clock: right-click to mute or quit; starts with Windows (switch it off in Setup)
- **Finds your mic again by itself** if you unplug / swap your headset
- The same 5 accent colours as the Beat Lab, English and Arabic, about **115 MB** installed

## Why the Mic Lab?

| | **Mic Lab** | NVIDIA Broadcast | Krisp | Discord's own noise suppression |
|---|---|---|---|---|
| Price | **Free, open source (MIT)** | Free | Free plan: 60 min/day of noise cancellation, then paid | Free |
| Graphics card | **None needed - runs on the CPU** | NVIDIA RTX 2060 or better | None | None |
| Account | **No** | No | Yes | Discord account |
| Works in | **Any app** (Discord, OBS, games, Zoom...) | Any app | Any app | Discord only |
| Tone, de-esser, compressor, pitch, auto-level | **Yes** | No | No | No |
| Voice meter (your mic and what others hear) | **Yes** | No | No | Input level only |

Honest downsides: Windows only, and it needs the free VB-CABLE driver once (Setup walks you through it).

## Install

> **New here?** The full step-by-step how-to (Discord / OBS / games setup, every slider explained,
> troubleshooting) is in **[GUIDE.md](GUIDE.md)** · بالعربي: **[GUIDE.ar.md](GUIDE.ar.md)**.


1. Download **[MooNxShaDoOWs-Mic-Lab-Setup.zip](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/releases/latest)** (under 200 KB) from the latest release, right-click it →
   **Extract All**.
2. Double-click **`Setup.bat`**. It builds the installer on your PC with the C# compiler that comes with Windows
   (a few seconds), then the setup window opens. If Windows asks first, choose **Run** (or **More info** → **Run anyway**).
   A setup window opens:
   - choose where it goes (it suggests `D:\MooNxShaDoOWs Mic Lab` - not Program Files or OneDrive),
   - it downloads Python and 7 small packages (about 45 MB) - each checked against its fingerprint - and builds the
     Mic Lab's own window with the C# compiler that comes with Windows,
   - it adds shortcuts, *Start with Windows* (your choice) and an entry in **Settings → Apps** (so it uninstalls like
     any program).
3. **One time: the virtual mic.** Discord / OBS / games hear the Mic Lab through **VB-CABLE**, a free virtual audio
   cable by VB-Audio. It can't be bundled, so Setup's last page opens its official page:
   download it, extract it, right-click **VBCABLE_Setup_x64** → *Run as administrator* → **Install Driver**,
   then restart your PC.
4. In Discord, OBS or your game, choose **CABLE Output** as the microphone. Done.

Already use **Voicemeeter**? The Mic Lab finds it and sends to *Voicemeeter Input* instead.

**Update:** run the new `Setup.bat` - it finds your install and keeps your settings.
**Uninstall:** Settings → Apps → *MooNxShaDoOW's Mic Lab* → Uninstall (or `Uninstall.exe` in its folder). You choose
whether your settings stay.

## Found a problem? Have an idea?

[**Report it here**](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/issues/new/choose) - a short form, takes a minute.
Feedback from real PCs is what makes the Mic Lab better (the first users already found and fixed three bugs).

## Requirements

- Windows 10 (version 1803 or newer) or Windows 11, 64-bit
- Any microphone. Any reasonably recent CPU - no graphics card needed.

## How it works

`mic → mic boost → voice cleaner → gate → voice tone → de-esser → compressor → warmth → pitch → auto-level → limiter → mute → CABLE Input (+ your headphones)`

All of it in 10.7 ms blocks at 48 kHz, in plain Python + numpy + ONNX Runtime (`miclab/dsp.py`).
The window (`MicLab.exe`) is the Mic Lab's own program with its own title bar, like the Beat Lab's: it shows a small
local page (`miclab/ui`) through WebView2 and talks only to `127.0.0.1` - other websites can't change your settings.
Closing it only closes the window; the sound keeps running in the tray.

| Folder / file | What's inside |
|---|---|
| `miclab/dsp.py` | the sound chain: cleaner, gate, tone, de-esser, compressor, warmth, pitch, auto-level, limiter |
| `miclab/audio.py` | live audio in/out (WASAPI), drift-safe buffers, VB-CABLE / Voicemeeter detection |
| `miclab/app.py` | settings, the tray icon, the window, the local API |
| `miclab/ui/` | the window's page (HTML/CSS/JS, no frameworks) |
| `launcher/MicLabWindow.cs` | `MicLab.exe`, the window itself (Setup builds it on your PC) |
| `installer/Setup.cs` | the installer / uninstaller - `Setup.bat` builds it on your PC (no prebuilt .exe to download) |
| `models/` | the voice cleaner model + its licences |
| `tests/` | `python -m unittest discover -s tests` (runs anywhere, with fake sound devices) |
| `miclab/selftest.py` | what Setup runs at the end to check the Mic Lab works on your PC |

## Credits

See [CREDITS.md](CREDITS.md). Made by **MooNxShaDoOW**. MIT licence.
