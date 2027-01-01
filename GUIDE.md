# MooNxShaDoOW's Mic Lab - How-to Guide

**English** | [العربية](GUIDE.ar.md)

The Mic Lab cleans your voice while you talk: keyboard, fans, AC and street noise go away, and your friends hear a clear, even voice.
This guide takes you from download to your first call, one click at a time. You don't need to know anything about sound.

*(Reading this from the zip? The pictures are in the [online guide](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/blob/main/GUIDE.md).)*

## The short version

1. [Download the zip](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/releases/latest), right-click it → **Extract All**, open the new folder and double-click **Setup.bat**.
2. Install the free virtual mic **VB-CABLE** when Setup asks, then **restart your PC**.
3. Open the Mic Lab, **choose your mic**, click **Fit it to my voice** and talk for 12 seconds.
4. In Discord or your game, choose **CABLE Output** as the microphone.

That's all. The rest of this page shows each step slowly, with pictures.

## Contents

**Set it up**
1. [Before you start](#before)
2. [Install the Mic Lab](#install)
3. [Install the virtual mic (VB-CABLE)](#cable)
4. [First time: ready in 3 steps](#first)
5. [Choose it in Discord, OBS and games](#apps)
6. [Check that it works](#check)

**Use it**

7. [Every day: the window and the icon next to the clock](#daily)
8. [Mute with one key, also inside a game](#mutekey)
9. [My sounds: switch your sound with one click](#sounds)
10. [Share your PC's sound](#pcsound)
11. [Advanced view: every control explained](#advanced)

**Look after it**

12. [Update](#update)
13. [Uninstall](#uninstall)
14. [Something isn't right?](#help)
15. [Privacy](#privacy)

---

<a id="before"></a>
## 1. Before you start

You need:

- **Windows 10** (version 1803 or newer) or **Windows 11**, 64-bit. Nearly every PC from the last years is fine.
- **Any microphone**: a headset, a USB mic or a webcam mic.
- **Internet** for the install, and about **300 MB** of free space.
- About **10 minutes**, with one restart of your PC.

You don't need a graphics card or an account, and it's free.

<a id="install"></a>
## 2. Install the Mic Lab

### Step 1 - Download it
Open the **[download page](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/releases/latest)**. Under **Assets**, click **MooNxShaDoOWs-Mic-Lab-Setup.zip**.
It's very small, because Setup fetches the rest later.

> Don't take *Source code (zip)*. That one is for programmers.

### Step 2 - Unpack it
1. Open your **Downloads** folder.
2. **Right-click** the zip → **Extract All...** → **Extract**.
3. A new folder opens. Go into **MooNxShaDoOWs-Mic-Lab**.

> Don't skip this. Setup can't work from inside the zip.

### Step 3 - Start Setup
Double-click **Setup.bat**. (Windows may show it only as **Setup**, with the type *Windows Batch File*.)
A small black window says *Preparing Setup...* for a few seconds, then the Setup window opens.

> **Did Windows ask something first?**
> - *"Windows protected your PC"*: click **More info**, then **Run anyway**.
> - *"Open File - Security Warning"*: click **Run**.
>
> Windows says this about new files that don't come from a big company. The Mic Lab is open source: anyone can read all of it on this page.

### Step 4 - Welcome
<img src="docs/guide/setup-1-welcome.png" width="560" alt="Setup, first page: Welcome">

Click **Next**.

### Step 5 - Choose the folder
<img src="docs/guide/setup-2-folder.png" width="560" alt="Setup, second page: the folder and two checkboxes">

Not sure? Change nothing and click **Next**.

- **The folder** is where the Mic Lab lives. The suggestion is fine. (No D: drive? Then Setup suggests a folder on C:.)
- **Desktop and Start menu shortcuts** makes the icons you open it with.
- **Start with Windows** means your mic is ready each time you turn on the PC. It starts quietly, without a window.

### Step 6 - Wait a moment
<img src="docs/guide/setup-3-installing.png" width="560" alt="Setup, third page: installing, with a green bar">

Setup downloads what it needs (about 45 MB), checks every file and tests that the Mic Lab works. This usually takes 1 to 3 minutes.
When the **Next** button lights up, click it.

- On a few PCs, Windows asks if a **Microsoft** installer (Visual C++) may run. Choose **Yes**.
- It says *Setup stopped*? Read the last line, check your internet and click **Try again**.

<a id="cable"></a>
## 3. Install the virtual mic (VB-CABLE)

**What is this?** Discord and games can only listen to a *microphone*. VB-CABLE is a free, invisible microphone: the Mic Lab puts your clean voice in,
and Discord takes it out. You install it **once**.

<img src="docs/guide/setup-4-vbcable.png" width="560" alt="Setup, fourth page: Get VB-CABLE">

*(You don't see this page? Then your PC already has a virtual mic. Go to [step 4](#first).)*

1. Click **Get VB-CABLE**. The official VB-Audio page opens in your browser.
2. Download the **VB-CABLE Driver** for Windows. The file is called **VBCABLE_Driver_Pack** and a number.
3. In your Downloads folder, **right-click** that zip → **Extract All...** → **Extract**.
4. In the new folder, find **VBCABLE_Setup_x64**. **Right-click** it → **Run as administrator** → **Yes**.
5. Click **Install Driver**. If Windows asks whether to install it, click **Install**. Wait until it says it's done.
6. Go back to the Mic Lab's Setup and click **Next**, then **Finish**.

<img src="docs/guide/setup-5-finished.png" width="560" alt="Setup, last page: The Mic Lab is installed">

7. **Restart your PC.** The virtual mic only works after a restart.

> **Can't hear your PC any more?** Windows sometimes makes the new cable your speakers. Click the **speaker icon** next to the clock,
> then the name or arrow above the volume bar, and choose **your headphones or speakers** again.

Do you use **Voicemeeter**? Then you can skip VB-CABLE. The Mic Lab finds Voicemeeter and uses it.

<a id="first"></a>
## 4. First time: ready in 3 steps

Open the Mic Lab with its icon on the desktop or in the Start menu. This is the **Simple view**, and it's all most people ever need:

<img src="docs/guide/simple-en.png" width="460" alt="The Mic Lab's Simple view">

**العربية؟** The button **ع** at the top switches the language.

### 1 - Choose your mic
Open the list and pick **your real microphone**, the one you talk into. Its name is usually on the box, for example *HyperX QuadCast* or *Arctis 7*.
Now talk. The **Your mic** bar should move.

> Don't pick *CABLE Output* here. That name is only for Discord and games.

### 2 - Let it fit your voice
Click **Fit it to my voice**. It's best to have your fan or AC running as it usually is.

1. **Stay quiet** for 3 seconds. The Mic Lab listens to your room.
2. **Talk normally** for 12 seconds. You can read the text on the screen, or say anything you like.

<img src="docs/guide/fit-talk-en.png" width="460" alt="Voice Check while you talk">

3. Put your headphones on and click **Before** and **After** to hear the difference.
4. Like it? Click **Keep the new sound**. Don't like it? Click **Stay with mine**. Nothing is lost either way.

<img src="docs/guide/fit-done-en.png" width="460" alt="Voice Check when it's done">

It listens only after you click, and the recording is never saved. New mic or new room? Just do it again.
(If you're in a call, the others hear you talk during the check.)

### 3 - Choose it in Discord or your game
That's the next section.

<a id="apps"></a>
## 5. Choose it in Discord, OBS and games

There's one rule for every program: **as the microphone, choose *CABLE Output (VB-Audio Virtual Cable)*.**
Your real mic is chosen only inside the Mic Lab.

### Discord
1. Click the **gear** at the bottom, next to your name.
2. On the left, click **Voice & Video**.
3. **Input Device** → **CABLE Output (VB-Audio Virtual Cable)**.
4. Leave **Output Device** on your headphones.
5. On the same page, turn **off** these three:
   - **Noise Suppression** (choose *None*)
   - **Echo Cancellation**
   - **Automatic Gain Control**

> **Why turn them off?** The Mic Lab already does this work. Two cleaners on top of each other cut off words and make you sound like a robot.

### OBS
1. **Settings** → **Audio**.
2. **Mic/Auxiliary Audio** → **CABLE Output** → **OK**.
3. Don't add another noise filter to it.

### Games
Open the game's **sound** or **voice chat** settings and choose **CABLE Output** as the microphone or input device.

**The game has no such choice?** Then make it the microphone for all of Windows:
**Windows Settings → System → Sound → Input → CABLE Output**.

### Zoom, Teams, WhatsApp, calls in the browser
Open the call's sound settings and choose **CABLE Output** as the microphone.

> **It isn't in the list?** Restart your PC first, then close and open the program again.

<a id="check"></a>
## 6. Check that it works

1. Look at the Mic Lab and talk. **Both bars** should move, and it should say **Good level** in green.
2. In Discord, open **Voice & Video** again and use the **Mic Test**. You hear yourself as your friends hear you.
3. Type on your keyboard without talking. You should hear nothing.

You can also switch on **Hear yourself** in the Mic Lab. Use **headphones** for this, because speakers make an echo. Switch it off again when you're done.

Everything fine? **You can close the window now.** Your mic keeps working.

---

<a id="daily"></a>
## 7. Every day: the window and the icon next to the clock

The Mic Lab lives **next to the clock**, at the bottom right of your screen. Don't see it? Click the small arrow **^** there.

- **Click with the right button** on the icon:
  - **Open Mic Lab** shows the window.
  - **Mute my mic** makes you silent in every program.
  - **My sounds** switches to another sound you saved.
  - **Quit** stops the Mic Lab. **Your friends can't hear you then**, until you open it again.
- Closing the window with **X** does *not* stop it.
- **A red mark** on the icon means you're muted.

What the window tells you:

| It says | What to do |
|---|---|
| **Your mic is on** | Nothing. You're ready. |
| **You're muted** | Click **Unmute**. |
| **Good level** | Perfect. |
| **Too quiet** | Move closer to the mic, or raise **Mic boost** in the Advanced view. |
| **Too loud** | Move back a little, or lower **Mic boost** in the Advanced view. |
| **Your mic itself is too loud!** | Turn the mic down with its own knob, or in Windows' sound settings. |
| A **yellow box** at the top | Read it. It says what's missing and has a button that helps. |

The **pin** at the top keeps the window in front of other windows.

<a id="mutekey"></a>
## 8. Mute with one key, also inside a game

<img src="docs/guide/mutekey-en.png" width="460" alt="The Mute key card">

1. Click **Advanced view** at the bottom and find **Mute key**.
2. Click **Choose a key** and press the key you want, for example **F8**.
3. Choose what it does:
   - **Press: mute on / off** - press once to mute, press again to talk.
   - **Hold: muted while you hold it** - good for a cough.
   - **Hold: heard only while you hold it** - push to talk.

Good to know:

- Choose a key your game **doesn't use**. The Mic Lab takes it in every program.
- You can use **F1 - F11**, Pause, Insert, Home and similar keys, the number pad, or a letter together with **Ctrl** or **Alt**. Mouse buttons don't work.
- A soft sound in your headphones tells you it worked. You can switch that off in the same card.
- It works while you run or crouch (Shift, Ctrl) in a game.
- **Remove** gives the key back.

<a id="sounds"></a>
## 9. My sounds: switch your sound with one click

Save how you sound now, and come back to it any time.

1. In the **Advanced view**, find **My sounds** and click **+ Save this sound**.
2. Type a name, for example *Gaming* or *Night*, and click **Save**.
3. Click a name to switch. You can do this in the Simple view and with the icon next to the clock too.

Changed something and like it better? Click **Update "name"**. You can keep up to 12 sounds.

<a id="pcsound"></a>
## 10. Share your PC's sound

Let your friends hear the video, song or game that's playing on your PC, softly under your voice.

<img src="docs/guide/pcsound-en.png" width="460" alt="Share your PC's sound">

1. In the **Advanced view**, find **Share your PC's sound** and switch it on.
2. Play something. Each program shows up as a button, and a **lit** button is being shared. Click one to leave it out.
3. Set **Volume** to how loud it may be. You don't have to watch it: loud things are turned down by themselves, and the music steps back while you talk.
4. **In Discord, Noise Suppression must be off**, or Discord removes the music.

**A key for it:** click **Choose a key** in the same card and press one, for example **F9**. In your headphones, three notes going up mean *on*, and three going down mean *off*.

Good to know:

- **Discord, Teams, Zoom and other call apps are never shared**, so your friends don't hear themselves.
- Are you in a call **in your browser**, or in a game **with voice chat**? Click that button off, or your friends hear themselves.
- Are you already sharing your screen **with sound** in Discord? Leave this off, or they hear everything twice.
- It goes out in **stereo**: left stays left and right stays right. Your friends hear that if the app sends your mic in stereo. In other apps they hear both sides together.
- **Mute** silences it too.
- It's always **off** again after the Mic Lab starts, so you never share something by accident.
- It needs Windows 10 version 2004 or newer.

<a id="advanced"></a>
## 11. Advanced view: every control explained

Click **Advanced view** at the bottom to see everything, and **Simple view** at the top to go back. Your sound is the same in both.
You can't break anything: **double-click a slider** to put it back, or click **Reset**. After *Studio sound* and *Reset* there's also an **Undo**.

<img src="docs/guide/sound-en.png" width="460" alt="Studio sound, Voice cleaner, Voice tone and Mic quality">

### ✦ Studio sound
One click for a full, clean, broadcast-style voice. A great place to start.

### Voice Check
The same as **Fit it to my voice** in the Simple view. It shows you what it would change.

### Voice cleaner
Removes keyboard, fans, AC, street and room noise.
- Others still hear noise? Move it toward **Strong**.
- Your voice sounds thin or watery? Move it toward **Light**.
- With an AC or a fan running, it cleans harder by itself.

### Voice tone
Choose a style with one click: *Natural, Warm, Clear, Radio, Podcast, Phone, Studio, Broadcast*. Then change it if you like:
- **Bass** makes your voice fuller.
- **Clarity** makes words easier to understand.
- **Air** makes it brighter.
- **Remove rumble** takes away desk bumps and traffic. Leave it on.

### Mic quality
- **Gate** closes your mic when you stop talking. Others hear your breath, or people far away? Raise it. Your quiet words get cut? Lower it.
- **Total silence between words** sends nothing at all while you're quiet. Leave it on.
- **Compressor** makes quiet and loud parts more even.
- **De-esser** softens a sharp *s*.
- **Warmth** adds a rich, full colour.

### Pitch
Makes your voice deeper or higher. **0** is your own voice, and **-1 to -3** gives a deeper radio voice.

### Wide voice
<img src="docs/guide/wide-en.png" width="460" alt="The Wide voice switch">

Your voice sounds bigger, spread out around your friends instead of one spot in the middle. It's off until you switch it on.
When it's on, you can shape it:
- **How wide**: from narrow to extra wide. *100%* is the clearest mix of both.
- **Where you sit for your friends**: move your voice to their left or right. If your friends use the Mic Lab too, everyone can pick a different place.
- **Movement around them**: your voice stays still, or moves slowly or fast from side to side. Good for stories and jokes.
- **Reset** puts all three back.

Good to know:
- Nice for chatting, singing and telling stories. **For gaming, leave it off**: a voice in the middle leaves the left and right free for footsteps.
- Your friends need headphones, and the app has to send your mic in **stereo**. Many call apps and games send it in mono: then everyone simply hears your normal voice.
- Want to hear it? Put on headphones and switch on **Hear yourself**.
- **My sounds** remembers it: save one sound with it on and one with it off, and switch with one click.

### Level
- **Auto-level** raises you when you talk quietly and holds you back when you shout. Leave it on.
- **Mic boost** makes a quiet mic louder.
- **Volume** is how loud you are for the others.

### Hear yourself
Plays your clean voice in your headphones. Choose the headphones in the list below it.

### Setup
<img src="docs/guide/setup-en.png" width="460" alt="The Setup card">

- **Microphone**: your real mic.
- **Start with Windows**: starts quietly when you turn on the PC.
- **Tell me when there's an update** and **Install updates automatically**: see [Update](#update).
- **Accent**: the colour of the window.
- **Windows sound settings**: opens them for you.
- **Check again**: click it after you plug in a new mic.

Under the meters you see the **delay** (how long your voice takes) and **dropouts** (tiny gaps). *No dropouts* is what you want.
**Ctrl + M** mutes while the Mic Lab's window is in front.

---

<a id="update"></a>
## 12. Update

Once a day the Mic Lab looks for a new version. If there is one, you see this:

<img src="docs/guide/update-en.png" width="460" alt="The update card">

- **Update now** does everything for you. It takes about half a minute, your mic pauses, and your settings stay.
- **See what's new** opens the page with the changes.
- **Later** hides this version.

**Do you want it to happen by itself?** Tick **From now on, install updates by themselves when the Mic Lab starts**. It never updates while you're using it.

**Is it safe?** Only the file from this project's own page is used, and it's checked first. The version you have is kept until the new one works. If something goes wrong, the old one comes back.

**Do you still have version 1.0.8 or older?** Those versions can't update by themselves. Download the new zip and run **Setup.bat** as in [step 2](#install). Setup finds your Mic Lab and keeps your settings.

<a id="uninstall"></a>
## 13. Uninstall

1. Open **Windows Settings → Apps** (on Windows 11, then **Installed apps**).
2. Find **MooNxShaDoOW's Mic Lab** → **Uninstall**.
3. **Keep my settings** is ticked, in case you come back. Untick it to remove everything.
4. Click **Uninstall**.

Then choose your real mic again in Discord and your games.
To remove VB-CABLE too, run **VBCABLE_Setup_x64** as administrator again and click **Remove Driver**.

<a id="help"></a>
## 14. Something isn't right?

**Try these three first. They fix most problems:**
1. Is the Mic Lab running? Look for its icon next to the clock.
2. Is the program's microphone set to **CABLE Output**?
3. Did you **restart your PC** after installing VB-CABLE?

### They can't hear me

| What happens | What to do |
|---|---|
| **Nobody hears me** | Do the three checks above. Then see if the Mic Lab says *You're muted*. |
| **"One-time step: the virtual mic"** | VB-CABLE isn't installed, or your PC wasn't restarted. See [step 3](#cable). |
| **"Can't hear a microphone"** | Plug in your mic and click **Check again**. Then look in Windows Settings → Privacy → Microphone: **Let desktop apps access your microphone** must be **On**. |
| **"Others can't hear you yet"** | Another program is holding the virtual mic. The Mic Lab keeps trying. Close other sound programs, or restart your PC. |
| **"Others may not hear you"** | In Windows' sound settings → Recording, check that *CABLE Output* isn't muted. Then click **Check again**. |
| **CABLE Output isn't in the list** | Restart your PC, then open that program again. |

### I don't sound good

| What happens | What to do |
|---|---|
| **I sound like a robot, or like I'm under water** | Turn off Discord's Noise Suppression, Echo Cancellation and Automatic Gain Control. Then move the **Voice cleaner** a little toward Light. |
| **My words get cut** | Lower the **Gate**, or raise **Mic boost**. Turn off Discord's three switches too. |
| **They hear people far away in my room** | Raise the **Gate** to 80 - 90 %. |
| **They hear an echo** | Use headphones, or switch **Hear yourself** off. |
| **I'm too quiet or too loud** | Do **Fit it to my voice** again, or change **Volume** in the Advanced view. |
| **Small gaps while I talk** | Look at *dropouts* in the Advanced view. If the number keeps growing, close heavy programs. |
| **My Bluetooth headphones sound like an old radio** | Windows does that while a Bluetooth *mic* is in use. Choose another mic in the Mic Lab (USB, webcam) and your headphones sound normal again. |

### In Discord and games

| What happens | What to do |
|---|---|
| **They hear me twice when I share my screen** | In Windows' sound settings → Recording → *CABLE Output* → **Listen**, the box *Listen to this device* must be off. Still twice? Share one window or the game instead of the whole screen. |
| **They don't hear my music** | Turn off Discord's Noise Suppression, and check that the program's button is lit in **Share your PC's sound**. |
| **They hear themselves** | You're sharing a program they talk through. Click its button off. |
| **The mute key does nothing in one game** | Another program may use that key, so choose a different one. If the game runs *as administrator*, start it normally, or mute with the icon next to the clock. |
| **They hear a little sound when I mute** | Untick *Soft sound in your headphones* under **Mute key**. |

### The PC and the program

| What happens | What to do |
|---|---|
| **I hear nothing on my PC since VB-CABLE** | Click the speaker icon next to the clock and choose your headphones or speakers again. |
| **I unplugged my headset** | Plug it back in. The Mic Lab finds it by itself, and uses another mic until then. |
| **The window won't open** | Run **Setup.bat** again. It repairs the install, and your settings stay. |
| **"Windows cannot find Setup.exe"** | Your antivirus removed it. Windows Security → Virus & threat protection → **Protection history** → the entry for *Setup.exe* → **Actions → Allow on device**. Then run **Setup.bat** again. |
| **"The update didn't work"** | You still have the version from before. Try again later, or run the new **Setup.bat** yourself. |
| **What is this in Task Manager?** | Everything is under one name, *MooNxShaDoOW's Mic Lab*. The Python and WebView2 parts below it are its sound and its window. |

**Still stuck?** [Tell us here](https://github.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/issues/new/choose). Attach the file `user\log.txt` from the Mic Lab's folder.
It's a public page, and the file names your sound devices and maybe your Windows name, so look at it before you send it.

<a id="privacy"></a>
## 15. Privacy

- Your voice is cleaned **on your own PC**. Nothing is uploaded.
- There's no account and no tracking.
- Voice Check's recording and the PC sound you share are never saved.
- The Mic Lab goes online for one thing: once a day it asks GitHub if there's a new version. You can switch that off.

---

Made by **MooNxShaDoOW** · MIT licence · Voice cleaner: DeepFilterNet3 (MIT / Apache-2.0) · Virtual mic: VB-CABLE by VB-Audio
