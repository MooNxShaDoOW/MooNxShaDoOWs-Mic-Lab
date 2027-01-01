"""MooNxShaDoOW's Mic Lab - the sound chain.

Everything runs on 512-sample blocks at 48 kHz (10.7 ms), in this order:

  mic -> input gain -> voice cleaner (DeepFilterNet3) -> gate -> tone (EQ + low-cut) -> de-esser
      -> compressor -> warmth -> pitch -> auto-level -> limiter -> mute -> out (virtual mic + monitor)

Only numpy and onnxruntime - no GPU, no PyTorch.
"""
import math
import os

# numpy's maths library reserves about 30 MB for every CPU core when it starts (about 750 MB on a 24-thread PC) for helper
# threads these small blocks never use. Has to be set before numpy is loaded.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np                              # noqa: E402

SR = 48000
BLOCK = 512


def db(x):
    return 20.0 * math.log10(max(float(x), 1e-9))


def undb(d):
    return 10.0 ** (d / 20.0)


class Usual:
    """Your usual level at one place in the chain: an average over your last few seconds of talking. In the very first words
    there is nothing to average yet (and they begin softly), so it starts from a guess and hands over to the average."""

    def __init__(self, over=3.0):
        self.over = over
        self.db = -30.0
        self.forget()

    def forget(self):
        self.mean, self.heard = None, 0.0        # heard: seconds of talking behind it

    def shift(self, d):
        self.db += d
        if self.mean is not None:
            self.mean += d

    def feed(self, lvl, guess=None):
        dt = BLOCK / SR
        self.heard = min(self.heard + dt, self.over)
        self.mean = lvl if self.mean is None else self.mean + (lvl - self.mean) * (1 - math.exp(-dt / max(self.heard, 0.35)))
        w = 1.0 if guess is None else min(self.heard / 2.0, 1.0)
        self.db = self.mean * w + (guess or 0.0) * (1.0 - w)
        return self.db


def fade(old, new):
    """From one version of the sound to another across a block, so a changed setting never clicks."""
    r = np.linspace(0.0, 1.0, len(new), dtype=np.float32)
    return (old * (1.0 - r) + new * r).astype(np.float32)


class TalkLevel:
    """How loud YOU usually talk: up to the loudest moment at once, then down only 6 dB a minute - so a quieter voice in
    the room or sound leaking from headphones is never taken for you.

    The one weakness of that: after a shout or a bump on the desk your normal voice counted as "background" and was kept
    out for up to two minutes. So it remembers how loud you were BEFORE a sudden jump, and goes back to that when the bump
    was too short to be talking, or as soon as you talk at your usual level again. Someone clearly quieter than you
    doesn't bring it back, and after 6 s of talking at the new level that level is simply you.

    30 Dec: a test version followed an average of the last seconds instead. Typing in the pauses pulled that down, and the
    voice came out 2-3 dB too loud and squashed by the limiter. In normal use this must give the very same numbers as
    1.0.8 (test_usual_level_like_before)."""
    JUMP = 12.0                 # dB above the loudest you usually are: a shout, a bump (emphasis is less)
    SURE = 10.0                 # seconds of clear words before it knows how loud you usually are
    WORD = 12                   # blocks in a row (0.13 s) = talking, not typing

    def __init__(self, start):
        self.db = float(start)
        self.top = self.db      # the loudest of your usual talking (doesn't sink while you're quiet)
        self.known = 0.0        # seconds of words heard at that level
        self.run = 0
        self.much = 0.0         # seconds at jumped-to levels lately
        self._calm()

    def _calm(self):
        self.base = None        # your usual level, while something much louder is (or was just) going on
        self.loud = 0.0         # seconds at the new level / blocks since / blocks at your usual level again / seconds
        self.since = self.back = 0
        self.age = 0.0

    def shift(self, d):         # the gain in front of it changed: what it learned moves along
        self.db += d
        self.top += d
        if self.base is not None:
            self.base += d

    def set(self, v):
        self.db = self.top = float(v)
        self._calm()

    def steady(self):
        """How loud you are, for the automatic boost: once it knows you, a long silence must not make it forget (30 Dec: after
        minutes of quiet the first word came in far too loud)."""
        return max(self.db, self.top - 6.0) if self.known >= self.SURE and self.base is None else self.db

    def feed(self, r, speech=True):
        dt = BLOCK / SR
        self.run = self.run + 1 if speech else 0
        word = self.run >= self.WORD
        self.db = max(r, self.db - 0.1 * dt)
        self.much *= 1.0 - dt / 60.0
        if self.base is None:
            if r > self.top + self.JUMP:
                if self.known >= self.SURE:
                    self.base = self.top
                elif word:                                             # still getting to know you: start again from here
                    self.top, self.known = float(r), 0.0
            elif word and r > self.db - 12.0:
                self.known += dt
                self.top = max(float(r), self.top - 0.1 * dt)
        if self.base is not None:
            self.age += dt
            if r > (self.base + self.db) / 2.0:
                self.loud += dt
                self.much += dt
                self.since = self.back = 0
            else:
                self.since += 1
                self.back += word and r > self.base - 10.0
            if self.much >= 6.0 or self.age > 300.0:                   # that's how loud you are now
                self.set(self.db)
                self.known = 0.0
            elif self.back >= self.WORD or (self.loud < 0.15 and self.since >= 25):
                self.set(max(self.base, r))
        return self.db


