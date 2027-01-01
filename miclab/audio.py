"""Live audio: your mic in, the cleaned voice out to the virtual mic (VB-CABLE) and, if you want, your headphones.

Every device runs on its own clock, so the outputs read from small FIFOs that stay ~2 blocks full:
if one runs ahead or behind (clock drift), a little is skipped or waited for - never a growing delay.
"""
import queue
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import dsp
from .wide import HALF, Wide

SR = dsp.SR
BLOCK = dsp.BLOCK
# what the virtual mic's playback side is called: VB-CABLE first, Voicemeeter's input as a fallback
CABLE_HINTS = ("cable input", "cable in 16", "vb-audio virtual cable", "voicemeeter input", "voicemeeter aux input",
               "voicemeeter vaio3 input")
CABLE_MIC_HINTS = ("cable output", "cable out 16", "voicemeeter out", "voicemeeter aux out", "voicemeeter vaio3 out")


# 21 Dec (his Recording 11: 7 holes of 5-8 ms in 21 s - the voice cut to silence and back instantly, while the Mic Lab's
# own buffer never ran dry): the sound devices' own buffers ran dry. Their callbacks need Python's lock, and with
# 'low' latency the device kept only a few ms in hand - a busy moment in the processing thread (slowest block 19 ms)
# made a callback late and Windows played silence. Now the outputs keep 30 ms in hand, Python hands its lock over
# every 1 ms instead of 5, and every device hiccup is counted for the log.
OUT_LATENCY = 0.03
SWITCH_INTERVAL = 0.001

# 20 Dec: exclusive mode for the cable made a robot voice on a real PC (5 ms of silence every 21 ms - the cable's
# sample format didn't match what was written), so the cable stays in Windows' shared mode.
EXCLUSIVE_CABLE = False


TAPS = 16


def both(x):
    """The same sound on the left and the right."""
    return np.repeat(x[:, None], 2, axis=1)


def slope(x, a, b):
    """A ramp from a to b that fits x (one channel, or left and right)."""
    r = np.linspace(a, b, len(x), dtype=np.float32)
    return r if x.ndim == 1 else r[:, None]


