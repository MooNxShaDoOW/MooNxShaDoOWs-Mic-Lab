"""Live audio: your mic in, the cleaned voice out to the virtual mic (VB-CABLE) and, if you want, your headphones.

Every device runs on its own clock, so the outputs read from small FIFOs that stay ~2 blocks full:
if one runs ahead or behind (clock drift), a little is skipped or waited for - never a growing delay.
"""
import queue
import sys
import threading
import time

import numpy as np

from . import dsp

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


class Fifo:
    """Finished sound waiting for one output device. 20 Dec (Gk7o heard stutters while talking on default settings):
    it used to keep ~21 ms ready, and when it ran dry - a slow moment on that PC, or the output's clock running a hair
    faster than the mic's - it played nothing until it refilled: an audible gap in the middle of words. Now:
      - it starts with 3 blocks (32 ms) and grows by a block after any gap (up to 8 = 85 ms), so each PC finds its safe size
      - the two clocks are kept together by reading a tiny bit more or less (at most 0.2 %, inaudible) instead of skipping
      - a gap that still happens fades out and back in (no hard cut, no click)"""
    MAX_STRETCH = 0.002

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

    def write(self, x):
        with self.lock:
            self.buf = np.concatenate([self.buf, x])
            if len(self.buf) > self.max:                   # the output fell far behind: drop the oldest
                self.buf = self.buf[-self.target:]
                self.phase, self.hist = 0.0, None
            if len(self.buf) >= self.target:
                self.primed = True

    def read(self, n):
        with self.lock:
            if not self.primed or len(self.buf) < n + 2:
                out = np.zeros(n, np.float32)
                if self.primed:                            # ran dry: fade out what's left, then wait for a refill
                    self.underruns += 1
                    self.primed = False
                    self.target = min(self.target + BLOCK, 8 * BLOCK)      # this PC needs a bigger cushion
                    k = min(len(self.buf), n)
                    if k:
                        out[:k] = self.buf[:k] * np.linspace(1.0, 0.0, k, dtype=np.float32)
                    else:
                        f = min(n, 96)
                        out[:f] = float(self.last[-1]) * np.linspace(1.0, 0.0, f, dtype=np.float32)
                    self.buf = np.zeros(0, np.float32)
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
                self.phase, self.hist = 0.0, np.concatenate([self.hist if self.hist is not None else np.zeros(0, np.float32), out])[-TAPS:]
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
                out = np.sum(b[idx] * w, axis=1).astype(np.float32)          # windowed-sinc: clean even at 16 kHz
                adv = int(np.floor(end))
                self.phase = end - adv
                self.buf = self.buf[adv:]
                kept = b[:h + adv]
                self.hist = kept[-TAPS:].copy()
            if self.fade_in:                               # back after a gap: fade in over ~2 ms
                f = min(n, 96)
                out[:f] *= np.linspace(0.0, 1.0, f, dtype=np.float32)
                self.fade_in = False
            self.last = out[-1:]
            return out

    def ms(self):
        return round(1000.0 * self.target / SR)


def _sd():
    import sounddevice as sd
    return sd


# 21 Dec (Option C - a friend in a whole-screen Discord share heard his voice twice): kernel streaming (WDM-KS) hands
# the voice straight to VB-CABLE's driver, past the Windows sound mixer that screen shares listen to - like Voicemeeter's
# own routing. Tested on MooNxShaDoOW's PC (Recording 18 clean; his friend heard him once in a whole-screen share; WASAPI
# exclusive mode had chopped the voice twice). On every PC: the normal way if the driver refuses, and a check that the
# voice really arrives at the virtual mic's other end (else the normal way too).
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


def list_devices(rescan=False):
    """Mics and outputs on the WASAPI host (what Windows' own Sound settings show)."""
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
        st = PPT(1, 0x1 | 0x4, 0)            # EXECUTION_SPEED + IGNORE_TIMER_RESOLUTION, both off = never throttled
        ok = bool(k32.SetProcessInformation(proc, 4, ctypes.byref(st), ctypes.sizeof(st)))   # 4 = ProcessPowerThrottling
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


