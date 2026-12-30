"""Voice Check (30 Dec): 3 seconds of your room, 12 seconds of you talking -> settings that fit your voice, your mic and
your room, and a before / after to listen to.

It listens only when you click. The recording stays in memory and is thrown away when you're done - it is never written
to disk. The thinking runs in a helper process of its own at low priority, so it can't make your live voice stutter.

How it decides (all measured, nothing guessed):
  room     - how far your voice is above the room's noise -> how hard the cleaner has to work (less is more natural)
  tone     - your voice's spectrum against the average speech spectrum of 12 languages (Byrne et al. 1994)
             -> Bass / Clarity / Air bring your mic towards it, on top of the Studio tone
  's'      - how much sharp 's' is left after that -> De-esser
  evenness - how much your loudness jumps between words -> Compressor; your softest syllables -> Gate
  level    - Mic boost only moves when the mic really comes in too quiet or too loud
Pitch, Volume, mute and 'Hear yourself' are yours: never touched."""
import json
import os
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from miclab import dsp                       # noqa: E402  (before numpy: it keeps numpy to one thread)
import numpy as np                           # noqa: E402

SR, BLOCK = dsp.SR, dsp.BLOCK
QUIET_S, TALK_S = 3.0, 12.0
QUIET_N, TALK_N = int(QUIET_S * SR / BLOCK), int(TALK_S * SR / BLOCK)
KEYS = ("input_gain", "clean_on", "strength", "tone", "low_cut", "bass", "clarity", "air", "gate", "compressor", "deess", "warmth", "auto_level")
MAGIC = b"MLVC"

# Byrne et al. 1994, long-term average speech spectrum (combined, third octaves, dB)
LTASS = {100: 54.4, 125: 57.7, 160: 56.8, 200: 60.2, 250: 60.3, 315: 59.0, 400: 62.1, 500: 62.1, 630: 60.5, 800: 56.8,
         1000: 53.7, 1250: 53.0, 1600: 52.0, 2000: 48.7, 2500: 48.1, 3150: 46.8, 4000: 45.6, 5000: 44.5, 6300: 44.3,
         8000: 43.7, 10000: 43.4, 12500: 41.3}


def levels(x):
    n = len(x) // BLOCK
    return 10 * np.log10(np.mean(np.square(x[:n * BLOCK].reshape(n, BLOCK)), axis=1) + 1e-12)


def mean_db(r):
    return float(10 * np.log10(np.mean(10 ** (np.asarray(r) / 10)) + 1e-12))


def run(chain, x):
    return np.concatenate([chain.process(x[i:i + BLOCK]) for i in range(0, len(x) - BLOCK + 1, BLOCK)])


def primed(model, settings, level):
    """A sound chain that already knows how loud you talk (as it does after a minute of real use)."""
    c = dsp.Chain(model)
    c.apply(**dict(settings, mute=False))
    lv = level + float(c.s["input_gain"])
    c.loud_db = lv + 3.0
    c.pre_db = min(max(-30.0 - c.loud_db, 0.0), 30.0) if c.s["clean_on"] else 0.0
    c.pre_applied = dsp.undb(c.pre_db)
    c.lifted = bool(c.s["clean_on"]) and bool(c.s["auto_level"])
    c.talk_db = lv + 3.0 + (c.pre_db if c.lifted else 0.0)
    return c


def between(v, a, b, out_a, out_b):
    """v from a to b -> out_a to out_b, held at the ends."""
    t = min(max((v - a) / float(b - a), 0.0), 1.0)
    return out_a + (out_b - out_a) * t


def step(v, s):
    return round(round(v / s) * s, 3)


def pitch_hz(y, talk):
    """About how high the voice is (middle value over the talking)."""
    got = []
    for b in np.where(talk)[0][::4]:
        f = y[b * BLOCK:b * BLOCK + 2048]
        if len(f) < 2048:
            break
        f = f * np.hanning(2048)
        ac = np.fft.irfft(np.abs(np.fft.rfft(f, 4096)) ** 2)
        k = int(np.argmax(ac[120:640])) + 120                        # 75 .. 400 Hz
        if ac[k] > 0.35 * ac[0]:
            got.append(SR / k)
    return float(np.median(got)) if len(got) >= 5 else 140.0