class Fifo:
    """Finished sound waiting for one output device. 20 Dec (a friend heard stutters while talking on default settings):
    it used to keep ~21 ms ready, and when it ran dry - a slow moment on that PC, or the output's clock running a hair
    faster than the mic's - it played nothing until it refilled: an audible gap in the middle of words. Now:
      - it starts with 3 blocks (32 ms) and grows by a block after any gap (up to 8 = 85 ms), so each PC finds its safe size
      - the two clocks are kept together by reading a tiny bit more or less (at most 0.2 %, inaudible) instead of skipping
      - a gap that still happens fades out and back in (no hard cut, no click)
    30 Dec: the cable takes 30 ms at a time (1440 samples) - more than the 32 ms start left any room for, so every start
    had a dropout or two in its first minutes. The first read now tells how much the device takes, and the cushion starts
    at that plus two blocks. After quiet minutes without a gap it shrinks again, one block at a time (never below that).
    1 Jan: it can hold left and right (Wide voice). It does so from the first wide block until the last one has been played;
    the rest of the time there is one channel and everything is counted as it always was."""
    MAX_STRETCH = 0.002
    CALM = 300.0                                     # seconds without a gap before it tries a block less

    def __init__(self, target_blocks=3, max_blocks=12):
        self.buf = np.zeros(0, np.float32)
        self.lock = threading.Lock()
        self.target = target_blocks * BLOCK
        self.max = max_blocks * BLOCK
        self.primed = False
        self.underruns = 0
        self.fade_in = False
        self.last = np.zeros(1, np.float32)          # the last sample played (a gap fades out from it)
        self.level = float(self.target)              # smoothed fill level, for the clock correction
        self.phase = 0.0                             # where between two samples the next read starts
        self.hist = None                             # the last samples played (the smooth curve looks back too)
        self.least = self.target                     # the smallest cushion that fits this device
        self.asked = 0                               # the most it took at once so far
        self.calm, self.calm_need = 0, self.CALM     # samples played since the last gap / seconds needed to shrink
        self.shrunk = False
        self.ending = False
        self.same = 0                                # since how many samples left and right are the same again

    def _fit(self, n):
        """The device takes n at a time: is the cushion big enough for that?"""
        self.asked = n
        self.least = max(self.least, (-(-n // BLOCK) + 2) * BLOCK)
        self.max = max(self.max, self.least + 6 * BLOCK)
        if self.target < self.least:
            self.target, self.level = self.least, float(self.least)
            if self.hist is None and len(self.buf) < self.target:      # nothing played yet: just wait a moment longer
                self.primed = False

    def finish(self):
        """Nothing more is coming on purpose ('Hear yourself' switched off): fade out, and don't call it a gap."""
        with self.lock:
            self.ending = self.primed
            if not self.primed:
                self.buf = self.buf[:0]

    def _channels(self, x):
        """Wide voice was switched on or off: make the sound that waits here and the new block x alike."""
        if x.ndim == 2:
            self.same = 0
            if self.buf.ndim == 1:
                self.buf, self.last = both(self.buf), both(self.last)
                self.hist = None if self.hist is None else both(self.hist)
        elif self.buf.ndim == 2:
            if self.same >= len(self.buf) + TAPS:                # everything wide has been played: one channel again
                self.buf, self.last = self.buf[:, 0].copy(), self.last[:, 0].copy()
                self.hist = None if self.hist is None else self.hist[:, 0].copy()
            else:
                self.same += len(x)
                x = both(x)
        return x

    def write(self, x):
        with self.lock:
            if x.ndim == 2 or self.buf.ndim == 2:
                x = self._channels(x)
            self.buf = np.concatenate([self.buf, x])
            if len(self.buf) > self.max:                   # the output fell far behind: drop the oldest
                self.buf = self.buf[-self.target:]
                self.phase, self.hist = 0.0, None
            if len(self.buf) >= self.target:
                self.primed = True

    def read(self, n):
        with self.lock:
            if n > self.asked:
                self._fit(n)
            if not self.primed or self.ending or len(self.buf) < n + 2:
                out = np.zeros((n,) + self.buf.shape[1:], np.float32)
                if self.primed:                            # ran dry: fade out what's left, then wait for a refill
                    self.primed = False
                    if not self.ending:
                        self.underruns += 1
                        self.target = min(self.target + BLOCK, max(8 * BLOCK, self.least + 2 * BLOCK))   # needs a bigger cushion
                        self.calm = 0
                        if self.shrunk:                    # the smaller one was too small: wait longer before trying again
                            self.calm_need, self.shrunk = min(self.calm_need * 2, 7200.0), False
                    self.ending = False
                    k = min(len(self.buf), n)
                    if k:
                        out[:k] = self.buf[:k] * slope(out[:k], 1.0, 0.0)
                    else:
                        f = min(n, 96)
                        out[:f] = self.last[-1:] * slope(out[:f], 1.0, 0.0)
                    self.buf = self.buf[:0]
                    self.phase, self.hist = 0.0, None
                    self.fade_in = True
                    self.last = out[-1:]
                return out
            # keep the fill level at the target: read up to 0.2 % more (too full) or less (running low)
            self.level += (len(self.buf) - self.level) * 0.02
            err = (self.level - self.target) / self.target
            ratio = 1.0 + max(-self.MAX_STRETCH, min(self.MAX_STRETCH, err * 0.01))
            # 20 Dec (a weird sound in his headphones): the read position's fraction of a sample used to be thrown
            # away every block - a tiny jump ~94 times a second. Now it carries over (self.phase), and the in-between
            # samples come from a 16-point windowed-sinc instead of a straight line.
            end = self.phase + n * ratio
            need = int(np.floor(end)) + TAPS // 2 + 1
            if (abs(ratio - 1.0) < 1e-9 and self.phase == 0.0) or len(self.buf) < need:
                out, self.buf = self.buf[:n].copy(), self.buf[n:]     # plain read (or not enough for a stretched one)
                self.phase, self.hist = 0.0, np.concatenate([self.hist if self.hist is not None else out[:0], out])[-TAPS:]
            else:
                pos = self.phase + np.arange(n, dtype=np.float64) * ratio
                i = np.floor(pos).astype(np.int64)
                t = pos - i
                b = self.buf if self.hist is None else np.concatenate([self.hist, self.buf])
                h = 0 if self.hist is None else len(self.hist)
                k = np.arange(-TAPS // 2 + 1, TAPS // 2 + 1)                 # 16 neighbours around each point
                idx = np.clip(i[:, None] + k[None, :] + h, 0, len(b) - 1)
                d = k[None, :] - t[:, None]
                w = np.sinc(d) * (0.42 + 0.5 * np.cos(np.pi * d / (TAPS // 2)) + 0.08 * np.cos(2 * np.pi * d / (TAPS // 2)))
                w /= w.sum(axis=1, keepdims=True)
                if b.ndim == 1:
                    out = np.sum(b[idx] * w, axis=1).astype(np.float32)          # windowed-sinc: clean even at 16 kHz
                else:
                    out = np.stack([np.sum(b[:, c][idx] * w, axis=1) for c in (0, 1)], axis=1).astype(np.float32)
                adv = int(np.floor(end))
                self.phase = end - adv
                self.buf = self.buf[adv:]
                kept = b[:h + adv]
                self.hist = kept[-TAPS:].copy()
            if self.fade_in:                               # back after a gap: fade in over ~2 ms
                f = min(n, 96)
                out[:f] *= slope(out[:f], 0.0, 1.0)
                self.fade_in = False
            self.last = out[-1:]
            self.calm += n
            if self.calm >= self.calm_need * SR:
                self.calm = 0
                if self.target > self.least:
                    self.target -= BLOCK
                    self.shrunk = True
            return out

    def ms(self):
        return round(1000.0 * self.target / SR)


def _sd():
    import sounddevice as sd
    return sd


# 21 Dec (Option C - a friend in a whole-screen Discord share heard his voice twice): kernel streaming (WDM-KS) hands
# the voice straight to VB-CABLE's driver, past the Windows sound mixer that screen shares listen to - like Voicemeeter's
# own routing. Tested on MooNxShaDoOW's PC (Recording 18 clean; his friend heard him once in a whole-screen share; WASAPI
# exclusive mode had chopped the voice twice). On every PC: the normal way if the driver refuses, and a check that
# tells you if the voice doesn't arrive at the virtual mic's other end.
KS_CABLE = True


def _ks_twin(sd, name):
    """The same device under the WDM-KS host API (kernel streaming names differ - matched on VB-Audio's cable)."""
    ks = next((i for i, h in enumerate(sd.query_hostapis()) if "wdm-ks" in h["name"].lower()), None)
    if ks is None:
        return None, []
    outs = [(i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["hostapi"] == ks and d["max_output_channels"] > 0]
    want = name.lower()
    low = [(i, n.lower()) for i, n in outs]
    if "vb-audio virtual cable" in want:
        for i, n in low:                                     # named like the WASAPI one
            if "vb-audio virtual cable" in n:
                return i, outs
        for i, n in low:                                     # VB-CABLE's kernel pin is "Output (VB-Audio Point)" on
            if "vb-audio point" in n and "voicemeeter" not in n:      # MooNxShaDoOW's PC (Voicemeeter's are "Voicemeeter Point N")
                return i, outs
    key = want.split("(")[0].strip()
    for i, n in low:
        if key and key in n and "voicemeeter" not in n:
            return i, outs
    return None, outs


def _wasapi_index(sd):
    for i, h in enumerate(sd.query_hostapis()):
        if "wasapi" in h["name"].lower():
            return i
    return None


_PA = threading.RLock()          # the sound library's device list: never read while it's being restarted


def list_devices(rescan=False):
    """Mics and outputs on the WASAPI host (what Windows' own Sound settings show)."""
    with _PA:
        return _list_devices(rescan)


def _list_devices(rescan):
    sd = _sd()
    if rescan:
        try:
            sd._terminate()
            sd._initialize()
        except Exception:
            pass
    api = _wasapi_index(sd)
    ins, outs = [], []
    for i, d in enumerate(sd.query_devices()):
        if api is not None and d["hostapi"] != api:
            continue
        item = {"id": i, "name": d["name"]}
        if d["max_input_channels"] > 0:
            ins.append(item)
        if d["max_output_channels"] > 0:
            outs.append(item)
    default_in = default_out = None
    if api is not None:
        h = sd.query_hostapis(api)
        default_in, default_out = h.get("default_input_device"), h.get("default_output_device")
    return {"inputs": ins, "outputs": outs, "default_in": default_in, "default_out": default_out}


def plain(name):
    """Windows numbers a device again when it's plugged into another port: 'Headphones (2- Arctis 7+)' is still it."""
    return re.sub(r"\((\d+)- ", "(", (name or "").strip()).lower()


def connected(kind):
    """The names of the mics ('Capture') / outputs ('Render') Windows has right now, or None if it can't tell. Read from
    the registry: the sound library only notices new devices when it's restarted, and that would cut your voice."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
        names = set()
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio" + "\\" + kind) as k:
            for i in range(winreg.QueryInfoKey(k)[0]):
                try:
                    with winreg.OpenKey(k, winreg.EnumKey(k, i)) as d:
                        if winreg.QueryValueEx(d, "DeviceState")[0] != 1:            # 1 = plugged in and switched on
                            continue
                        with winreg.OpenKey(d, "Properties") as p:
                            names.add(plain("%s (%s)" % (winreg.QueryValueEx(p, "{a45c254e-df1c-4efd-8020-67d146a850e0},2")[0],
                                                         winreg.QueryValueEx(p, "{b3f8fa53-0004-438e-9003-51a46e139bfc},6")[0])))
                except OSError:
                    continue
        return names
    except Exception:
        return None


class Comeback:
    """Is a missing device back? True once it has been there twice in a row (about 4 s, so Windows is done with it), and
    then not again for a while (10 s, 20 s ... 5 min), so a device that never works can't keep cutting the sound."""

    def __init__(self, kind):
        self.kind, self.seen, self.wait, self.next = kind, 0, 10.0, 0.0

    def check(self, name):
        there = connected(self.kind)
        if not name or there is None or plain(name) not in there:
            self.seen = 0
            if name and there is not None:
                self.wait, self.next = 10.0, 0.0
            return False
        self.seen += 1
        if self.seen < 2 or time.monotonic() < self.next:
            return False
        self.seen, self.next, self.wait = 0, time.monotonic() + self.wait, min(self.wait * 2, 300.0)
        return True


# other apps' virtual devices - fine to pick on purpose, but never chosen for you
VIRTUAL_HINTS = ("nvidia broadcast", "steam streaming", "voicemod", "krisp", "nahimic", "camo")


def is_virtual(name):
    n = (name or "").lower()
    return any(h in n for h in VIRTUAL_HINTS)


# Bluetooth headsets: while any app keeps their mic open, Windows switches the headset to hands-free (call) mode -
# the headphones then sound like an old radio, in every app. A mic app keeps the mic open all the time, so this
# would last as long as the Mic Lab runs. Never picked for you; if you pick it, the window says what happens.
HANDSFREE_HINTS = ("hands-free", "handsfree", "hands free", "ag audio")


def is_handsfree(name):
    n = (name or "").lower()
    return any(h in n for h in HANDSFREE_HINTS)


def is_cable(name):
    n = (name or "").lower()
    return any(h in n for h in CABLE_HINTS)


def is_cable_mic(name):
    n = (name or "").lower()
    return any(h in n for h in CABLE_MIC_HINTS)


def find_cable(devs):
    """VB-CABLE if it's there, else Voicemeeter's input."""
    cands = [d for d in devs["outputs"] if is_cable(d["name"])]
    cands.sort(key=lambda d: 0 if "cable" in d["name"].lower() else 1)
    return cands[0] if cands else None


def no_power_throttling(log=print):
    """21 Dec (known issue in voice apps - Voicemeeter's crackles 'when it goes in the background'): Windows 11 slows
    down programs that sit in the tray (EcoQoS / power throttling) - for a live voice that means late blocks and
    crackles. Opt this process out, and give it a slightly higher priority, like audio programs do."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class PPT(ctypes.Structure):
            _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        # 22 Dec: without these types the process handle (-1) was cut to 32 bits and Windows refused both calls
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.SetProcessInformation.restype = wintypes.BOOL
        k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k32.SetPriorityClass.restype = wintypes.BOOL
        proc = k32.GetCurrentProcess()
        ok = False
        for flags in (0x1 | 0x4, 0x1):       # EXECUTION_SPEED + IGNORE_TIMER_RESOLUTION, both off = never throttled.
            st = PPT(1, flags, 0)            # Windows 10 doesn't know the second one and refuses both together: then the first alone
            if k32.SetProcessInformation(proc, 4, ctypes.byref(st), ctypes.sizeof(st)):      # 4 = ProcessPowerThrottling
                ok = True
                break
        pr = bool(k32.SetPriorityClass(proc, 0x8000))                                         # ABOVE_NORMAL
        log("power throttling off: %s, priority above normal: %s" % (ok, pr))
        return ok
    except Exception as e:
        log("power throttling: %r" % (e,))
        return False


def _pro_audio_thread():
    """The processing thread joins Windows' 'Pro Audio' scheduling (MMCSS), like the device threads already do."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        avrt = ctypes.WinDLL("avrt")
        idx = ctypes.c_ulong(0)
        avrt.AvSetMmThreadCharacteristicsW("Pro Audio", ctypes.byref(idx))
    except Exception:
        pass


def _com_on():
    """Windows' sound streams only start on a thread where COM is switched on. Without it every start from the window
    (another mic) failed until the watchdog tried again, and the check below never ran at all."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.ole32.CoInitializeEx(None, 2)          # 2 = apartment, the kind PortAudio itself asks for
        except Exception:
            pass


def blip(up, pc=False):
    """The soft sound for a key: two short notes, down = muted, up = talking again. Three (pc): your PC's sound on / off."""
    n = int(0.055 * SR)
    t = np.arange(n) / SR
    env = np.sin(np.pi * np.arange(n) / n) ** 2
    notes = [np.sin(2 * np.pi * f * t) * env for f in (((523.0, 659.0, 784.0) if up else (784.0, 659.0, 523.0)) if pc
                                                                  else (587.0, 880.0) if up else (587.0, 392.0))]
    return (0.06 * np.concatenate(notes)).astype(np.float32)


class Engine:
    """Owns the streams and the sound chain. Everything that opens, closes or restarts sound devices runs on one thread
    of its own (self.ctl), one after the other - whoever asks for it."""

    def __init__(self, chain, log=print):
        self.chain = chain
        self.log = log
        self.lock = threading.RLock()
        self.q = queue.Queue(maxsize=32)
        self.cable_fifo = Fifo()
        self.mon_fifo = Fifo()
        self.streams = []
        self.last_in = 0.0
        self.started_at = 0.0
        self.status = {"running": False, "error": "", "input": "", "cable": "", "monitor": "", "cpu": 0.0,
                       "overloads": 0, "private": None}
        self.mode = ""
        self.ctl = ThreadPoolExecutor(1, "audio-control", initializer=_com_on)
        self.ctl_id = self.ctl.submit(threading.get_ident).result()
        self.check_stream = None
        self.mon_stream = None
        self.mon_lost = ""                         # the headphones that went away while 'Hear yourself' was on
        self.mon_at = 0.0
        self.mic_back, self.mon_back, self.cable_back = Comeback("Capture"), Comeback("Render"), Comeback("Render")
        self.mic_name, self.home_mic = "", ""      # the mic you use when you left the choice to Windows
        self.mon_chosen = ""
        self.pc, self.pc_volume = None, 0.6        # pcsound.PcSound, once you switched it on
        self.wide = Wide()
        self.tap = None                            # Voice Check: a list that gets the mic's blocks as they come in
        self.clip = None                           # [sound, position, name, alone] being played in your headphones
        self.latency = {"in": 0.0, "out": 0.0}
        self.worker = threading.Thread(target=self._work, daemon=True)
        self._stop = False
        try:
            import sys as _sys
            _sys.setswitchinterval(SWITCH_INTERVAL)   # the sound callbacks get Python's lock within 1 ms (was 5)
        except Exception:
            pass
        self.worker.start()

    def _do(self, fn, *a, **k):
        if threading.get_ident() == self.ctl_id:
            return fn(*a, **k)
        return self.ctl.submit(fn, *a, **k).result()

    # ----------------------------------------------------------------- processing thread
    def _work(self):
        _pro_audio_thread()
        busy, n = 0.0, 0
        worst, logged, last_gaps = 0.0, time.monotonic(), 0
        while not self._stop:
            try:
                x = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            t = time.perf_counter()
            tap = self.tap
            if tap is not None:
                tap.append(x)
            try:
                y = self.chain.process(x)
            except Exception as e:                                   # never take the mic down
                self.log("chain error: %r" % (e,))
                y = np.zeros(BLOCK, np.float32)
            try:
                s = self.chain.s
                y, side = self.wide.process(y, bool(s.get("wide")), s.get("wide_width", 1.0), s.get("wide_place", 0.0), s.get("wide_move"))
            except Exception as e:                                   # then without it
                self.log("wide voice: %r" % (e,))
                self.wide, side = Wide(), None
            out, pc = y, self.pc
            if pc is not None and pc.busy():                         # what your PC plays goes under your voice (to the others only)
                try:
                    out = pc.mix(y, self.pc_volume, self.chain.gate.hold > 0, self.chain.mute_g == 0.0)
                    st = self.chain.stats
                    st["out_rms"], st["out_peak"] = dsp.db(float(np.sqrt(np.mean(out * out)))), dsp.db(float(np.max(np.abs(out))))
                except Exception as e:
                    self.log("pc sound: %r" % (e,))
                    pc.set(False)
                    out, self.pc = y, None
            you = y
            if side is not None:                                     # left and right; what your PC plays stays in the middle
                lr = self.wide.spread(out, side)
                out, you = lr, lr if out is y else lr - (out - y)[:, None]
            self.cable_fifo.write(out)
            clip = self._next_clip()
            if clip is not None:
                hear = self.chain.s.get("monitor") and not clip[1]
                mine = you * float(self.chain.s.get("monitor_volume", 0.8)) if hear else None
                self.mon_fifo.write(clip[0] if mine is None else mine + (clip[0] if mine.ndim == 1 else clip[0][:, None]))
            elif self.chain.s.get("monitor"):
                self.mon_fifo.write(you * float(self.chain.s.get("monitor_volume", 0.8)))
            elif len(self.mon_fifo.buf) and not self.mon_fifo.ending:
                self.mon_fifo.finish()
            busy += time.perf_counter() - t
            worst = max(worst, time.perf_counter() - t)
            n += 1
            if n >= 50:
                self.status["cpu"] = round(100.0 * busy / (n * BLOCK / SR), 1)   # % of real time
                busy, n = 0.0, 0
            if time.monotonic() - logged > 60:                       # once a minute: any gaps? (for the log)
                late = (getattr(self, "cable_seen", None) or {}).get("late", 0) + self.status.get("mic_late", 0) \
                    + ((getattr(self, "mon_seen", None) or {}).get("late", 0) if self.chain.s.get("monitor") else 0)
                gaps = self.cable_fifo.underruns + self.mon_fifo.underruns + late
                self.status["gaps"] = gaps
                if gaps != last_gaps or worst > BLOCK / SR:
                    self.log("sound: %d gaps so far (late device callbacks: virtual mic %d, headphones %d, mic %d), buffer %d ms, "
                             "processing %.0f%% of real time, slowest block %.1f ms (limit %.1f), dropped input blocks %d"
                             % (gaps, (getattr(self, "cable_seen", None) or {}).get("late", 0),
                                (getattr(self, "mon_seen", None) or {}).get("late", 0), self.status.get("mic_late", 0),
                                self.cable_fifo.ms(), self.status["cpu"], worst * 1000, 1000.0 * BLOCK / SR,
                                self.status["overloads"]))
                last_gaps, worst, logged = gaps, 0.0, time.monotonic()

    # ----------------------------------------------------------------- short sounds in your headphones only
    def _next_clip(self):
        c = self.clip
        if c is None:
            return None
        seg = c[0][c[1]:c[1] + BLOCK]
        c[1] += BLOCK
        if c[1] >= len(c[0]) and self.clip is c:
            self.clip = None
        return (np.concatenate([seg, np.zeros(BLOCK - len(seg), np.float32)]) if len(seg) < BLOCK else seg), c[3]

    def play(self, y, name="", alone=True):
        """Play y in your headphones (never to the others). False: there's nothing to play it on."""
        if not self.status.get("monitor"):
            return False
        if time.monotonic() - max(self.mon_seen.get("t", 0.0), self.mon_at) >= 3.0:      # they fell asleep / were unplugged
            if not alone or not self.fix_monitor():
                return False
        # silence behind it, longer than the cushion: the end isn't cut off
        self.clip = [np.concatenate([np.asarray(y, np.float32), np.zeros(int(0.15 * SR), np.float32)]), 0, name, alone]
        return True

    def playing(self):
        c = self.clip
        return c[2] if c is not None else ""

    def stop_playing(self):
        c = self.clip
        if c is not None:                                    # fade out over one block instead of a hard cut
            rest = c[0][c[1]:c[1] + BLOCK]
            self.clip = [np.concatenate([rest * np.linspace(1, 0, len(rest), dtype=np.float32), np.zeros(int(0.15 * SR), np.float32)]), 0, "", c[3]]

    def delay_ms(self):
        """About how long your voice takes from the mic to the virtual mic."""
        s = self.chain.s
        proc = BLOCK * (1 + (3 if s.get("clean_on") and self.chain.cleaner else 0)) \
            + (127 if float(s.get("deess", 0)) > 0.001 else 0) + (1000 if abs(float(s.get("pitch", 0))) > 0.01 else 0) \
            + (HALF if s.get("wide") else 0)
        return int(round(1000.0 * (proc / SR + self.latency["in"] + self.latency["out"]) + self.cable_fifo.ms()))

    def _note_latency(self, which):
        try:
            v = float(self.streams[-1].latency)
            self.latency[which] = v if 0.0 <= v < 1.0 else 0.0
        except Exception:
            self.latency[which] = 0.0

    # ----------------------------------------------------------------- callbacks
    def _in_cb(self, indata, frames, t, flags):
        self.last_in = time.monotonic()
        if getattr(flags, "input_overflow", False):                  # the mic's sound was lost: this callback came late
            self.status["mic_late"] = self.status.get("mic_late", 0) + 1
        x = indata.mean(axis=1) if indata.shape[1] > 1 else indata[:, 0]
        x = np.ascontiguousarray(x, np.float32)
        # PortAudio usually hands us exactly BLOCK frames; re-chunk if not
        self._pending = np.concatenate([getattr(self, "_pending", np.zeros(0, np.float32)), x])
        while len(self._pending) >= BLOCK:
            blk, self._pending = self._pending[:BLOCK], self._pending[BLOCK:]
            try:
                self.q.put_nowait(blk)
            except queue.Full:
                self.status["overloads"] += 1

    @staticmethod
    def _out_cb(fifo, seen=None):
        def cb(outdata, frames, t, flags):
            if seen is not None:
                if getattr(flags, "output_underflow", False):        # the device played silence: a callback came late
                    seen["late"] = seen.get("late", 0) + 1
                if seen["calls"] < 2000:                             # what the device really asks for (for the log)
                    seen["calls"] += 1
                    seen["sizes"].add(int(frames))
                    seen["under"] += bool(getattr(flags, "output_underflow", False))
            if seen is not None:
                seen["t"] = time.monotonic()                         # the device is still asking (for healthy())
            y = fifo.read(frames)
            if y.ndim == 1:
                outdata[:] = y[:, None]
            else:                                                   # left and right (a device with one channel: your plain voice)
                outdata[:] = y if outdata.shape[1] == 2 else y.mean(axis=1, keepdims=True)
            if seen is not None and seen.get("check"):              # kernel-mode check: is the voice going out?
                if float(np.sqrt(np.mean(y * y))) > 0.006:            # about -45 dBFS: talking
                    seen["sent"] = seen.get("sent", 0) + 1
        return cb

    # ----------------------------------------------------------------- start / stop
    def _open(self, sd, kind, dev, cb, private=False):
        """private (the virtual mic's cable): WASAPI exclusive mode first - 20 Dec, a friend in his Discord live heard
        him twice: a whole-screen share records every app's sound, and the voice Mic Lab plays into the cable is app
        sound to Windows. In exclusive mode it goes to the cable directly, past Windows' mixer, where screen shares
        listen - so they can't pick it up. If the cable refuses (format, or another app holds it), the shared way."""
        info = sd.query_devices(dev)
        api = _wasapi_index(sd)
        wasapi = api is not None and info["hostapi"] == api
        tries = []
        if private and KS_CABLE and kind == "out":
            try:
                ks_dev, outs = _ks_twin(sd, info["name"])
            except Exception as e:
                ks_dev, outs = None, []
                self.log("cable: kernel streaming lookup failed (%s)" % str(e)[:120])
            if ks_dev is not None:
                tries.append(("kernel", None, (lambda: None), ks_dev))
                self.log("cable: kernel streaming to %s (of: %s)" % (sd.query_devices(ks_dev)["name"], "; ".join(n for _i, n in outs)[:1500]))
            else:
                self.log("cable: no kernel streaming twin for %s (WDM-KS outputs: %s)" % (info["name"], "; ".join(n for _i, n in outs)[:1500]))
        if private and wasapi and EXCLUSIVE_CABLE:
            for ch_ in (2, 1):
                tries.append(("exclusive", ch_, lambda: sd.WasapiSettings(exclusive=True), dev))
        tries.append(("shared", None, (lambda: sd.WasapiSettings(auto_convert=True)) if wasapi else (lambda: None), dev))
        err = None
        for mode, ch_, mk, dev_ in tries:
            info_ = info if dev_ == dev else sd.query_devices(dev_)
            try:
                try:
                    extra = mk()                                # Windows converts the rate (44.1 kHz mics etc.)
                except TypeError:
                    extra = None
                if kind == "in":
                    ch = min(2, int(info["max_input_channels"])) or 1
                    s = sd.InputStream(device=dev, samplerate=SR, blocksize=BLOCK, channels=ch, dtype="float32",
                                       latency="low", callback=cb, extra_settings=extra)
                else:
                    ch = ch_ or (min(2, int(info_["max_output_channels"])) or 1)
                    if ch > int(info_["max_output_channels"]):
                        continue
                    # exclusive / kernel: let the cable pick its own block size (PortAudio's re-chunking between our 512
                    # and the driver's own period was the 20 Dec robot voice: 5.4 ms holes every 21.3 ms)
                    s = sd.OutputStream(device=dev_, samplerate=SR, blocksize=0 if mode in ("exclusive", "kernel") else BLOCK,
                                        channels=ch, dtype="float32", latency=OUT_LATENCY,
                                        callback=cb, extra_settings=extra)
                s.start()
            except Exception as e:
                err = e
                if mode == "exclusive":
                    self.log("cable: exclusive mode refused (%s) - %s" % (str(e)[:120], "trying mono" if ch_ == 2 else "the shared way"))
                    continue
                if mode == "kernel":
                    self.log("cable: kernel streaming refused (%s) - the normal way" % str(e)[:160])
                    continue
                raise
            self.streams.append(s)
            if private:
                self.mode = mode
                self.status["private"] = mode in ("exclusive", "kernel")
                self.log("cable: %s mode%s" % (mode, (" (%s)" % info_["name"] if mode == "kernel" else "")
                                               + (" - screen shares can't pick up your voice" if mode in ("exclusive", "kernel")
                                                  else " - a whole-screen share in Discord may pick up your voice")))
            return info["name"]
        raise err or RuntimeError("no way to open %s" % info["name"])

    def stop(self):
        self._do(self._stop_streams)

    def _stop_streams(self):
        with self.lock:
            self._close_check()                    # before the sound library may be restarted under it
            for s in self.streams:
                try:
                    s.stop()
                    s.close()
                except Exception:
                    pass
            self.streams, self.mon_stream = [], None
            self.status["running"] = False

    def start(self, mic_name=None, monitor_name=None, rescan=False):
        """(Re)start with the chosen devices (by name, so the choice survives a reboot). Returns status."""
        return self._do(self._start, mic_name, monitor_name, rescan)

    def _start(self, mic_name, monitor_name, rescan):
        sd = _sd()
        self.mic_name = mic_name or ""
        with self.lock:
            self._stop_streams()
            self.status.update(error="", input="", cable="", monitor="", private=None, instead_of="", arrives=None)
            self.mode = ""
            devs = list_devices(rescan=rescan)

            def pick(items, name, default):
                for same in (lambda n: n == name, lambda n: plain(n) == plain(name)):
                    for d in items:
                        if name and same(d["name"]):
                            return d["id"]
                # nothing chosen yet: Windows' default, unless that's another app's virtual device (or a Bluetooth
                # hands-free mic while there's another one)
                real = [d for d in items if not is_virtual(d["name"])]
                wired = [d for d in real if not is_handsfree(d["name"])]
                if default is not None and any(d["id"] == default and not is_virtual(d["name"])
                                               and (not is_handsfree(d["name"]) or not wired) for d in items):
                    return default
                if real:
                    return (wired or real)[0]["id"]
                return default if default is not None and default >= 0 else None   # -1 = Windows has no default now

            mic = pick([d for d in devs["inputs"] if not is_cable_mic(d["name"])], mic_name, devs["default_in"])
            if mic is not None and is_cable_mic(sd.query_devices(mic)["name"]):
                # Windows' default mic is the virtual mic itself - that would loop; take the first real one
                real = [d for d in devs["inputs"] if not is_cable_mic(d["name"])]
                mic = real[0]["id"] if real else None
            cable = find_cable(devs)
            mon_choices = [d for d in devs["outputs"] if not is_cable(d["name"])]
            if (monitor_name or "") != self.mon_chosen:
                self.mon_lost, self.mon_chosen = "", monitor_name or ""      # you chose other headphones meanwhile
            if monitor_name and not any(plain(d["name"]) == plain(monitor_name) for d in mon_choices):
                self.mon_lost = monitor_name        # not there (yet): silence, not the speakers - they would echo into the mic
            if self.mon_lost and any(plain(d["name"]) == plain(self.mon_lost) for d in mon_choices):
                monitor_name, self.mon_lost = self.mon_lost, ""      # they're back
            mon = pick(mon_choices, monitor_name, devs["default_out"])
            if self.mon_lost:
                mon = None              # still away: don't jump to the speakers, they would echo into the mic
            if mon is not None and mon < 0:
                mon = None
            if mon is not None and is_cable(sd.query_devices(mon)["name"]):
                mon = mon_choices[0]["id"] if mon_choices else None
            if mic is None:
                self.status["error"] = "no_mic"
                return self.status
            self.chain.cleaner and self.chain.cleaner.reset()
            self.cable_fifo, self.mon_fifo = Fifo(), Fifo()
            try:
                self.status["input"] = self._open(sd, "in", mic, self._in_cb)
                self._note_latency("in")
                self.status["handsfree"] = is_handsfree(self.status["input"])
                if mic_name and plain(self.status["input"]) != plain(mic_name):
                    self.status["instead_of"] = mic_name             # yours isn't there: the window says so
                    self.log("the chosen mic (%s) isn't connected - using %s until it's back" % (mic_name, self.status["input"]))
                elif not mic_name:
                    # the choice is Windows': remember which mic that was, and go back when it's plugged in again (30 Dec: the
                    # voice stayed on the webcam's mic until the next start)
                    here, home = self.status["input"], self.home_mic
                    if home and not any(plain(d["name"]) == plain(home) for d in devs["inputs"]):
                        if getattr(self, "_last_mic", None) is not None:
                            self.status["instead_of"] = home
                    else:
                        self.home_mic = here
                if self.status["input"] != getattr(self, "_last_mic", None):
                    if getattr(self, "_last_mic", None) is not None and hasattr(self.chain, "new_mic"):
                        self.chain.new_mic()
                    self._last_mic = self.status["input"]
            except Exception as e:
                self.status["error"] = "mic_failed: %s" % e
                self.log(self.status["error"])
                self.stop()
                return self.status
            if cable is not None:
                try:
                    self.cable_seen = {"calls": 0, "sizes": set(), "under": 0}
                    self.status["cable"] = self._open(sd, "out", cable["id"], self._out_cb(self.cable_fifo, self.cable_seen),
                                                      private=True)
                    self._note_latency("out")
                    if self.status.get("private") and self.mode == "kernel":
                        ret = next((d for d in devs["inputs"] if is_cable_mic(d["name"])
                                    and ("cable" in d["name"].lower()) == ("cable" in cable["name"].lower())), None)
                        self.cable_seen["check"] = True
                        threading.Thread(target=self._check_kernel, args=(sd, ret, self.cable_seen), daemon=True).start()
                    seen = self.cable_seen
                    threading.Timer(5.0, lambda: self.log("cable: the device asks for blocks of %s frames, underflows %d (first %d calls)"
                                                          % (sorted(seen["sizes"])[:6], seen["under"], seen["calls"]))).start()
                except Exception as e:
                    self.status["error"] = "cable_failed: %s" % e
                    self.log(self.status["error"])
            if mon is not None:
                try:
                    self._open_monitor(sd, mon)
                except Exception as e:
                    self.log("monitor failed: %s" % e)
            self.status["monitor_lost"] = self.mon_lost
            self.status["running"] = True
            self.started_at = self.last_in = time.monotonic()
            return self.status

    # ----------------------------------------------------------------- the headphones ('Hear yourself')
    def _open_monitor(self, sd, dev):
        self.mon_dev, self.mon_at = dev, time.monotonic()
        self.mon_seen = {"calls": 0, "sizes": set(), "under": 0}
        self.status["monitor"] = self._open(sd, "out", dev, self._out_cb(self.mon_fifo, self.mon_seen))
        self.mon_stream = self.streams[-1]

    def monitor_quiet(self):
        """True when 'Hear yourself' is on but the headphones stopped asking for sound (unplugged, switched off)."""
        if not self.chain.s.get("monitor") or self.mon_lost or not self.status.get("monitor"):
            return False
        return time.monotonic() - max(self.mon_seen.get("t", 0.0), self.mon_at) >= 3.0

    def fix_monitor(self):
        """Open only the headphones again - your voice to the others isn't touched. Not possible: remember them."""
        return self._do(self._fix_monitor)

    def _fix_monitor(self):
        with self.lock:
            name, old = self.status.get("monitor"), self.mon_stream
            if old is not None:
                self.streams = [s for s in self.streams if s is not old]
                self.mon_stream = None
                try:
                    old.stop()
                    old.close()
                except Exception:
                    pass
            there = connected("Render")
            if there is None or plain(name) in there:
                try:
                    self.mon_fifo = Fifo()
                    self._open_monitor(_sd(), self.mon_dev)
                    self.log("headphones went quiet - opened again")
                    return True
                except Exception as e:
                    self.log("headphones: %s" % str(e)[:160])
            self.mon_lost = self.status["monitor_lost"] = name or ""
            self.status["monitor"] = ""
            self.log("headphones are gone (%s) - waiting for them" % name)
            return False

    def _open_check(self, sd, dev, cb):
        st = sd.InputStream(device=dev, samplerate=SR, blocksize=BLOCK, channels=1, dtype="float32", callback=cb)
        try:
            st.start()
        except Exception:
            st.close()
            raise
        self.check_stream = st
        return st

    def _close_check(self, only=None):
        st = self.check_stream
        if st is not None and (only is None or only is st):
            self.check_stream = None
            try:
                st.stop()
                st.close()
            except Exception:
                pass

    def _check_kernel(self, sd, ret, seen, need=40, wait=600.0):
        """While you talk, listen at the virtual mic's other end (CABLE Output) and see whether the voice really arrives.
        It only tells you (the window shows a card) - it never changes the way the voice goes to the cable: going past
        Windows' mixer is what keeps screen shares from sending your voice twice (30 Dec, on request)."""
        if ret is None:
            self.log("cable: arrival not checked (no CABLE Output to listen to)")
            return
        for go in (1, 2):                                               # silent once can be bad luck: look twice
            got = {"loud": 0}

            def cb(indata, frames, t, flags):
                if float(np.sqrt(np.mean(indata * indata))) > 0.001:      # about -60 dBFS: something arrived
                    got["loud"] += 1
            seen["sent"] = 0
            try:
                st = self._do(self._open_check, sd, ret["id"], cb)
            except Exception as e:
                self.log("cable: arrival not checked (%s)" % str(e)[:120])
                return
            t0 = time.monotonic()
            while time.monotonic() - t0 < wait and seen.get("check") and self.status.get("running") and self.cable_seen is seen:
                time.sleep(0.25)
                if seen.get("sent", 0) >= need:                     # ~0.5-1 s of talking went out
                    time.sleep(0.25)                                # ... and has had time to arrive
                    break
            self._do(self._close_check, st)
            if seen.get("sent", 0) < need or self.cable_seen is not seen or not self.status.get("running"):
                return                                              # you didn't talk yet / restarted - nothing to judge
            if got["loud"] >= max(3, need // 8):
                seen["check"] = False
                self.status["arrives"] = True
                self.log("cable: checked - your voice reaches the virtual mic")
                return
        seen["check"] = False
        self.status["arrives"] = False
        self.log("cable: your voice was sent but the virtual mic stayed silent (nothing was changed)")

    def healthy(self):
        """False when the mic stream has gone quiet at the device level (headset unplugged, driver reset)."""
        if not self.status.get("running"):
            return False
        now = time.monotonic()
        if now - self.last_in >= 2.5:
            return False
        # 21 Dec: the virtual mic's side can stop too (sleep / resume, a driver reset) while the mic still works -
        # then Discord hears nothing and nothing noticed. The cable asks for sound every few ms; 3 s without = dead.
        seen = getattr(self, "cable_seen", None)
        if self.status.get("cable") and seen is not None and now - self.started_at > 3.0:
            if now - seen.get("t", self.started_at) >= 3.0:
                return False
        return True

    def back(self):
        """'mic' / 'headphones' when something that was missing is plugged in again, else ''."""
        home = getattr(self, "home_mic", "")
        away = home if home and not self.mic_name and plain(self.status.get("input") or "") != plain(home) else ""
        if self.mic_back.check(self.status.get("instead_of") or away):
            return "mic"
        if self.chain.s.get("monitor") and self.mon_back.check(self.mon_lost):
            return "headphones"
        if self.status.get("running") and not self.status.get("cable"):
            # 30 Dec (audit): the virtual mic couldn't be opened (another program held it) or wasn't there yet: the window said
            # "Your mic is on", nobody heard you, and nothing tried again
            if self.cable_back.check(next((n for n in connected("Render") or () if is_cable(n)), "")):
                return "virtual mic"
        return ""

    def close(self):
        self._stop = True
        self.stop()