class Engine:
    """Owns the streams and the sound chain."""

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
        self.worker = threading.Thread(target=self._work, daemon=True)
        self._stop = False
        try:
            import sys as _sys
            _sys.setswitchinterval(SWITCH_INTERVAL)   # the sound callbacks get Python's lock within 1 ms (was 5)
        except Exception:
            pass
        self.worker.start()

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
            try:
                y = self.chain.process(x)
            except Exception as e:                                   # never take the mic down
                self.log("chain error: %r" % (e,))
                y = np.zeros(BLOCK, np.float32)
            self.cable_fifo.write(y)
            if self.chain.s.get("monitor"):
                self.mon_fifo.write(y * float(self.chain.s.get("monitor_volume", 0.8)))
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
            outdata[:] = y[:, None]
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
        if private and KS_CABLE and kind == "out" and not getattr(self, "no_kernel", False):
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
        with self.lock:
            for s in self.streams:
                try:
                    s.stop()
                    s.close()
                except Exception:
                    pass
            self.streams = []
            self.status["running"] = False

    def start(self, mic_name=None, monitor_name=None, rescan=False):
        """(Re)start with the chosen devices (by name, so the choice survives a reboot). Returns status."""
        sd = _sd()
        with self.lock:
            self.stop()
            self.status.update(error="", input="", cable="", monitor="", private=None)
            self.mode = ""
            devs = list_devices(rescan=rescan)

            def pick(items, name, default):
                for d in items:
                    if name and d["name"] == name:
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
            mon = pick(mon_choices, monitor_name, devs["default_out"])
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
                self.status["handsfree"] = is_handsfree(self.status["input"])
                if self.status["input"] != getattr(self, "_last_mic", None):
                    if getattr(self, "_last_mic", None) is not None and hasattr(self.chain, "new_mic"):
                        self.chain.new_mic()
                    self._last_mic = self.status["input"]
            except Exception as e:
                self.status["error"] = "mic_failed: %s" % e
                self.log(self.status["error"])
                self.stop()
                return self.status
            self._last_start = (mic_name, monitor_name)
            if cable is not None:
                try:
                    self.cable_seen = {"calls": 0, "sizes": set(), "under": 0}
                    self.status["cable"] = self._open(sd, "out", cable["id"], self._out_cb(self.cable_fifo, self.cable_seen),
                                                      private=True)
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
                    self.mon_seen = {"calls": 0, "sizes": set(), "under": 0}
                    self.status["monitor"] = self._open(sd, "out", mon, self._out_cb(self.mon_fifo, self.mon_seen))
                except Exception as e:
                    self.log("monitor failed: %s" % e)
            self.status["running"] = True
            self.started_at = self.last_in = time.monotonic()
            return self.status

    def _check_kernel(self, sd, ret, seen, need=40, wait=600.0):
        """Kernel mode on a PC we haven't seen: while you talk, listen at the virtual mic's other end (CABLE Output) and
        make sure the voice really arrives. Silence there while you talk = the wrong door: back to the normal way."""
        if ret is None:
            self.log("cable: kernel mode not checked (no CABLE Output to listen to)")
            return
        got = {"loud": 0}

        def cb(indata, frames, t, flags):
            if float(np.sqrt(np.mean(indata * indata))) > 0.001:      # about -60 dBFS: something arrived
                got["loud"] += 1
        try:
            st = sd.InputStream(device=ret["id"], samplerate=SR, blocksize=BLOCK, channels=1, dtype="float32", callback=cb)
            st.start()
        except Exception as e:
            self.log("cable: kernel mode not checked (%s)" % str(e)[:120])
            return
        t0 = time.monotonic()
        try:
            while time.monotonic() - t0 < wait and seen.get("check") and self.status.get("running"):
                time.sleep(0.25)
                if seen.get("sent", 0) >= need:                     # ~0.5-1 s of talking went out
                    break
        finally:
            try:
                st.stop()
                st.close()
            except Exception:
                pass
        if seen.get("sent", 0) < need or not seen.get("check"):
            return                                                  # you didn't talk yet / stopped - nothing to judge
        seen["check"] = False
        if got["loud"] >= max(3, need // 8):
            self.log("cable: kernel mode checked - your voice reaches the virtual mic")
            return
        self.log("cable: kernel mode sent your voice but the virtual mic stayed silent - switching to the normal way")
        self.no_kernel = True
        threading.Thread(target=lambda: self.start(*getattr(self, "_last_start", (None, None))), daemon=True).start()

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

    def close(self):
        self._stop = True
        self.stop()
