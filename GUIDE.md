# MooNxShaDoOW's Mic Lab - How-to Guide

**English** | [العربية](GUIDE.ar.md)

A step-by-step guide, from download to a great-sounding mic in Discord, OBS or your game.

---

## 1. Install (about 3 minutes)

1. Download **MooNxShaDoOWs-Mic-Lab-Setup.zip** from the **[latest release](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/releases/latest)** (under 200 KB - Setup fetches
   the rest).
2. Right-click the ZIP → **Extract All** → open the extracted folder.
3. Double-click **`Setup.bat`**. It builds the installer on your PC with the C# compiler that comes with Windows
   (a few seconds) and opens it.
   - If Windows asks first (*"Windows protected your PC"* or a security warning): choose **More info** → **Run anyway**
     (or **Run**). This appears for any new file that isn't from a big company - the Mic Lab is open source, you can
     read every line in this repository.
4. Follow the Setup pages:
   - **Folder** - keep the suggestion (`D:\MooNxShaDoOWs Mic Lab`) or pick your own.
     Avoid Program Files and OneDrive - Setup warns you if you pick one.
   - **Shortcuts / Start with Windows** - leave both ticked unless you don't want them.
   - **Install** - Setup downloads Python and a few small packages (~45 MB), checks each one, and builds the
     Mic Lab's window. Takes 1-3 minutes depending on your internet.
5. On the **VB-CABLE** page, click the button to open VB-Audio's official page (see step 2 below).
6. On the last page, tick **Open now** and click **Finish**.

## 2. One time only: the virtual mic (VB-CABLE)

Discord, OBS and games can't "see" the Mic Lab directly - they hear it through a free virtual cable.

1. On VB-Audio's page, download **VB-CABLE Driver** (free) and extract the ZIP.
2. Right-click **`VBCABLE_Setup_x64.exe`** → **Run as administrator** → **Install Driver**.
3. **Restart your PC.**

Already use **Voicemeeter**? Skip this - the Mic Lab finds Voicemeeter and sends to it instead.

## 3. Choose the Mic Lab in your apps

Pick **CABLE Output (VB-Audio Virtual Cable)** as the microphone:

| App | Where |
|---|---|
| **Discord** | User Settings → Voice & Video → **Input Device** → *CABLE Output*. Also turn **off** Discord's own *Noise Suppression* (Krisp), *Echo Cancellation* and *Automatic Gain Control* - the Mic Lab already cleans and levels your voice, and stacking them on top clips the starts of words and makes it sound robotic. |
| **OBS** | Settings → Audio → **Mic/Auxiliary Audio** → *CABLE Output*. Don't add a second noise filter on it. |
| **Games** (Valorant, CS2, Fortnite…) | In-game audio/voice settings → Input device → *CABLE Output*. If the game has no choice, set it as the Windows default (below). |
| **Windows default** | Settings → System → Sound → Input → choose *CABLE Output*. |
| **Zoom / Teams / browser calls** | Microphone settings → *CABLE Output*. |

Your **real** mic (headset, USB mic) stays selected **inside the Mic Lab** only.

## 4. First time in the Mic Lab

1. At the top, choose **your real microphone** (e.g. *HyperX QuadCast S*, *Arctis 7+ Chat*).
2. Talk normally and watch the **voice meter**:
   - green "good level" hint = perfect,
   - "too quiet" → raise **Mic boost** or move closer,
   - red clip warning → lower **Mic boost**.
3. Click **Studio sound** - one click for a clean, warm, broadcast-style voice. This is the best starting point.
4. Optional: turn on **Hear yourself** (with headphones!) to listen to exactly what others hear.

That's it - you can close the window. **The sound keeps running in the tray** (next to the clock).

## 5. What each part does

| Section | What it does | Tips |
|---|---|---|
| **Voice cleaner** | AI noise removal - keyboard, fans, AC, street, room noise. | Start at the default. Raise toward **Strong** for loud rooms; lower toward **Light** if your voice sounds thin. |
| **Voice tone** | Presets: Natural, Warm, Clear, Radio, Podcast, Phone, Studio, Broadcast. Plus **Bass / Clarity / Air** sliders and a rumble filter. | *Studio* or *Broadcast* for streaming; *Warm* for thin mics; *Clear* for muffled headsets. |
| **Mic quality** | **Gate** (silence between words), **Compressor** (evens your voice), **De-esser** (softens sharp "s"), **Warmth** (rich, tape-style tone). Each shows live what it's doing. **Total silence between words** (on by default): nothing at all goes out while you're quiet. | Gate a little if people hear breathing; De-esser up if "s" sounds hiss. |
| **Pitch** | Deeper or higher voice, ±12 semitones, keeping your voice's character. | -1 to -3 = deeper "radio" voice. Leave at 0 for natural. |
| **Level** | **Auto-level** keeps the same loudness whispering or shouting; a limiter stops clipping. | Keep it on for gaming. |
| **Hear yourself** | Plays your cleaned voice in your headphones. Choose the output device. | Use headphones, not speakers (speakers = echo). |
| **Setup** | Start with Windows, **Get VB-CABLE**, **Check again** (finds new devices), **Windows sound settings**. | Use **Check again** after plugging in a new mic. |

