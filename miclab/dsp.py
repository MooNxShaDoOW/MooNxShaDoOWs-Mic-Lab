"""MooNxShaDoOW's Mic Lab - the sound chain.

Everything runs on 512-sample blocks at 48 kHz (10.7 ms), in this order:

  mic -> input gain -> voice cleaner (DeepFilterNet3) -> gate -> tone (EQ + low-cut) -> de-esser
      -> compressor -> warmth -> pitch -> auto-level -> limiter -> mute -> out (virtual mic + monitor)

Only numpy and onnxruntime - no GPU, no PyTorch.
"""
import math
import os

import numpy as np

SR = 48000
BLOCK = 512


def db(x):
    return 20.0 * math.log10(max(float(x), 1e-9))


def undb(d):
    return 10.0 ** (d / 20.0)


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
        self.H = None
        self.flat = True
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
        self.flat = low_cut <= 0 and not phone and max(abs(bass), abs(mud), abs(clarity), abs(air)) < 0.01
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
        self.H = np.fft.rfft(h, self.NFFT)

    def process(self, x):
        self.hist = np.concatenate([self.hist[BLOCK:], np.asarray(x, np.float32)])
        if self.flat:
            return np.asarray(x, np.float32)
        y = np.fft.irfft(np.fft.rfft(self.hist) * self.H, self.NFFT)
        return y[-BLOCK:].astype(np.float32)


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
        self.outacc = np.zeros(self.N + self.HOP)
        self.pending = np.zeros(0)
        self.last_phase = np.zeros(self.N // 2 + 1)
        self.sum_phase = np.zeros(self.N // 2 + 1)
        self.k = np.arange(self.N // 2 + 1)
        self.expect = 2 * np.pi * self.HOP * self.k / self.N
        # window-sum for 75% overlap of hann*hann
        self.norm = 1.0 / (np.sum(self.win ** 2) / self.HOP)
        self.was_on = False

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
        on = abs(self.semis) >= 0.05
        if not on:
            if self.was_on:
                self.__init__()
            # keep the input history warm so switching on is smooth
            self.inbuf = np.concatenate([self.inbuf, x.astype(np.float64)])[-self.N:]
            return x
        self.was_on = True
        ratio = 2.0 ** (self.semis / 12.0)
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
    endings aren't cut), then fades (80 ms - never a hard on/off click) down to a -30 dB floor - or, with "silence"
    on, all the way to nothing.

    Smart gate (21 Dec): it LOOKS AHEAD one block (10.7 ms). Your voice comes out one block late, so the gate already
    knows a word is coming and is fully open when it starts - soft starts ("hello", "first", "so") used to lose their
    first 10-20 ms while the gate made sure it wasn't a blip. Blips are still told apart from words: it listens in
    2.7 ms slices and needs 8 ms of sound above the line (or one clearly loud slice) to open. The delay is the same
    whether the gate is on or off, so changing the setting never makes the voice jump."""

    SUB = 128                                     # 2.7 ms listening slices
    NEED = 3                                      # slices in a row above the line = a word (8 ms)

    def __init__(self):
        self.g = 1.0
        self.hold = 0
        self.run = 0                              # slices in a row above the line (carried across blocks)
        self.above = 0                            # whole blocks in a row above the line
        self.prev = np.zeros(BLOCK, np.float32)   # the block that goes out now (the look-ahead's delay)

    def process(self, x, amount, talk_db=-30.0, silence=False):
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
        word = blk > thr + 8.0 or self.above >= 2 or (self.above > 0 and self.g > 0.5)
        for i in range(0, len(x), self.SUB):
            seg = x[i:i + self.SUB]
            lvl = db(float(np.sqrt(np.mean(seg * seg)))) if len(seg) else -120.0
            self.run = self.run + 1 if lvl > thr + 4.0 else 0      # short slices swing more: ask a bit more of them
            # a word opens it; a single short blip of left-over noise just above the line doesn't
            if lvl > thr + 12.0 or self.run >= self.NEED:
                word = True
        if word:
            target, self.hold = 1.0, int(0.25 * SR / BLOCK)
        elif self.hold > 0:
            target = 1.0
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
    amount 0..1 -> threshold 2..14 dB below your usual level, ratio 2:1..5:1, fast attack, 120 ms release,
    plus make-up gain so it doesn't just get quieter."""

    def __init__(self):
        self.env = -90.0
        self.ref = -30.0          # your usual talking level here
        self.gr = 0.0
        self.applied = 1.0

    def process(self, x, amount):
        lvl = db(float(np.sqrt(np.mean(x * x))))
        if lvl > -60:
            self.ref += (lvl - self.ref) * (1 - math.exp(-(BLOCK / SR) / 3.0))
        if amount <= 0.001:
            if self.applied != 1.0:
                y = x * np.linspace(self.applied, 1.0, len(x), dtype=np.float32)
                self.applied = 1.0
                return y
            self.gr = 0.0
            return x
        thr = self.ref - 2.0 - 12.0 * amount
        ratio = 2.0 + 3.0 * amount
        k = 1.0 if lvl > self.env else (1 - math.exp(-(BLOCK / SR) / 0.12))
        self.env += (lvl - self.env) * k
        over = max(0.0, self.env - thr)
        gr = over - over / ratio                                   # dB of reduction
        makeup = (self.ref - thr) * (1 - 1 / ratio) * 0.6          # give back most of it at your usual level
        g = undb(makeup - gr)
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

    def process(self, x, amount):
        self.hist = np.concatenate([self.hist[BLOCK:], x])
        if amount <= 0.001:
            self.g, self.reduction = 1.0, 0.0
            return x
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
        self.ref = -30.0

    def process(self, x, amount):
        lvl = db(float(np.sqrt(np.mean(x * x))))
        if lvl > -60:
            self.ref += (lvl - self.ref) * (1 - math.exp(-(BLOCK / SR) / 3.0))
        if amount <= 0.001:
            return x
        drive = 1.0 + 5.0 * amount
        k = undb(-14.0 - self.ref)                       # bring your usual level to about -14 dB for the colour
        z = x * k
        sat = np.tanh(drive * z) / drive
        y = z + (sat - z) * min(1.0, 0.35 + 0.65 * amount)
        return (y / k).astype(np.float32)


# --------------------------------------------------------------------------- auto-level + limiter
class Leveler:
    """Keeps the voice at an even loudness. Only learns while you talk, so it never pumps the room up
    in the pauses. Then a limiter so nothing ever clips."""

    def __init__(self):
        self.gain_db = 0.0        # auto-level gain
        self.env_db = -30.0       # how loud the voice comes in (before this gain)
        self.applied = 1.0        # linear gain used at the end of the last block
        self.lim = 1.0

    # 20 Dec (his recording: "not stable enough"): at -18 dBFS his voice's peaks kept hitting the ceiling (8 % of the
    # time, crest factor 8.5 dB instead of 12-18) - the limiter clamping and letting go made it grainy and unsteady,
    # and Discord's / a recorder's encoding then clipped it. -21 dBFS and a -2 dBFS ceiling leave the voice room.
    TARGET_DB = -21.0
    CEILING_DB = -2.0

    def process(self, x, auto, target_db=None, trim_db=0.0, voice=False):
        target_db = self.TARGET_DB if target_db is None else target_db
        x = np.asarray(x, np.float32)
        dt = BLOCK / SR
        if auto:
            rms = db(np.sqrt(np.mean(x * x)) + 1e-12)
            if voice and rms > -55:
                self.env_db += (rms - self.env_db) * (1 - math.exp(-dt / 0.35))
                want = min(max(target_db - self.env_db, -12.0), 20.0)
                step = (6.0 if want > self.gain_db else 24.0) * dt   # rise slowly, fall quickly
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
        self.level = Leveler()
        self.s = dict(DEFAULTS)
        self.mute_g = 1.0
        self.pre_db = 0.0           # automatic boost in front of the cleaner (quiet mics)
        self.pre_applied = 1.0
        self.loud_db = -50.0        # how loud YOUR talking comes in - starts low (full boost) and jumps up the moment you talk; (peak of block levels, falls very slowly)
        self.talk_db = -60.0        # how loud your talking is after the cleaner (same idea) - for auto-level
        self.noise_db = -70.0       # running estimate of the room noise, for the voice light
        self.stats = {"in_peak": -90.0, "in_rms": -90.0, "out_peak": -90.0, "out_rms": -90.0,
                      "removed": 0.0, "voice": False, "clips": 0, "gain": 0.0,
                      "gate_open": True, "comp_db": 0.0, "deess_db": 0.0}
        self._tone_key = None
        self.apply()

    def apply(self, **changes):
        if "input_gain" in changes and hasattr(self, "loud_db"):     # Mic boost moved: the learned levels move with it
            try:
                d = float(changes["input_gain"]) - float(self.s["input_gain"])
                self.loud_db += d
                self.talk_db += d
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

    def process(self, x):
        try:
            return self._process(x)
        except FloatingPointError:
            pass
        return np.zeros(len(x), np.float32)

    def new_mic(self):
        """A different mic: forget how loud the last one was (the learned levels drift only ~6 dB a minute on
        purpose, so a quieter new mic would be gated out for minutes)."""
        self.loud_db, self.talk_db, self.pre_db, self.pre_applied = -50.0, -60.0, 0.0, 1.0
        self.noise_db = -70.0
        self.level = Leveler()

    def _rebuild(self):
        """Fresh filters / meters after something went wrong - the learned levels and the settings stay."""
        keep = (self.s, getattr(self, "loud_db", None), getattr(self, "talk_db", None))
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
        if keep[1] is not None and np.isfinite(keep[1]) and np.isfinite(keep[2]):
            self.loud_db, self.talk_db = keep[1], keep[2]

    def _process(self, x):
        s = self.s
        x = np.asarray(x, np.float32)
        # 22 Dec stability check: a driver handing over NaN / inf (it happens with some USB mics on unplug) used to
        # poison every filter for good - silence or noise until the app was restarted. Bad samples become silence.
        if not np.all(np.isfinite(x)):
            x = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)
        x = np.clip(x, -4.0, 4.0) * undb(float(s["input_gain"]))
        st = self.stats
        ap = float(np.max(np.abs(x)))
        ar = float(np.sqrt(np.mean(x * x)))
        st["in_peak"], st["in_rms"] = db(ap), db(ar)
        st["clips"] += int(np.sum(np.abs(x) >= 0.999))
        if s["clean_on"] and self.cleaner is not None:
            # The cleaner hears very quiet voices (below about -45 dB) as noise and mutes them, so quiet mics get
            # lifted first: track how loud the talking is and boost it to about -20 dB at its loudest (up to +30 dB, gently).
            r_in = db(ar)
            # It falls only ~6 dB a minute: while you're quiet it must not creep up on the room / a far-away voice /
            # your headphones leaking into the mic and boost THAT to talking level.
            if r_in > -95:
                self.loud_db = max(r_in, self.loud_db - 0.1 * BLOCK / SR)
            want = min(max(-30.0 - self.loud_db, 0.0), 30.0)   # loudest talking to ~-30 dB: enough for the cleaner,
                                                                 # without lifting the room more than needed
            if ap > 0:
                want = max(0.0, min(want, db(0.5) - db(ap)))     # never push peaks past -6 dB, never turn down
            step = (4.0 if want > self.pre_db else 30.0) * BLOCK / SR
            self.pre_db += max(-step, min(step, want - self.pre_db))
            g = undb(self.pre_db)
            xin = x * np.linspace(self.pre_applied, g, len(x), dtype=np.float32)
            self.pre_applied = g
            y = self.cleaner.process(xin, s["strength"])
            yr = float(np.sqrt(np.mean(y * y)))
            st["removed"] = 0.9 * st["removed"] + 0.1 * max(0.0, db(ar) + self.pre_db - db(yr))
            if not s["auto_level"]:
                y = y / g                 # without auto-level, give back the boost so Volume means what it says
        else:
            y = x
            st["removed"] *= 0.9
        r = db(float(np.sqrt(np.mean(y * y))))
        # voice light: clearly above the quietest level seen lately
        self.noise_db = min(r, self.noise_db + 0.02) if r > -90 else self.noise_db
        st["voice"] = r > max(self.noise_db + 9.0, -60.0)
        # "you're talking" for auto-level: a voice within 15 dB of how loud you usually talk. Quieter voices
        # (TV, someone in the next room, sound leaking from headphones) are left as quiet as they are.
        if st["voice"]:
            self.talk_db = max(r, self.talk_db - 0.1 * BLOCK / SR)
        you_now = st["voice"] and r > self.talk_db - 15.0
        you, self._you_prev = getattr(self, "_you_prev", False), you_now   # lines up with the gate's one-block delay
        y = self.gate.process(y, float(s["gate"]), self.talk_db, bool(s.get("silence")))
        st["gate_open"] = self.gate.g > 0.5
        y = self.tone.process(y)
        y = self.deess.process(y, float(s["deess"]))
        st["deess_db"] = self.deess.reduction
        y = self.comp.process(y, float(s["compressor"]))
        st["comp_db"] = self.comp.gr
        y = self.warm.process(y, float(s["warmth"]))
        y = self.pitch.process(y)
        y = self.level.process(y, s["auto_level"], trim_db=float(s["output_gain"]), voice=you)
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