def spectrum(y, talk):
    w, acc, n = np.hanning(4096), 0.0, 0
    for b in np.where(talk)[0][::4]:
        f = y[b * BLOCK:b * BLOCK + 4096]
        if len(f) == 4096:
            acc, n = acc + np.abs(np.fft.rfft(f * w)) ** 2, n + 1
    fq = np.fft.rfftfreq(4096, 1.0 / SR)
    return {c: float(10 * np.log10(np.sum(acc[(fq >= c / 1.122) & (fq < c * 1.122)]) / max(n, 1) + 1e-12)) for c in LTASS} if n else None


def decide(raw, now, model):
    """raw = the quiet part + the talking, straight from the mic. -> (new settings, what was found) or a string: what's wrong."""
    raw = np.nan_to_num(np.asarray(raw, np.float32), nan=0.0, posinf=0.0, neginf=0.0)
    r = levels(raw)
    quiet, rest = r[int(0.5 * SR / BLOCK):QUIET_N], r[QUIET_N:]
    if len(rest) < 100 or r.max() < -100:
        return "nothing"
    noise = min(float(np.median(quiet)), float(np.percentile(rest, 10)))         # talked too early? then the pauses count
    guess = mean_db(rest[rest > rest.max() - 20])
    # your voice alone: everything off but the cleaner
    plain = dict(dsp.DEFAULTS, input_gain=0.0, strength=1.0, tone="natural", low_cut=False, gate=0.0, silence=False,
                 compressor=0.0, deess=0.0, warmth=0.0, auto_level=False)
    y = run(primed(model, plain, guess), raw)
    lag = 4                                                                      # the cleaner's and the gate's delay
    y = np.concatenate([y[lag * BLOCK:], np.zeros(lag * BLOCK, np.float32)])
    cl = levels(y)
    top = float(np.percentile(cl[QUIET_N:], 97))
    talk = cl > max(top - 25.0, -75.0)
    talk[:QUIET_N] = False
    if top < -68 or talk.sum() < 1.8 * SR / BLOCK or top < noise + 3.0:
        return "no_voice"
    voice, peak = mean_db(r[talk]), float(20 * np.log10(np.max(np.abs(raw)) + 1e-9))
    snr = voice - noise
    clips = int(np.sum(np.abs(raw) >= 0.999))
    new = {"clean_on": True, "tone": "studio", "low_cut": True, "auto_level": True}
    # Mic boost: only when it's really too quiet or too loud with the boost you have now
    g = float(now["input_gain"])
    if not -38.0 <= voice + g <= -17.0 or peak + g > -3.0:
        g = step(min(max(min(-27.0 - voice, -6.0 - peak), -12.0), 24.0), 0.5)
    new["input_gain"] = g
    # cleaner: what's left of the room under your words ends up about 60 dB below your voice
    new["strength"] = step(min(max((60.0 - snr) / 48.0, 0.75), 0.97), 0.01)
    # tone
    hz, sp = pitch_hz(y, talk), spectrum(y, talk)
    dev = {c: sp[c] - LTASS[c] for c in LTASS}
    mid = np.mean([dev[c] for c in (400, 500, 630, 800, 1000, 1250, 1600)])
    off = lambda *cs: float(np.mean([dev[c] for c in cs]) - mid)
    low = off(100, 125, 160) if hz < 150 else off(160, 200, 250)
    clear, air = off(2500, 3150, 4000, 5000), off(8000, 10000, 12500)
    new["bass"] = step(min(max(-0.6 * low, -5.0), 4.0), 0.5)
    new["clarity"] = step(min(max(-0.7 * clear, -4.0), 7.0), 0.5)
    new["air"] = step(min(max(-0.5 * air, -4.0), 4.0) * between(air, -26.0, -14.0, 0.0, 1.0), 0.5)   # nothing up there: leave it
    # softest syllables (relative to how the gate hears you) -> the gate stays below them
    soft = float(np.percentile(cl[talk], 8)) - (mean_db(cl[talk]) + 3.0)
    new["gate"] = step(min(max((soft - 6.0 + 40.0) / 30.0, 0.35), 0.7), 0.05)
    # evenness: how far 0.4 s stretches of talking are apart
    k = 38
    m = np.array([mean_db(cl[i:i + k][talk[i:i + k]]) for i in range(QUIET_N, len(cl) - k, k // 2) if talk[i:i + k].sum() > k // 2])
    spread = float(np.std(m)) if len(m) > 3 else 3.0
    new["compressor"] = step(between(spread, 2.0, 6.0, 0.25, 0.5), 0.05)
    new["warmth"] = 0.2
    # sharp 's' that's left once the tone is on
    c = primed(model, dict(plain, **{k_: new[k_] for k_ in ("tone", "low_cut", "bass", "clarity", "air")}, clean_on=False), voice)
    de = dsp.DeEsser()
    share, win = [], de.win
    t = run(c, y)
    for b in np.where(talk)[0]:
        f = t[max(0, (b + 1) * BLOCK - de.NFFT):(b + 1) * BLOCK]
        if len(f) == de.NFFT:
            p = np.abs(np.fft.rfft(f * win)) ** 2
            share.append(float(np.sum(p * de.detect) / (np.sum(p) + 1e-12)))
    sharp = float(np.percentile(share, 95)) if share else 0.3
    new["deess"] = step(between(sharp, 0.25, 0.75, 0.15, 0.55), 0.05)
    info = {"room": "quiet" if snr > 38 else "some" if snr > 22 else "loud",
            "mic": "loud" if clips > 20 else "quiet" if voice < -52 else "good",
            "voice_db": round(voice, 1), "noise_db": round(noise, 1), "peak_db": round(peak, 1), "hz": round(hz),
            "low": round(low, 1), "clear": round(clear, 1), "air": round(air, 1), "spread": round(spread, 1),
            "soft": round(soft, 1), "sharp": round(sharp, 2), "talk": round(float(talk.sum()) * BLOCK / SR, 1)}
    return new, info, voice


def listen(raw, settings, model, voice):
    """What the others would hear with these settings (only the talking), at one loudness so louder can't win."""
    c = primed(model, settings, voice)
    talk = raw[QUIET_N * BLOCK:]
    run(c, talk[:int(3 * SR / BLOCK) * BLOCK])                       # 3 s to settle, like in real use
    y = run(c, talk)
    r = levels(y)
    r = r[r > r.max() - 25]
    y = y * dsp.undb(-23.0 - mean_db(r))
    m = float(np.max(np.abs(y))) or 1.0
    return (y * min(1.0, 0.8 / m)).astype(np.float32)


def helper():
    """The helper process: request on stdin, answer on stdout."""
    i, o = sys.stdin.buffer, sys.stdout.buffer
    head = json.loads(i.readline())
    raw = np.frombuffer(i.read(head["n"] * 4), np.float32)
    got = decide(raw, head["settings"], head["model"])
    if isinstance(got, str):
        ans, a, b = {"error": got}, b"", b""
    else:
        new, info, voice = got
        a = listen(raw, head["settings"], head["model"], voice).tobytes()
        b = listen(raw, dict(head["settings"], **new), head["model"], voice).tobytes()
        ans = {"settings": new, "info": info, "a": len(a), "b": len(b)}
    o.write(MAGIC + json.dumps(ans).encode() + b"\n" + a + b)
    o.flush()


class VoiceCheck:
    """step: idle -> quiet -> talk -> work -> done / error"""
    KEEP = 600.0                                     # the recording is forgotten after 10 minutes at the latest

    def __init__(self, engine, settings, model, log=print):
        self.engine, self.settings, self.model, self.log = engine, settings, model, log
        self.lock = threading.Lock()
        self.run_no = 0
        self.proc = None
        self._clear()

    def _clear(self, step_="idle", error=""):
        self.step, self.error, self.result, self.sound = step_, error, None, {}
        self.blocks = None

    def state(self):
        n = len(self.blocks) if self.blocks is not None else 0
        left = QUIET_N - n if self.step == "quiet" else QUIET_N + TALK_N - n if self.step == "talk" else 0
        return {"step": self.step, "error": self.error, "left": max(0, int(np.ceil(left * BLOCK / SR))),
                "playing": self.engine.playing(), "result": self.result}

    def start(self):
        with self.lock:
            if self.step in ("quiet", "talk", "work"):
                return
            self.run_no += 1
            self._clear("quiet")
            self.engine.stop_playing()
            if not self.engine.status.get("running"):
                return self._clear("error", "no_mic")
            self.blocks = []
            threading.Thread(target=self._go, args=(self.run_no,), daemon=True, name="voice-check").start()

    def close(self):
        """Keep, cancel, window closed: forget the recording."""
        with self.lock:
            self.run_no += 1
            self.engine.tap = None
            self.engine.stop_playing()
            if self.proc is not None:
                try:
                    self.proc.kill()
                except OSError:
                    pass
            self._clear()

    def play(self, what):
        y = self.sound.get(what)
        if y is None:
            return self.engine.stop_playing()
        if not self.engine.play(y, what):
            self.error = "no_phones"
        else:
            self.error = ""

    def _go(self, no):
        blocks, need, t0 = self.blocks, QUIET_N + TALK_N, time.monotonic()
        self.engine.tap = blocks
        try:
            while len(blocks) < need:
                time.sleep(0.05)
                if no != self.run_no:
                    return
                if len(blocks) >= QUIET_N and self.step == "quiet":
                    self.step = "talk"
                if time.monotonic() - t0 > QUIET_S + TALK_S + 6.0:           # the mic went away meanwhile
                    return self._fail(no, "no_mic")
            self.engine.tap = None
            self.step = "work"
            raw = np.concatenate(blocks[:need])
            self.blocks = None
            t1 = time.monotonic()
            ans, a, b = self._ask(raw)
            del raw
            with self.lock:
                if no != self.run_no:
                    return
                if ans.get("error"):
                    return self._clear("error", ans["error"])
                self.result, self.sound = {"settings": ans["settings"], "info": ans["info"]}, {"before": a, "after": b}
                self.step = "done"
            self.log("voice check: %s -> %s (%.0f s)" % (json.dumps(ans["info"]), json.dumps(ans["settings"]), time.monotonic() - t1))
            t = threading.Timer(self.KEEP, lambda: self.close() if no == self.run_no else None)
            t.daemon = True
            t.start()
        except Exception as e:
            if no == self.run_no:
                self.log("voice check: %r" % (e,))
                self._fail(no, "failed")
        finally:
            if self.engine.tap is blocks:
                self.engine.tap = None

    def _fail(self, no, why):
        with self.lock:
            if no == self.run_no:
                self._clear("error", why)

    def _ask(self, raw):
        now = {k: v for k, v in self.settings().items() if k in dsp.DEFAULTS}
        head = json.dumps({"n": len(raw), "settings": now, "model": self.model}).encode() + b"\n"
        flags = 0x08000000 | 0x4000 if sys.platform == "win32" else 0       # no console window, below normal priority
        self.proc = p = subprocess.Popen([sys.executable, os.path.abspath(__file__)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, creationflags=flags)
        try:
            out, err = p.communicate(head + raw.tobytes(), timeout=120)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            raise RuntimeError("took too long")
        finally:
            self.proc = None
        at = out.find(MAGIC)
        if p.returncode or at < 0:
            raise RuntimeError("helper: %s" % err.decode("utf-8", "replace")[-300:])
        end = out.index(b"\n", at)
        ans, body = json.loads(out[at + len(MAGIC):end]), out[end + 1:]
        a, b = ans.get("a", 0), ans.get("b", 0)
        return ans, np.frombuffer(body[:a], np.float32), np.frombuffer(body[a:a + b], np.float32)


if __name__ == "__main__":
    helper()