# --------------------------------------------------------------------------- voice cleaner
class Cleaner:
    """DeepFilterNet3 in streaming form (one 512-sample hop per call, all its memory passed in and out).

    strength 0..1 - how much of the noise is removed (1 = all of it the model can find).
    The model delays the voice by 3 hops (32 ms); the untouched path is delayed the same so the blend lines up.
    """
    DELAY = 3 * BLOCK

    def __init__(self, model_path, threads=1):
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        so.log_severity_level = 3
        self.sess = ort.InferenceSession(model_path, so, providers=["CPUExecutionProvider"])
        self.inputs = self.sess.get_inputs()
        self.out_names = [o.name for o in self.sess.get_outputs()]
        self.reset()

    def reset(self):
        st = {}
        for i in self.inputs[1:]:
            st[i.name] = np.zeros(i.shape, np.float32)
        st["erb_norm_state"] = np.linspace(-60.0, -90.0, 32).astype(np.float32)
        st["band_unit_norm_state"] = np.linspace(0.001, 0.0001, 96).astype(np.float32).reshape(1, 96, 1)
        self.state = st
        self.dry = np.zeros(self.DELAY + BLOCK, np.float32)

    def process(self, x, strength):
        x = np.asarray(x, np.float32)
        feed = {"input_frame": x}
        feed.update(self.state)
        res = self.sess.run(None, feed)
        wet = res[0]
        for name, val in zip(self.out_names[1:], res[1:]):
            self.state[name[4:]] = val          # "new_xxx" -> "xxx"
        # the untouched voice, delayed to line up with the cleaned one
        self.dry = np.concatenate([self.dry[BLOCK:], x])
        dry = self.dry[:BLOCK]
        if not np.all(np.isfinite(wet)):        # never let a bad frame through
            self.reset()
            return dry
        s = min(max(float(strength), 0.0), 1.0)
        if s >= 0.999:
            return wet
        keep = undb(-48.0 * s)                  # how much of the noisy original stays in
        return wet * (1.0 - keep) + dry * keep


# --------------------------------------------------------------------------- tone (EQ)
TONES = {
    # name: (bass, mud, clarity, air) in dB - bass shelf 120 Hz, mud dip 300 Hz, clarity peak 3.5 kHz, air shelf 10 kHz
    "natural": (0.0, 0.0, 0.0, 0.0),
    "warm":    (3.0, 1.0, -1.0, -1.5),
    "clear":   (-1.0, -3.0, 3.0, 2.0),
    "radio":   (4.5, -3.0, 3.0, 1.0),
    "podcast": (2.0, -2.0, 2.0, 1.0),
    "phone":   (0.0, 0.0, 4.0, 0.0),        # plus a 300-3400 Hz band-limit, see Tone.response
    # the "high-end" sounds: close-mic warmth, no mud, clear presence, open air on top
    "studio":    (2.5, -2.5, 2.5, 3.0),
    "broadcast": (4.0, -3.5, 3.5, 1.5),
}

# One click "Studio sound": a whole broadcast-style vocal chain
STUDIO = {"tone": "studio", "clean_on": True, "strength": 0.9, "low_cut": True, "bass": 0.0, "clarity": 0.0,
          "air": 0.0, "compressor": 0.4, "deess": 0.45, "warmth": 0.35, "gate": 0.6, "auto_level": True}


def _biquad_mag(kind, f0, gain_db, q, freqs):
    """|H(f)| of an RBJ cookbook filter, evaluated directly (no filtering needed)."""
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * math.pi * f0 / SR
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2 * q)
    if kind == "peak":
        b = [1 + alpha * A, -2 * cw, 1 - alpha * A]
        a = [1 + alpha / A, -2 * cw, 1 - alpha / A]
    elif kind == "lowshelf":
        sa = 2 * math.sqrt(A) * alpha
        b = [A * ((A + 1) - (A - 1) * cw + sa), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - sa)]
        a = [(A + 1) + (A - 1) * cw + sa, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - sa]
    elif kind == "highshelf":
        sa = 2 * math.sqrt(A) * alpha
        b = [A * ((A + 1) + (A - 1) * cw + sa), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - sa)]
        a = [(A + 1) - (A - 1) * cw + sa, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - sa]
    else:
        raise ValueError(kind)
    z = np.exp(-1j * 2 * np.pi * freqs / SR)
    num = b[0] + b[1] * z + b[2] * z * z
    den = a[0] + a[1] * z + a[2] * z * z
    return np.abs(num / den)


