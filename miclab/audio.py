"""Live audio: your mic in, the cleaned voice out to the virtual mic (VB-CABLE) and, if you want, your headphones.

Every device runs on its own clock, so the outputs read from small FIFOs that stay ~2 blocks full:
if one runs ahead or behind (clock drift), a little is skipped or waited for - never a growing delay.
"""
import queue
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


# 20 Dec: exclusive mode for the cable made a robot voice on a real PC (5 ms of silence every 21 ms - the cable's
# sample format didn't match what was written), so the cable stays in Windows' shared mode.
EXCLUSIVE_CABLE = False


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

    def write(self, x):
        with self.lock:
            self.buf = np.concatenate([self.buf, x])
            if len(self.buf) > self.max:                   # the output fell far behind: drop the oldest
                self.buf = self.buf[-self.target:]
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
                    k = len(self.buf)
                    if k:
                        out[:k] = self.buf * np.linspace(1.0, 0.0, k, dtype=np.float32)
                    else:
                        f = min(n, 96)
                        out[:f] = float(self.last[-1]) * np.linspace(1.0, 0.0, f, dtype=np.float32)
                    self.buf = np.zeros(0, np.float32)
                    self.fade_in = True
                    self.last = out[-1:]
                return out
            # keep the fill level at the target: read up to 0.2 % more (too full) or less (running low)
            self.level += (len(self.buf) - self.level) * 0.02
            err = (self.level - self.target) / self.target
            ratio = 1.0 + max(-self.MAX_STRETCH, min(self.MAX_STRETCH, err * 0.01))
            m = n * ratio
            mi = int(np.ceil(m)) + 1
            if abs(ratio - 1.0) < 1e-6 or len(self.buf) < mi:
                out, self.buf = self.buf[:n].copy(), self.buf[n:]
            else:
                pos = np.arange(n, dtype=np.float64) * (m / n)
                out = np.interp(pos, np.arange(mi), self.buf[:mi]).astype(np.float32)
                adv = int(round(m))
                self.buf = self.buf[adv:]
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
        self.worker = threading.Thread(target=self._work, daemon=True)
        self._stop = False
        self.worker.start()

    # ----------------------------------------------------------------- processing thread
    def _work(self):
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
                gaps = self.cable_fifo.underruns + self.mon_fifo.underruns
                self.status["gaps"] = gaps
                if gaps != last_gaps or worst > BLOCK / SR:
                    self.log("sound: %d gaps so far, buffer %d ms, processing %.0f%% of real time, slowest block %.1f ms (limit %.1f), dropped input blocks %d"
                             % (gaps, self.cable_fifo.ms(), self.status["cpu"], worst * 1000, 1000.0 * BLOCK / SR,
                                self.status["overloads"]))
                last_gaps, worst, logged = gaps, 0.0, time.monotonic()

    # ----------------------------------------------------------------- callbacks
    def _in_cb(self, indata, frames, t, flags):
        self.last_in = time.monotonic()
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
    def _out_cb(fifo):
        def cb(outdata, frames, t, flags):
            y = fifo.read(frames)
            outdata[:] = y[:, None]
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
        if private and wasapi and EXCLUSIVE_CABLE:
            for ch_ in (2, 1):
                tries.append(("exclusive", ch_, lambda: sd.WasapiSettings(exclusive=True)))
        tries.append(("shared", None, (lambda: sd.WasapiSettings(auto_convert=True)) if wasapi else (lambda: None)))
        err = None
        for mode, ch_, mk in tries:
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
                    ch = ch_ or (min(2, int(info["max_output_channels"])) or 1)
                    if ch > int(info["max_output_channels"]):
                        continue
                    s = sd.OutputStream(device=dev, samplerate=SR, blocksize=BLOCK, channels=ch, dtype="float32",
                                        latency="low", callback=cb, extra_settings=extra)
                s.start()
            except Exception as e:
                err = e
                if mode == "exclusive":
                    self.log("cable: exclusive mode refused (%s) - %s" % (str(e)[:120], "trying mono" if ch_ == 2 else "the shared way"))
                    continue
                raise
            self.streams.append(s)
            if private:
                self.status["private"] = mode == "exclusive"
                self.log("cable: %s mode%s" % (mode, " - screen shares can't pick up your voice" if mode == "exclusive"
                                                     else " - a whole-screen share in Discord may pick up your voice"))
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
            self.status.update(error="", input="", cable="", monitor="")
            devs = list_devices(rescan=rescan)

            def pick(items, name, default):
                for d in items:
                    if name and d["name"] == name:
                        return d["id"]
                # nothing chosen yet: Windows' default, unless that's another app's virtual device
                if default is not None and any(d["id"] == default and not is_virtual(d["name"]) for d in items):
                    return default
                real = [d for d in items if not is_virtual(d["name"])]
                return real[0]["id"] if real else default

            mic = pick([d for d in devs["inputs"] if not is_cable_mic(d["name"])], mic_name, devs["default_in"])
            if mic is not None and is_cable_mic(sd.query_devices(mic)["name"]):
                # Windows' default mic is the virtual mic itself - that would loop; take the first real one
                real = [d for d in devs["inputs"] if not is_cable_mic(d["name"])]
                mic = real[0]["id"] if real else None
            cable = find_cable(devs)
            mon_choices = [d for d in devs["outputs"] if not is_cable(d["name"])]
            mon = pick(mon_choices, monitor_name, devs["default_out"])
            if mon is not None and is_cable(sd.query_devices(mon)["name"]):
                mon = mon_choices[0]["id"] if mon_choices else None
            if mic is None:
                self.status["error"] = "no_mic"
                return self.status
            self.chain.cleaner and self.chain.cleaner.reset()
            self.cable_fifo, self.mon_fifo = Fifo(), Fifo()
            try:
                self.status["input"] = self._open(sd, "in", mic, self._in_cb)
            except Exception as e:
                self.status["error"] = "mic_failed: %s" % e
                self.log(self.status["error"])
                self.stop()
                return self.status
            if cable is not None:
                try:
                    self.status["cable"] = self._open(sd, "out", cable["id"], self._out_cb(self.cable_fifo), private=True)
                except Exception as e:
                    self.status["error"] = "cable_failed: %s" % e
                    self.log(self.status["error"])
            if mon is not None:
                try:
                    self.status["monitor"] = self._open(sd, "out", mon, self._out_cb(self.mon_fifo))
                except Exception as e:
                    self.log("monitor failed: %s" % e)
            self.status["running"] = True
            self.started_at = self.last_in = time.monotonic()
            return self.status

    def healthy(self):
        """False when the mic stream has gone quiet at the device level (headset unplugged, driver reset)."""
        if not self.status.get("running"):
            return False
        return time.monotonic() - self.last_in < 2.5

    def close(self):
        self._stop = True
        self.stop()
