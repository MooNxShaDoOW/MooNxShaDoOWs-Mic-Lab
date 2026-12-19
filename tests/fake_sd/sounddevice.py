"""Fake sounddevice for testing the Mic Lab off Windows: a mic that "talks" over fan noise, outputs that record."""
import threading, time, os, numpy as np
CABLE = os.environ.get("FAKE_CABLE", "1") == "1"
_dev = [
  {"name": "Microphone (Realtek)", "hostapi": 0, "max_input_channels": 2, "max_output_channels": 0},
  {"name": "Speakers (Realtek)", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2},
  {"name": "Headphones (HyperX)", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2},
] + ([{"name": "CABLE Input (VB-Audio Virtual Cable)", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2},
      {"name": "CABLE Output (VB-Audio Virtual Cable)", "hostapi": 0, "max_input_channels": 2, "max_output_channels": 0}] if CABLE else []) + [
  {"name": "Microphone (Realtek) MME", "hostapi": 1, "max_input_channels": 2, "max_output_channels": 0},
  {"name": "Microphone (NVIDIA Broadcast)", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0},
  {"name": "Speakers (NVIDIA Broadcast)", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2},
]
DEFAULT_IN = int(os.environ.get("FAKE_DEFAULT_IN", "0"))
RECORD = {}


VOWELS = [(730, 1090, 2440), (270, 2290, 3010), (530, 1840, 2480), (570, 840, 2410), (300, 870, 2240), (660, 1720, 2410)]


def speechlike(secs, seed=1):
    """Synthetic talking: glottal pulses through vowel formants, in syllables with pitch movement and pauses."""
    rng = np.random.default_rng(seed)
    n = int(secs * 48000)
    out = np.zeros(n)
    pos = 0
    while pos < n:
        syl = int(rng.uniform(0.12, 0.28) * 48000)
        if rng.random() < 0.15:                      # a pause between words
            pos += int(rng.uniform(0.15, 0.4) * 48000)
            continue
        f0 = rng.uniform(100, 180) * np.linspace(1.08, 0.92, syl)
        ph = np.cumsum(f0) / 48000.0
        pulses = (np.diff(np.floor(ph), prepend=0) > 0).astype(float)
        spec = np.fft.rfft(pulses, syl)
        f = np.fft.rfftfreq(syl, 1 / 48000)
        F = VOWELS[rng.integers(len(VOWELS))]
        env = sum(1.0 / (1 + ((f - fc) / (60 + fc * 0.06)) ** 2) * g for fc, g in zip(F, (1.0, 0.6, 0.3)))
        env *= 1 / (1 + (f / 4000) ** 2)
        s = np.fft.irfft(spec * env, syl) * np.hanning(syl)
        e = min(n, pos + syl)
        out[pos:e] += s[: e - pos]
        pos += syl + int(rng.uniform(0.01, 0.06) * 48000)
    return out / (np.max(np.abs(out)) + 1e-9)


def voice_and_noise(secs, seed=1):
    """Speech-like talking over fan-like noise."""
    rng = np.random.default_rng(seed + 7)
    v = 0.3 * speechlike(secs, seed)
    noise = np.convolve(rng.standard_normal(len(v)), np.ones(8) / 8, "same") * 0.02
    return (v + noise).astype(np.float32)


def query_hostapis(i=None):
    h = [{"name": "Windows WASAPI", "default_input_device": DEFAULT_IN, "default_output_device": 1},
         {"name": "MME", "default_input_device": 5, "default_output_device": 1}]
    return h if i is None else h[i]
def query_devices(i=None):
    return _dev if i is None else _dev[i]
def _terminate(): pass
def _initialize(): pass
class WasapiSettings:
    def __init__(self, auto_convert=False): self.auto_convert = auto_convert
class _S:
    def __init__(self, device, samplerate, blocksize, channels, dtype, latency, callback, extra_settings=None):
        self.dev, self.bs, self.ch, self.cb = device, blocksize, channels, callback
        self.run = False
    def start(self):
        self.run = True; threading.Thread(target=self._loop, daemon=True).start()
    def stop(self): self.run = False
    def close(self): pass
class InputStream(_S):
    def _loop(self):
        x = voice_and_noise(6.0)
        i = 0
        while self.run:
            blk = x[i:i + self.bs]
            if len(blk) < self.bs: i = 0; continue
            i += self.bs
            self.cb(np.repeat(blk[:, None], self.ch, 1), self.bs, None, None)
            time.sleep(self.bs / 48000)
class OutputStream(_S):
    def _loop(self):
        name = _dev[self.dev]["name"]; RECORD[name] = []
        while self.run:
            o = np.zeros((self.bs, self.ch), np.float32)
            self.cb(o, self.bs, None, None)
            RECORD[name].append(o[:, 0].copy())
            time.sleep(self.bs / 48000)