class Tone:
    """The voice tone: low-cut + 4 tone bands, as one minimum-phase filter (no extra delay).

    Applied with overlap-save FFT convolution, so it costs the same however many bands are moved.
    """
    TAPS = 1024
    NFFT = 2048

    def __init__(self):
        self.hist = np.zeros(self.NFFT, np.float32)
        self.cur = None                 # the filter that's set (None in it = flat: leave the sound alone)
        self.used = None                # the one the last block went through
        self.set()

    @staticmethod
    def response(freqs, low_cut=80.0, bass=0.0, mud=0.0, clarity=0.0, air=0.0, phone=False):
        f = np.maximum(freqs, 1.0)
        mag = np.ones_like(f)
        if low_cut > 0:                                   # 2nd-order Butterworth high-pass shape
            mag *= 1.0 / np.sqrt(1.0 + (low_cut / f) ** 4)
        if abs(bass) > 0.01:
            mag *= _biquad_mag("lowshelf", 120.0, bass, 0.7, freqs)
        if abs(mud) > 0.01:
            mag *= _biquad_mag("peak", 300.0, mud, 1.0, freqs)
        if abs(clarity) > 0.01:
            mag *= _biquad_mag("peak", 3500.0, clarity, 0.9, freqs)
        if abs(air) > 0.01:
            mag *= _biquad_mag("highshelf", 10000.0, air, 0.7, freqs)
        if phone:
            mag *= 1.0 / np.sqrt(1.0 + (300.0 / f) ** 8) / np.sqrt(1.0 + (f / 3400.0) ** 8)
        return mag

    def set(self, low_cut=80.0, bass=0.0, mud=0.0, clarity=0.0, air=0.0, phone=False):
        n = 8192
        freqs = np.fft.rfftfreq(n, 1.0 / SR)
        mag = self.response(freqs, low_cut, bass, mud, clarity, air, phone)
        flat = low_cut <= 0 and not phone and max(abs(bass), abs(mud), abs(clarity), abs(air)) < 0.01
        # minimum phase through the real cepstrum
        logm = np.log(np.maximum(mag, 1e-6))
        cep = np.fft.irfft(logm, n)
        fold = np.zeros(n)
        fold[0] = cep[0]
        fold[1:n // 2] = 2 * cep[1:n // 2]
        fold[n // 2] = cep[n // 2]
        h = np.fft.irfft(np.exp(np.fft.rfft(fold)), n)[: self.TAPS]
        fade = np.ones(self.TAPS)
        tail = self.TAPS // 4
        fade[-tail:] = 0.5 * (1 + np.cos(np.linspace(0, np.pi, tail)))
        h = (h * fade).astype(np.float32)
        self.cur = (None if flat else np.fft.rfft(h, self.NFFT),)      # one new tuple: the sound thread sees all or nothing

    def _through(self, f, x, spec):
        if f[0] is None:
            return x
        return np.fft.irfft(spec * f[0], self.NFFT)[-BLOCK:].astype(np.float32)

    def process(self, x):
        x = np.asarray(x, np.float32)
        self.hist = np.concatenate([self.hist[BLOCK:], x])
        cur, used = self.cur, self.used
        self.used = cur
        if cur[0] is None and (used is None or used is cur):
            return x
        spec = np.fft.rfft(self.hist)
        y = self._through(cur, x, spec)
        return y if used is None or used is cur else fade(self._through(used, x, spec), y)


# --------------------------------------------------------------------------- pitch
class Pitch:
    """Voice pitch up/down in semitones, keeping the voice's own character (its formants), so
    "deeper" sounds like a deeper voice and not a slowed-down tape.

    Phase vocoder: 1024-point frames every 256 samples; each frame's harmonics are moved by the ratio
    with their phases kept continuous, and the spectral envelope (the formants) is put back on top.
    Adds 1024 samples (21 ms) of delay only while it's on; 0 = off.
    """
    N = 1024
    HOP = 256

    def __init__(self):
        self.semis = 0.0
        self.win = np.hanning(self.N + 1)[:-1].astype(np.float64)
        self.inbuf = np.zeros(self.N)
        self._fresh()
        self.k = np.arange(self.N // 2 + 1)
        self.expect = 2 * np.pi * self.HOP * self.k / self.N
        # window-sum for 75% overlap of hann*hann
        self.norm = 1.0 / (np.sum(self.win ** 2) / self.HOP)
        self.active = False         # the vocoder is running
        self.warm = 0               # blocks it has run since it was switched on (it starts empty: not heard yet)
        self.ratio = 1.0

    def _fresh(self):
        self.outacc = np.zeros(self.N + self.HOP)
        self.pending = np.zeros(0)
        self.last_phase = np.zeros(self.N // 2 + 1)
        self.sum_phase = np.zeros(self.N // 2 + 1)

    @staticmethod
    def _envelope(mag, lifter=30):
        """Smooth spectral envelope via the cepstrum (keeps the formants, drops the harmonics)."""
        c = np.fft.irfft(np.log(mag + 1e-9))
        c[lifter:-lifter] = 0.0
        return np.exp(np.fft.rfft(c).real)

    def _frame(self, ratio):
        X = np.fft.rfft(self.inbuf * self.win)
        mag, ph = np.abs(X), np.angle(X)
        d = ph - self.last_phase - self.expect
        self.last_phase = ph
        d = d - 2 * np.pi * np.round(d / (2 * np.pi))
        true_bin = self.k + d * self.N / (2 * np.pi * self.HOP)        # each bin's real frequency, in bins
        env = self._envelope(mag)
        flat = mag / env
        # move every bin to ratio * its frequency
        new_mag = np.zeros_like(mag)
        new_freq = np.zeros_like(mag)
        tgt = np.round(self.k * ratio).astype(int)
        ok = (tgt >= 0) & (tgt < len(mag))
        np.add.at(new_mag, tgt[ok], flat[ok])
        new_freq[tgt[ok]] = true_bin[ok] * ratio
        new_mag *= env                                                  # put the formants back where they were
        self.sum_phase += 2 * np.pi * self.HOP * new_freq / self.N
        Y = new_mag * np.exp(1j * self.sum_phase)
        return np.fft.irfft(Y, self.N) * self.win * self.norm

    def process(self, x):
        x = np.asarray(x, np.float32)
        semis = self.semis
        on = abs(semis) >= 0.05
        if not on and not self.active:
            # keep the input history warm so switching on is smooth
            self.inbuf = np.concatenate([self.inbuf, x.astype(np.float64)])[-self.N:]
            return x
        if on:
            self.ratio = 2.0 ** (semis / 12.0)
            if not self.active:
                self._fresh()
                self.active, self.warm = True, 0
        wet = self._shift(x, self.ratio)
        if not on:                                # switched off: fade back to the plain voice
            self.active = False
            return fade(wet, x) if self.warm >= 4 else x
        self.warm = min(self.warm + 1, 6)
        if self.warm < 5:                         # its first 43 ms are still filling up
            return x
        return fade(x, wet) if self.warm == 5 else wet

    def _shift(self, x, ratio):
        out = []
        data = np.concatenate([self.pending, x.astype(np.float64)])
        while len(data) >= self.HOP:
            hop, data = data[: self.HOP], data[self.HOP:]
            self.inbuf = np.concatenate([self.inbuf[self.HOP:], hop])
            self.outacc[: self.N] += self._frame(ratio)
            out.append(self.outacc[: self.HOP].copy())
            self.outacc = np.concatenate([self.outacc[self.HOP:], np.zeros(self.HOP)])
        self.pending = data
        y = np.concatenate(out) if out else np.zeros(0)
        if len(y) < len(x):                       # (only on the very first block)
            y = np.concatenate([np.zeros(len(x) - len(y)), y])
        return y[: len(x)].astype(np.float32)


# --------------------------------------------------------------------------- mic quality: gate, compressor, de-esser
class Gate:
    """Closes the mic between words (for whatever the cleaner leaves, or when the cleaner is off).
    Works relative to how loud YOU talk (like the compressor), so it behaves the same on any mic and after any boost:
    amount 0..1 -> opens 40 .. 10 dB below your talking level. Stays open 250 ms after the last sound (so word
    endings aren't cut; easing down, so the room fades out with the word), then fades (80 ms - never a hard on/off click) down to a -30 dB floor - or, with "silence"
    on, all the way to nothing.

    Smart gate (21 Dec): it LOOKS AHEAD one block (10.7 ms). Your voice comes out one block late, so the gate already
    knows a word is coming and is fully open when it starts - soft starts ("hello", "first", "so") used to lose their
    first 10-20 ms while the gate made sure it wasn't a blip. Blips are still told apart from words: it listens in
    2.7 ms slices and needs 8 ms of sound above the line (or one clearly loud slice) to open. The delay is the same
    whether the gate is on or off, so changing the setting never makes the voice jump."""

    SUB = 128                                     # 2.7 ms listening slices
    HOLD = int(0.25 * SR / BLOCK)                 # stays open this long after the last sound
    NEED = 3                                      # slices in a row above the line = a word (8 ms)

    def __init__(self):
        self.g = 1.0
        self.hold = 0
        self.run = 0                              # slices in a row above the line (carried across blocks)
        self.above = 0                            # whole blocks in a row above the line
        self.left = self.was = -90.0              # (for the soft start of a word)
        self.prev = np.zeros(BLOCK, np.float32)   # the block that goes out now (the look-ahead's delay)

    def starting(self, blk, thr, talk, coming):
        """30 Dec ("the first letter gets killed"): the soft start of a word is below the line, so it was thrown away. The
        cleaner hands the voice over 32 ms late, which means the mic already hears what comes NEXT - for free. A word =
        something soft is coming out of the cleaner AND the mic is already above the line. Keys and clicks fail the
        first test (the cleaner took them out), voices far away the second (they never get above the line)."""
        if self.hold == 0 and self.g < 0.5:
            self.left = max(blk, self.left - 0.05) if blk < thr else self.left     # what the cleaner leaves in the pauses
        if coming is None or coming < thr:
            self.was = blk
            return False
        rising = blk > max(talk - 48.0, min(self.was + 5.0, self.left + 6.0))
        return rising and blk < thr + 8.0

    def process(self, x, amount, talk_db=-30.0, silence=False, coming=None):
        x = np.asarray(x, np.float32)
        out, self.prev = self.prev, x.copy()
        if len(out) != len(x):                    # a different block size (tests): keep the one-block delay
            out = np.concatenate([out, np.zeros(len(x), np.float32)])[:len(x)] if len(out) < len(x) else out[-len(x):]
        if amount <= 0.001:
            self.g, self.run, self.hold, self.above = 1.0, 0, 0, 0
            return out
        thr = max(float(talk_db) - 40.0 + 30.0 * float(amount), -75.0)
        # the old rules on the whole 10.7 ms block still count (so it never opens LATER than before): two blocks
        # above the line open it, and once open it stays open while the block is above the line
        blk = db(float(np.sqrt(np.mean(x * x))))
        self.above = self.above + 1 if blk > thr else 0
        word = blk > thr + 8.0 or self.above >= 2 or (self.above > 0 and (self.g > 0.5 or self.hold > 0))
        for i in range(0, len(x), self.SUB):
            seg = x[i:i + self.SUB]
            lvl = db(float(np.sqrt(np.mean(seg * seg)))) if len(seg) else -120.0
            self.run = self.run + 1 if lvl > thr + 4.0 else 0      # short slices swing more: ask a bit more of them
            # a word opens it; a single short blip of left-over noise just above the line doesn't
            if lvl > thr + 12.0 or self.run >= self.NEED:
                word = True
        if word:
            target, self.hold = 1.0, self.HOLD
        elif self.starting(blk, thr, float(talk_db), coming):
            target, self.hold = 1.0, self.HOLD
        elif self.hold > 0:                       # the tail of a word: ease down (12 dB over it), the room fades with it
            target = undb(-0.5 * (self.HOLD - self.hold))
            self.hold -= 1
        else:
            target = 0.0 if silence else undb(-30.0)
        # opening: the ramp runs over the block BEFORE the word (it's still quiet there), so the word starts fully open
        step = 1.0 if target > self.g else (1 - math.exp(-(BLOCK / SR) / 0.08))     # 80 ms close
        new = self.g + (target - self.g) * step
        if target == 0.0 and new < 1e-4:          # -80 dB: the rest of the fade is inaudible - now it's truly 0
            new = 0.0
        y = out * np.linspace(self.g, new, len(out), dtype=np.float32)
        self.g = new
        return y


class Compressor:
    """Evens out the voice inside each sentence (the 'radio' density). Works relative to how loud you
    normally talk, so it behaves the same on a quiet or a loud mic.
    amount 0..1 -> threshold 1 dB above .. 12 dB below your usual level, ratio 1.6:1..5:1, fast attack, 120 ms release,
    plus make-up gain so it doesn't just get quieter."""

    def __init__(self):
        self.env = -90.0
        self.usual = Usual()      # your usual talking level here
        self.gr = 0.0
        self.applied = 1.0

    @property
    def ref(self):
        return self.usual.db

    def process(self, x, amount, tail=False, you=True, guess=None):
        """tail: the word is over and the gate is about to close. Letting go now would lift what's left of the room by up
        to 7 dB - a puff of air around every word (30 Dec). So in a tail the gain never rises.
        you: is this you talking? Only that counts for your usual level - the gaps between words made it far too low, and
        normal talking was squeezed by 10 dB instead of 3 (30 Dec)."""
        lvl = db(float(np.sqrt(np.mean(x * x))))
        if lvl > -60 and you:
            self.usual.feed(lvl, guess)
        if amount <= 0.001:
            if self.applied != 1.0:
                y = x * np.linspace(self.applied, 1.0, len(x), dtype=np.float32)
                self.applied = 1.0
                return y
            self.gr = 0.0
            return x
        thr = self.ref + 1.0 - 13.0 * amount
        ratio = 1.6 + 3.4 * amount
        k = 1.0 if lvl > self.env else (1 - math.exp(-(BLOCK / SR) / 0.12))
        self.env += (lvl - self.env) * k
        over = max(0.0, self.env - thr)
        gr = over - over / ratio                                   # dB of reduction
        makeup = (self.ref - thr) * (1 - 1 / ratio) * 0.6          # give back most of it at your usual level
        g = undb(makeup - gr)
        if tail:
            g = min(g, self.applied)
        y = x * np.linspace(self.applied, g, len(x), dtype=np.float32)
        self.applied = g
        self.gr = gr
        return y


def minimum_phase(mag_fn, taps, n=8192):
    """A minimum-phase FIR with the magnitude mag_fn(freqs) - no added delay (real cepstrum method)."""
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    logm = np.log(np.maximum(mag_fn(freqs), 1e-6))
    cep = np.fft.irfft(logm, n)
    fold = np.zeros(n)
    fold[0] = cep[0]
    fold[1:n // 2] = 2 * cep[1:n // 2]
    fold[n // 2] = cep[n // 2]
    h = np.fft.irfft(np.exp(np.fft.rfft(fold)), n)[:taps]
    tail = taps // 4
    h[-tail:] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, tail)))
    return h.astype(np.float32)


class DeEsser:
    """Tames sharp 's' / 'sh' sounds: when the 5 kHz+ band jumps out of the voice, only that band is turned down.
    amount 0..1 = how hard. The bands are split phase-true (adds 2.6 ms), so nothing else changes."""
    NFFT = 1024
    TAPS = 255
    D = (TAPS - 1) // 2          # delay of the linear-phase split

    def __init__(self):
        self.hist = np.zeros(self.NFFT, np.float32)
        hp = lambda f: 1.0 / np.sqrt(1.0 + (5000.0 / np.maximum(f, 1.0)) ** 8)       # smooth 5 kHz split
        n = 4096
        h = np.fft.irfft(hp(np.fft.rfftfreq(n, 1.0 / SR)), n)
        h = np.roll(h, self.D)[: self.TAPS] * np.hanning(self.TAPS)                 # linear phase, delay D
        self.H = np.fft.rfft(h.astype(np.float32), self.NFFT)
        self.detect = hp(np.fft.rfftfreq(self.NFFT, 1.0 / SR)) ** 2
        self.win = np.hanning(self.NFFT).astype(np.float32)
        self.g = 1.0
        self.reduction = 0.0
        self.on = None

    def process(self, x, amount):
        self.hist = np.concatenate([self.hist[BLOCK:], x])
        on, was = amount > 0.001, self.on
        self.on = on
        if not on:
            y = fade(self._tame(x, 0.0), x) if was else x      # switched off: its 2.6 ms delay goes away without a click
            self.g, self.reduction = 1.0, 0.0
            return y
        y = self._tame(x, amount)
        return fade(x, y) if was is False else y

    def _tame(self, x, amount):
        delayed = self.hist[-BLOCK - self.D:-self.D]
        p = np.abs(np.fft.rfft(self.hist * self.win)) ** 2
        share = float(np.sum(p * self.detect) / (np.sum(p) + 1e-12))       # how much of the sound is 'sss'
        lvl = db(float(np.sqrt(np.mean(x * x))))
        limit = 0.55 - 0.3 * amount                                          # harder setting = reacts sooner
        want = 1.0
        if share > limit and lvl > -50:
            want = max(undb(-12.0 * amount), limit / share)
        new = want if want < self.g else self.g + (want - self.g) * 0.3     # down at once, back up gently
        self.reduction = -db(new)
        if new > 0.999 and self.g > 0.999:
            self.g = 1.0
            return delayed.copy()
        high = np.fft.irfft(np.fft.rfft(self.hist) * self.H, self.NFFT)[-BLOCK:].astype(np.float32)
        gains = np.linspace(self.g, new, len(x), dtype=np.float32)
        self.g = new
        return delayed - high * (1.0 - gains)


class Warmth:
    """Tape-style saturation: rounds off the peaks and adds the soft harmonics that make a voice sound rich.
    Works at your usual talking level (so a quiet mic gets the same colour), then puts the level back."""

    def __init__(self):
        self.usual = Usual()
        self.amount = None

    @property
    def ref(self):
        return self.usual.db

    def process(self, x, amount, you=True, guess=None):
        lvl = db(float(np.sqrt(np.mean(x * x))))
        if lvl > -60 and you:
            self.usual.feed(lvl, guess)
        was, self.amount = self.amount, amount
        y = self._colour(x, amount)
        return y if was is None or was == amount else fade(self._colour(x, was), y)

    def _colour(self, x, amount):
        if amount <= 0.001:
            return x
        drive = 1.0 + 5.0 * amount
        k = undb(-14.0 - self.ref)                       # bring your usual level to about -14 dB for the colour
        z = x * k
        sat = np.tanh(drive * z) / drive
        y = z + (sat - z) * min(1.0, 0.35 + 0.65 * amount)
        return (y / k).astype(np.float32)


# --------------------------------------------------------------------------- auto-level + limiter
class Ride:
    """A hand on the fader (30 Dec, a user's idea: quiet talking comes up, loud talking stays under a limit, and normal talking
    moves freely). Works on how far you are from your usual loudness, so it is the same on every mic."""
    FREE_DOWN, FREE_UP = 3.0, 2.0     # dB around your usual loudness that nobody touches
    KEEP = 0.35                       # how much of the distance beyond that is left
    MOST_UP, MOST = 9.0, 4.5          # never lifted by more than this; never this much louder than usual

    def __init__(self):
        self.usual = None             # your usual loudness (None = not heard yet)
        self.mean = Usual(6.0)
        self.now = 0.0                # how loud you are right now
        self.age = 0.0                # seconds since this phrase began
        self.rest = 1.0               # seconds since the last voice
        self.db, self.applied = 0.0, 1.0

    def shape(self, d):
        """d: dB louder (+) or quieter (-) than usual -> the gain for it."""
        if d < -self.FREE_DOWN:
            return min((-self.FREE_DOWN - d) * (1.0 - self.KEEP), self.MOST_UP)
        if d > self.FREE_UP:
            return min(self.FREE_UP + (d - self.FREE_UP) * self.KEEP, self.MOST) - d
        return 0.0

    def shift(self, d):
        self.mean.shift(d)
        self.now += d
        if self.usual is not None:
            self.usual += d

    def forget(self):
        self.mean.forget()
        self.usual = None

    def listen(self, r, voice, guess=None):
        """r: this block's level; voice: 2 = you, 1 = you, but softly, 0 = nobody. One block before it is heard."""
        dt = BLOCK / SR
        if not voice:
            self.rest += dt
            return
        if self.usual is None:
            self.usual = r if guess is None else guess
            self.now = r
        if self.rest > 0.25:          # a new phrase: find its level quickly, starting near the last one's
            self.now, self.age = self.usual + (self.now - self.usual) * 0.7, 0.0
        self.rest = 0.0
        self.age += dt
        if voice == 2:                # soft talking is lifted, but doesn't become your usual loudness
            self.usual = self.mean.feed(r, guess)
        # up quickly, down slowly: the end of a word is not quiet talking
        tau = 0.05 if r > self.now else 0.05 if self.age < 0.4 else 0.6
        self.now += (r - self.now) * (1 - math.exp(-dt / tau))
        want = self.shape(self.now - self.usual)
        self.db += max(-90.0 * dt, min(90.0 * dt, want - self.db))

    def process(self, x, on):
        g = undb(self.db) if on else 1.0
        if g == 1.0 and self.applied == 1.0:
            return x
        y = x * np.linspace(self.applied, g, len(x), dtype=np.float32)
        self.applied = g
        return y


class Leveler:
    """Keeps the voice at an even loudness. Only learns while you talk, so it never pumps the room up
    in the pauses. Then a limiter so nothing ever clips."""

    def __init__(self):
        self.gain_db = 0.0        # auto-level gain
        self.usual = Usual(4.0)   # how loud the voice comes in (before this gain)
        self.applied = 1.0        # linear gain used at the end of the last block
        self.lim = 1.0

    # 20 Dec (his recording: "not stable enough"): at -18 dBFS his voice's peaks kept hitting the ceiling (8 % of the
    # time, crest factor 8.5 dB instead of 12-18) - the limiter clamping and letting go made it grainy and unsteady,
    # and Discord's / a recorder's encoding then clipped it. -21 dBFS and a -2 dBFS ceiling leave the voice room.
    TARGET_DB = -21.0
    CEILING_DB = -2.0

    @property
    def env_db(self):
        return self.usual.db

    def process(self, x, auto, target_db=None, trim_db=0.0, voice=False, guess=None):
        target_db = self.TARGET_DB if target_db is None else target_db
        x = np.asarray(x, np.float32)
        dt = BLOCK / SR
        if auto:
            rms = db(np.sqrt(np.mean(x * x)) + 1e-12)
            if voice and rms > -55:
                new = self.usual.heard < 4.0
                self.usual.feed(rms, guess)
                want = min(max(target_db - self.env_db, -12.0), 20.0)
                step = ((25.0 if new else 6.0) if want > self.gain_db else 24.0) * dt   # rise slowly, fall quickly
                self.gain_db += max(-step, min(step, want - self.gain_db))
        else:
            self.gain_db *= 0.8
        g = undb(self.gain_db + trim_db)
        y = x * np.linspace(self.applied, g, len(x), dtype=np.float32)
        self.applied = g
        # limiter: -2 dBFS ceiling (room for Discord's and recorders' encoding), instant down, 200 ms back up
        ceiling = undb(self.CEILING_DB)
        peak = float(np.max(np.abs(y))) if len(y) else 0.0
        need = min(1.0, ceiling / peak) if peak > 0 else 1.0
        new = min(need, self.lim + (1.0 - self.lim) * (1 - math.exp(-dt / 0.2)))
        y = y * np.linspace(min(self.lim, new), new, len(y), dtype=np.float32)
        self.lim = new
        return np.clip(y, -0.999, 0.999)


# --------------------------------------------------------------------------- the whole chain
DEFAULTS = {
    "input_gain": 0.0,        # dB, -12..+24
    "clean_on": True,
    "strength": 0.9,          # 0..1
    "tone": "natural",
    "low_cut": True,
    "bass": 0.0, "clarity": 0.0, "air": 0.0,   # the user's own nudges on top of the tone preset
    "gate": 0.6,              # 0..1  close the mic between words (silences what the cleaner leaves in the pauses)
    "silence": True,          # gate closes all the way: true digital silence between words (not just -30 dB quieter)
    "compressor": 0.25,       # 0..1  even out the voice inside sentences
    "deess": 0.3,             # 0..1  tame sharp 's' sounds
    "warmth": 0.0,            # 0..1  tape-style saturation (richness)
    "pitch": 0.0,             # semitones -12..+12
    "auto_level": True,
    "output_gain": 0.0,       # dB, -12..+12
    "wide": False,            # left and right, see wide.py
    "wide_width": 1.0,        # 0..1.3
    "wide_place": 0.0,        # -1 left .. +1 right
    "wide_move": "off",       # off / slow / fast: around the listener
    "mute": False,
    "monitor": False,
    "monitor_volume": 0.8,
}


class Chain:
    def __init__(self, model_path=None):
        self.cleaner = Cleaner(model_path) if model_path and os.path.exists(model_path) else None
        self.tone = Tone()
        self.pitch = Pitch()
        self.gate = Gate()
        self.closed_blocks = 0          # how long the gate has been fully shut (for true silence at the output)
        self.comp = Compressor()
        self.deess = DeEsser()
        self.warm = Warmth()
        self.ride = Ride()
        self.level = Leveler()
        self.s = dict(DEFAULTS)
        self.mute_g = 1.0
        self.pre_db = 0.0           # automatic boost in front of the cleaner (quiet mics)
        self.pre_applied = 1.0
        self.fell, self.again = 0.0, 0      # a big first guess of the boost that turned out wrong (see _process)
        self.in_g = None            # the Mic boost at the end of the last block (a change is ramped)
        self.before = np.zeros(self.RUMBLE, np.float32)
        self.clean_mix = None       # is the cleaned voice what's heard? (None = nothing played yet)
        self.clean_warm = 0         # blocks the cleaner has run in the background after being switched on
        self.lifted = False         # does the voice after the cleaner still carry the automatic boost?
        self.loud = TalkLevel(-50.0)    # how loud YOUR talking comes in - starts low (full boost)
        self.talk = TalkLevel(-60.0)    # how loud your talking is after the cleaner - for the gate and auto-level
        self.room_db, self.room_pw = None, 0.0      # how loud the room is in the mic itself (None = not heard yet)
        self.strong = 0.0           # how strong the cleaner has to be in this room
        self.noise_db = -70.0       # running estimate of the room noise, for the voice light
        self.stats = {"in_peak": -90.0, "in_rms": -90.0, "out_peak": -90.0, "out_rms": -90.0,
                      "removed": 0.0, "voice": False, "clips": 0, "gain": 0.0,
                      "gate_open": True, "comp_db": 0.0, "deess_db": 0.0}
        self._tone_key = None
        self.apply()

    @property
    def loud_db(self):
        return self.loud.db

    @loud_db.setter
    def loud_db(self, v):
        self.loud.set(v)

    @property
    def talk_db(self):
        return self.talk.db

    @talk_db.setter
    def talk_db(self, v):
        self.talk.set(v)

    def apply(self, **changes):
        if "input_gain" in changes:                                  # Mic boost moved: the learned levels move with it
            try:
                d = float(changes["input_gain"]) - float(self.s["input_gain"])
                self.loud.shift(d)
                self._shift(d)
            except (TypeError, ValueError):
                pass
        self.s.update({k: v for k, v in changes.items() if k in DEFAULTS})
        preset = TONES.get(self.s["tone"], TONES["natural"])
        key = (self.s["low_cut"], self.s["tone"], self.s["bass"], self.s["clarity"], self.s["air"])
        if key != self._tone_key:
            self.tone.set(low_cut=80.0 if self.s["low_cut"] else 0.0,
                          bass=preset[0] + float(self.s["bass"]), mud=preset[1],
                          clarity=preset[2] + float(self.s["clarity"]), air=preset[3] + float(self.s["air"]),
                          phone=self.s["tone"] == "phone")
            self._tone_key = key
        self.pitch.semis = float(self.s["pitch"])

    def _shift(self, d):
        """The gain in front of the voice changed by d dB: everything learned about how loud you are moves along."""
        self.talk.shift(d)
        self.noise_db += d
        self.ride.shift(d)
        self.comp.env += d
        for u in (self.comp.usual, self.warm.usual, self.level.usual):
            u.shift(d)

    def _forget(self):
        """What was learned while the boost was far too high isn't you: start again from the next word."""
        self.talk.set(-60.0)
        self.talk.known = 0.0
        self.ride.forget()
        for u in (self.comp.usual, self.warm.usual, self.level.usual):
            u.forget()

    SOFT = 16.0
    RUMBLE = 240                    # 5 ms: a moving average this long holds what's below about 90 Hz

    def near(self, r, you):
        """2 = you, 1 = you, but softly, 0 = nobody (or a TV: much quieter than you ever talk)."""
        u = self.ride.usual
        return 2 if you else 1 if self.stats["voice"] and u is not None and r > u - self.SOFT else 0

    def process(self, x):
        try:
            return self._process(x)
        except FloatingPointError:
            pass
        return np.zeros(len(x), np.float32)

    def new_mic(self):
        """A different mic: forget how loud the last one was (the learned levels drift only ~6 dB a minute on
        purpose, so a quieter new mic would be gated out for minutes)."""
        self.loud, self.talk, self.pre_db, self.pre_applied = TalkLevel(-50.0), TalkLevel(-60.0), 0.0, 1.0
        self.noise_db, self.room_db, self.strong = -70.0, None, 0.0
        self.ride, self.level = Ride(), Leveler()

    def _rebuild(self):
        """Fresh filters / meters after something went wrong - the learned levels and the settings stay."""
        keep = (self.s, self.loud, self.talk)
        cl = self.cleaner
        self.__init__(None)
        self.cleaner = cl
        if cl is not None:
            try:
                cl.reset()
            except Exception:
                pass
        self.s = keep[0]
        self._tone_key = None
        self.apply()
        if all(math.isfinite(lv.db) and math.isfinite(lv.top) for lv in keep[1:]):
            self.loud, self.talk = keep[1], keep[2]

    def _process(self, x):
        s = self.s
        x = np.asarray(x, np.float32)
        # 22 Dec stability check: a driver handing over NaN / inf (it happens with some USB mics on unplug) used to
        # poison every filter for good - silence or noise until the app was restarted. Bad samples become silence.
        if not np.all(np.isfinite(x)):
            x = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)
        st = self.stats
        # counted BEFORE Mic boost: sound that arrives cut off at full scale is broken in the mic itself, whatever the
        # boost is (with the boost below 0 the warning never came)
        st["clips"] += int(np.sum(np.abs(x) >= 0.999))
        g = undb(float(s["input_gain"]))
        x = np.clip(x, -4.0, 4.0) * np.linspace(g if self.in_g is None else self.in_g, g, len(x), dtype=np.float32)
        self.in_g = g
        ap = float(np.max(np.abs(x)))
        ar = float(np.sqrt(np.mean(x * x)))
        st["in_peak"], st["in_rms"] = db(ap), db(ar)
        want_clean = bool(s["clean_on"]) and self.cleaner is not None
        coming = None
        if self.clean_mix is None:
            self.clean_mix = want_clean
        if want_clean and not self.clean_mix and self.clean_warm == 0:      # switched on: start it fresh
            self.cleaner.reset()
        if want_clean or self.clean_mix:
            # The cleaner hears very quiet voices (below about -45 dB) as noise and mutes them, so quiet mics get
            # lifted first: track how loud the talking is and boost it to about -20 dB at its loudest (up to +30 dB, gently).
            r_in = db(ar)
            # In silence it falls only ~6 dB a minute: it must not creep up on the room / a far-away voice / your
            # headphones leaking into the mic and boost THAT to talking level.
            if r_in > -95:
                # what isn't a voice (keys, a bump on the desk) never counts as how loud you talk: typing switched the boost
                # off, and a quiet mic was then not heard at all (30 Dec)
                self.loud.feed(r_in if st["voice"] else min(r_in, self.loud.db), st["voice"])
            # the room: the quietest the mic gets, creeping up 0.5 dB a second. In a loud room (an AC, a fan) the bit of
            # untouched sound a lighter cleaner leaves in is heard as air around every word - then it cleans harder by itself.
            if r_in > -95:
                self.room_pw = ar * ar if self.room_db is None else self.room_pw + (ar * ar - self.room_pw) * 0.08    # ~0.13 s: rumble wobbles
                r_room = 0.5 * db(self.room_pw)                                     # (power, not amplitude)
                self.room_db = r_room if self.room_db is None else min(r_room, self.room_db + 0.5 * BLOCK / SR)
                need = (67.0 - (self.loud_db - self.room_db)) / 48.0
                self.strong += max(-0.002, min(0.01, min(max(need, 0.0), 1.0) - self.strong))
            strength = float(s["strength"])
            if strength >= 0.5:
                strength = max(strength, self.strong)
            want = min(max(-30.0 - self.loud.steady(), 0.0), 30.0)   # loudest talking to ~-30 dB: enough for the cleaner,
                                                                 # without lifting the room more than needed
            if ap > 0:
                want = max(0.0, min(want, db(0.5) - db(ap)))     # never push peaks past -6 dB, never turn down
            # down gently for a bump on the desk - but at once while it doesn't know you yet: the first words after a start
            # were 20 dB too loud, and that was then taken for how loud you are (30 Dec)
            sure = self.loud.known >= TalkLevel.SURE
            step = ((4.0 if sure else 12.0) if want > self.pre_db else 30.0 if sure else 400.0) * BLOCK / SR
            step = max(-step, min(step, want - self.pre_db))
            if want_clean and not self.clean_mix:                    # just switched on, nobody hears it yet: straight there
                step = want - self.pre_db
            self.pre_db += step
            self.fell = self.fell + step if step < -0.5 and not sure else 0.0
            if self.fell < -5.0:
                self.again = 4                                   # it comes out of the cleaner 32 ms from now
            elif self.again:
                self.again -= 1
                if not self.again:
                    self._forget()
            g = undb(self.pre_db)
            xin = x * np.linspace(self.pre_applied, g, len(x), dtype=np.float32)
            self.pre_applied = g
            y = self.cleaner.process(xin, strength)
            if want_clean and self.clean_mix and self.room_db is not None and r_in > self.room_db + 7.0:   # more than the room
                # (without the deep rumble of the room, which swings by itself: it opened the gate in the pauses now and then)
                flat = np.concatenate([self.before, x])
                run = np.cumsum(flat, dtype=np.float64)
                top = x - ((run[self.RUMBLE:] - run[:-self.RUMBLE]) / self.RUMBLE).astype(np.float32)
                coming = min(r_in, db(float(np.sqrt(np.mean(top * top)))) + 3.0) + (self.pre_db if s["auto_level"] else 0.0)
                # = what the gate will hear 32 ms from now
            self.before = x[-self.RUMBLE:].copy()
            yr = float(np.sqrt(np.mean(y * y)))
            st["removed"] = 0.9 * st["removed"] + 0.1 * max(0.0, db(ar) + self.pre_db - db(yr))
            lifted = bool(s["auto_level"])
            if not lifted:
                y = y / g                 # without auto-level, give back the boost so Volume means what it says
            if not want_clean:            # switched off: over to the plain voice without a click
                y = fade(y, x)
                self.clean_mix, self.clean_warm, lifted = False, 0, False
            elif not self.clean_mix:      # switched on: it needs a moment to get to know the room - then over to it
                self.clean_warm += 1
                if self.clean_warm <= 12:
                    y, lifted = x, False
                else:
                    y = fade(x, y)
                    self.clean_mix, self.clean_warm = True, 0
        else:
            y, lifted, self.clean_warm = x, False, 0
            st["removed"] *= 0.9
        if lifted != self.lifted:         # the automatic boost came or went: the learned levels move along
            d = self.pre_db if lifted else -self.pre_db
            self._shift(d)
            self.lifted = lifted
        r = db(float(np.sqrt(np.mean(y * y))))
        # voice light: clearly above the quietest level seen lately
        self.noise_db = min(r, self.noise_db + 0.02) if r > -90 else self.noise_db
        st["voice"] = r > max(self.noise_db + 9.0, -60.0)
        # "you're talking" for auto-level: a voice within 15 dB of how loud you usually talk. Quieter voices
        # (TV, someone in the next room, sound leaking from headphones) are left as quiet as they are.
        if st["voice"]:
            self.talk.feed(r)
        you_now = st["voice"] and r > self.talk_db - 15.0
        you, self._you_prev = getattr(self, "_you_prev", False), you_now   # lines up with the gate's one-block delay
        # the first words: how loud you usually are is about 8 dB below your loudest so far (measured on real talking)
        guess = self.talk_db - 8.0
        self.ride.listen(r, self.near(r, you_now), guess)
        y = self.gate.process(y, float(s["gate"]), self.talk_db, bool(s.get("silence")), coming)
        st["gate_open"] = self.gate.g > 0.5
        y = self.tone.process(y)
        y = self.deess.process(y, float(s["deess"]))
        st["deess_db"] = self.deess.reduction
        y = self.ride.process(y, bool(s["auto_level"]))
        y = self.comp.process(y, float(s["compressor"]), float(s["gate"]) > 0.001 and self.gate.hold < Gate.HOLD - 2, you, guess)
        st["comp_db"] = self.comp.gr
        y = self.warm.process(y, float(s["warmth"]), you, guess - 3.0)
        y = self.pitch.process(y)
        y = self.level.process(y, s["auto_level"], trim_db=float(s["output_gain"]), voice=you, guess=guess - 4.0)
        st["gain"] = self.level.gain_db
        # "silence": once the gate has been fully shut for 0.3 s (longer than any later stage's delay or ringing),
        # exactly nothing goes out - not even a filter's faint tail
        quiet = bool(s.get("silence")) and float(s["gate"]) > 0.001 and self.gate.g == 0.0
        self.closed_blocks = self.closed_blocks + 1 if quiet else 0
        if self.closed_blocks * BLOCK / SR > 0.3:
            y = np.zeros_like(y)
        target = 0.0 if s["mute"] else 1.0
        y = y * np.linspace(self.mute_g, target, len(y), dtype=np.float32)
        self.mute_g = target
        if not np.all(np.isfinite(y)):            # never send garbage out; start the filters over
            self._rebuild()
            y = np.zeros(len(x), np.float32)
        st["out_peak"] = db(float(np.max(np.abs(y))))
        st["out_rms"] = db(float(np.sqrt(np.mean(y * y))))
        return y.astype(np.float32)