**Handy tricks**
- **Double-click any slider** to reset it to default.
- **Ctrl + M** mutes / unmutes the mic.
- **Pin** (title bar) keeps the window on top while you play.
- **Accent colours** (bottom) - same 5 as the Beat Lab. The **language** button in the title bar switches English / العربية.

## 6. The tray icon

Right-click the Mic Lab icon next to the clock:
- **Open Mic Lab** - shows the window
- **Mute my mic** - silences your mic everywhere
- **Quit** - stops the Mic Lab completely (your apps then hear nothing on *CABLE Output*)

## 7. Update

Download the new version and run its **`Setup.bat`**. It finds your install, closes the running Mic Lab and keeps
your settings.

## 8. Uninstall

**Settings → Apps → Installed apps → MooNxShaDoOW's Mic Lab → Uninstall** (or `Uninstall.exe` in its folder).
Tick **keep my settings** if you might come back. VB-CABLE is separate - remove it from VB-Audio's setup if wanted.

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| **Friends hear nothing** | Is the Mic Lab running (tray icon)? Is the app's mic set to **CABLE Output**? Is the Mic Lab muted? |
| **"One-time step: the virtual mic" card shows** | VB-CABLE isn't installed yet, or your PC wasn't restarted after installing it. |
| **"Can't hear a microphone"** | Plug your mic in, then click **Check again**. Check Windows Settings → Privacy → Microphone → *Let desktop apps access your microphone* is **On**. |
| **My voice cuts out** | Lower the **Gate**, lower the **Voice cleaner** strength, or raise **Mic boost**. |
| **Robotic / watery sound** | Turn off Discord's Noise Suppression (two cleaners fight). Lower the cleaner strength a bit. |
| **Echo** | Use headphones with *Hear yourself*, or turn *Hear yourself* off. |
| **People in my Discord live hear me twice** | Fixed in v1.0.7: the Mic Lab hands your voice straight to VB-CABLE's driver, past the Windows sound mixer that a whole-screen share records - so viewers hear you once, even when you share the whole screen. The log says *kernel mode* when it's on. On the rare PC where VB-CABLE refuses this, the Mic Lab uses the normal way (the log says *shared mode*) - then share a single window or game instead of the whole screen. Also check Windows Sound settings → Recording → *CABLE Output* → **Listen** → *Listen to this device* is **off**. |
| **Small stutters while I talk** | The Mic Lab keeps the mic's and the virtual mic's clocks together, gives itself a bigger cushion on slower PCs, and keeps 30 ms ready for Windows so a busy moment on your PC can't leave a tiny hole in your voice. The log notes any gap once a minute. |
| **My voice's loudness wobbles** | Fixed: auto-level now leaves more room, so the limiter only catches the odd peak. Want it louder? Raise **Output Volume** a little, not the mic boost. |
| **The window is blank when opened from the tray** | Fixed - update to the latest version. |
| **Unplugged my headset** | Plug it back in - the Mic Lab finds it again by itself within a few seconds. |
| **No sound after the PC wakes up from sleep** | The Mic Lab checks both your mic and the virtual mic every 2 seconds and reconnects by itself if either went quiet. |
| **My Bluetooth headphones sound like an old radio** | That's Windows, not the Mic Lab: while a Bluetooth headset's mic is in use, the headset switches to call mode. Use another mic (USB, the headset's cable, a webcam) - the Mic Lab never picks a Bluetooth headset mic for you and warns you if you choose one. |
| **The first word gets cut** | Fixed: the gate listens about 11 ms ahead, so it's already open when you start talking. |
| **How do I know there's a new version?** | The Mic Lab checks GitHub once a day and shows a small *Update available* card. *See what's new* opens the release page (notes + download); *Later* hides that version. Turn it off in Setup → *Tell me when there's an update*. It never downloads or installs anything by itself. |
| **Window won't open** | Run `Setup.bat` again (it repairs the install). |
| **"Windows cannot find Setup.exe" / Setup.exe vanished** | Your antivirus removed it. Windows Security → Virus & threat protection → **Protection history** → the Setup.exe entry → **Actions → Allow on device**, then run `Setup.bat` again. |
| **Still stuck** | Open an issue on GitHub and attach `user\log.txt` from the Mic Lab folder. |

## 10. Privacy

Everything runs **on your PC**. No account, nothing uploaded, no tracking. The window only talks to your own PC
(`127.0.0.1`).

---

Made by **MooNxShaDoOW** · MIT licence · Voice cleaner: DeepFilterNet3 (MIT / Apache-2.0) · Virtual mic: VB-CABLE by VB-Audio
