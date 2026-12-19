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


class Fifo:
    def __init__(self, target_blocks=2, max_blocks=8):
        self.buf = np.zeros(0, np.float32)
        self.lock = threading.Lock()
        self.target = target_blocks * BLOCK
        self.max = max_blocks * BLOCK
        self.primed = False
        self.underruns = 0

    def write(self, x):
        with self.lock:
            self.buf = np.concatenate([self.buf, x])
            if len(self.buf) > self.max:                   # the output fell behind: drop the oldest
                self.buf = self.buf[-self.target:]
            if len(self.buf) >= self.target:
                self.primed = True

    def read(self, n):
        with self.lock:
            if not self.primed or len(self.buf) < n:
                if self.primed:
                    self.underruns += 1
                    self.primed = False
                return np.zeros(n, np.float32)
            out, self.buf = self.buf[:n], self.buf[n:]
            return out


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
                       "overloads": 0}
        self.worker = threading.Thread(target=self._work, daemon=True)
        self._stop = False
        self.worker.start()

    # ----------------------------------------------------------------- processing thread
    def _work(self):
        busy, n = 0.0, 0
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
            n += 1
            if n >= 50:
                self.status["cpu"] = round(100.0 * busy / (n * BLOCK / SR), 1)   # % of real time
                busy, n = 0.0, 0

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
    def _open(self, sd, kind, dev, cb):
        info = sd.query_devices(dev)
        api = _wasapi_index(sd)
        extra = None
        if api is not None and info["hostapi"] == api:
            try:
                extra = sd.WasapiSettings(auto_convert=True)   # Windows converts the rate (44.1 kHz mics etc.)
            except TypeError:
                extra = None
        if kind == "in":
            ch = min(2, int(info["max_input_channels"])) or 1
            s = sd.InputStream(device=dev, samplerate=SR, blocksize=BLOCK, channels=ch, dtype="float32",
                               latency="low", callback=cb, extra_settings=extra)
        else:
            ch = min(2, int(info["max_output_channels"])) or 1
            s = sd.OutputStream(device=dev, samplerate=SR, blocksize=BLOCK, channels=ch, dtype="float32",
                                latency="low", callback=cb, extra_settings=extra)
        s.start()
        self.streams.append(s)
        return info["name"]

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
                    self.status["cable"] = self._open(sd, "out", cable["id"], self._out_cb(self.cable_fifo))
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
