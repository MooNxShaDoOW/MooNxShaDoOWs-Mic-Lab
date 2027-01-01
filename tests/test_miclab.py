"""Tests for MooNxShaDoOW's Mic Lab.  Run:  python -m unittest discover -s tests"""
import json
import os
import re
import shutil
import sys
import threading
import types
import time
import unittest
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "fake_sd"))
sys.path.insert(0, ROOT)

import sounddevice as fake            # noqa: E402  (the fake one)
from miclab import dsp, audio          # noqa: E402

MODEL = os.path.join(ROOT, "models", "denoiser_model.onnx")
SR, B = dsp.SR, dsp.BLOCK


def run(chain_or_obj, x, fn="process"):
    f = getattr(chain_or_obj, fn)
    return np.concatenate([f(x[i:i + B]) for i in range(0, len(x) - B + 1, B)])


def run_amt(obj, x, amount, **kw):
    return np.concatenate([obj.process(x[i:i + B], amount, **kw) for i in range(0, len(x) - B + 1, B)])


def level(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-12)


class TestCleaner(unittest.TestCase):
    def test_removes_noise_keeps_voice(self):
        rng = np.random.default_rng(0)
        voice = 0.3 * fake.speechlike(6, seed=2)
        voice[: SR * 2] = 0                                          # first 2 s: only the fan
        noise = np.convolve(rng.standard_normal(len(voice)), np.ones(8) / 8, "same") * 0.02
        x = (voice + noise).astype(np.float32)
        c = dsp.Cleaner(MODEL)
        y = np.concatenate([c.process(x[i:i + B], 1.0) for i in range(0, len(x) - B + 1, B)])
        d = dsp.Cleaner.DELAY
        before, after = level(x[SR // 2:SR * 2]), level(y[SR // 2 + d:SR * 2 + d])
        self.assertGreater(before - after, 15, "should remove 15+ dB of fan noise")
        v_in = level(voice[SR * 3:SR * 5])
        v_out = level(y[SR * 3 + d:SR * 5 + d])
        self.assertLess(abs(v_in - v_out), 4, "should keep the voice's level (%.1f vs %.1f dB)" % (v_in, v_out))

    def test_strength_zero_is_untouched(self):
        c = dsp.Cleaner(MODEL)
        x = (np.random.default_rng(1).standard_normal(SR) * .05).astype(np.float32)
        y = np.concatenate([c.process(x[i:i + B], 0.0) for i in range(0, SR - B + 1, B)])
        d = dsp.Cleaner.DELAY
        np.testing.assert_allclose(y[d:], x[:len(y) - d], atol=1e-6)


class TestTone(unittest.TestCase):
    def test_presets_do_what_they_say(self):
        x = (np.random.default_rng(2).standard_normal(SR * 3) * .1).astype(np.float32)
        for name, (bass, mud, clar, air) in dsp.TONES.items():
            if name == "phone":
                continue
            t = dsp.Tone()
            t.set(80, bass, mud, clar, air)
            y = run(t, x)
            X, Y = np.abs(np.fft.rfft(x[SR:len(y)])) ** 2, np.abs(np.fft.rfft(y[SR:])) ** 2
            f = np.fft.rfftfreq(len(y) - SR, 1 / SR)
            want = dsp.Tone.response(np.array([300., 3500.]), 80, bass, mud, clar, air)
            for fc, w in zip((300, 3500), want):
                m = (f > fc * .9) & (f < fc * 1.1)
                got = 10 * np.log10(Y[m].sum() / X[m].sum())
                self.assertAlmostEqual(got, 20 * np.log10(w), delta=0.8, msg="%s @ %d Hz" % (name, fc))

    def test_flat_is_bypass(self):
        t = dsp.Tone()
        t.set(0)
        x = np.random.default_rng(3).standard_normal(B).astype(np.float32)
        np.testing.assert_array_equal(t.process(x), x)


class TestPitch(unittest.TestCase):
    def test_semitones(self):
        for st in (-7, -3, 4, 12):
            p = dsp.Pitch()
            p.semis = st
            s = (0.5 * np.sin(2 * np.pi * 200 * np.arange(SR * 2) / SR)).astype(np.float32)
            o = run(p, s)[SR // 2:]
            F = np.abs(np.fft.rfft(o * np.hanning(len(o))))
            got = np.fft.rfftfreq(len(o), 1 / SR)[F.argmax()]
            self.assertAlmostEqual(got, 200 * 2 ** (st / 12), delta=2.0, msg="%+d semitones" % st)

    def test_off_adds_no_delay(self):
        p = dsp.Pitch()
        x = np.random.default_rng(4).standard_normal(B).astype(np.float32)
        np.testing.assert_array_equal(p.process(x), x)


class TestChain(unittest.TestCase):
    def test_never_clips_and_mute_is_silent(self):
        c = dsp.Chain(MODEL)
        c.apply(input_gain=24, output_gain=12)
        x = np.clip(np.random.default_rng(5).standard_normal(SR * 2) * .8, -1, 1).astype(np.float32)
        y = run(c, x)
        self.assertLessEqual(float(np.max(np.abs(y))), dsp.undb(dsp.Leveler.CEILING_DB) + 1e-4)
        self.assertGreater(c.stats["clips"], 0, "clips on the way in are counted for the warning")
        c.apply(mute=True)
        y = run(c, x[:SR])
        self.assertLess(float(np.max(np.abs(y[B:]))), 1e-6)

    def test_auto_level_evens_loud_and_quiet(self):
        sys.path.insert(0, os.path.join(HERE, "fake_sd"))
        v = fake.voice_and_noise(8, seed=3)
        loud, quiet = [], []
        for gain, out in ((0.9, loud), (0.12, quiet)):
            c = dsp.Chain(MODEL)
            y = run(c, v * gain)
            out.append(level(y[SR * 4:][np.abs(y[SR * 4:]) > 1e-3]))
        self.assertLess(abs(loud[0] - quiet[0]), 8, "17.5 dB apart in, under 8 dB apart out")

    def test_quiet_and_loud_mics_both_come_through(self):
        """The cleaner alone mutes voices below about -45 dB - the pre-boost must keep quiet mics alive,
        and must never turn a loud mic down."""
        v = fake.voice_and_noise(8, seed=3)
        for gain in (0.05, 0.12, 2.5):
            c = dsp.Chain(MODEL)
            y = run(c, np.clip(v * gain, -1, 1))
            self.assertGreater(level(y[SR * 4:]), -30, "mic at x%.2f went (almost) silent" % gain)
            self.assertGreaterEqual(c.pre_db, 0.0)

    def test_background_voices_stay_in_the_background(self):
        """While you're quiet, a faint voice in the room / leaking from your headphones must NOT be pulled up to
        talking level (the boosts follow YOUR voice, not whatever is loudest at the moment)."""
        near = fake.voice_and_noise(4, seed=3) * 0.5
        far = fake.voice_and_noise(24, seed=8) * 0.5 * dsp.undb(-40)     # someone 40 dB quieter than you
        for studio in (False, True):
            c = dsp.Chain(MODEL)
            if studio:
                c.apply(**dsp.STUDIO)
            y = run(c, np.concatenate([near, far]).astype(np.float32))
            you = level(y[SR * 2:SR * 4])
            them = level(y[-SR * 8:])
            self.assertGreater(you - them, 25, "background voice came up to %.1f dB vs you at %.1f dB" % (them, you))

    def test_room_is_silent_between_sentences(self):
        """The 'alien hum': what the cleaner leaves in the pauses must not be lifted to talking level."""
        rng = np.random.default_rng(2)
        def room(n):
            f = np.fft.rfft(rng.standard_normal(n)); f /= np.maximum(np.arange(len(f)), 1) ** 0.5
            p = np.fft.irfft(f, n)
            return (p / np.sqrt(np.mean(p * p)) * dsp.undb(-62)).astype(np.float32)
        talk = fake.voice_and_noise(8, seed=3) * 0.3
        for preset in ({}, dsp.STUDIO):
            c = dsp.Chain(MODEL)
            c.apply(**preset)
            y = run(c, np.concatenate([talk + room(len(talk)), room(SR * 20)]).astype(np.float32))
            # second by second (30 Dec): one puff in 18 s of random room noise is chance, and it alone decided the average.
            # A hum is there all the time, and that is what must never be heard
            you, rest = level(y[SR * 4:SR * 8]), y[SR * 10:]
            secs = sorted(level(rest[i:i + SR]) for i in range(0, len(rest) - SR + 1, SR))
            what = "%s: pause %s vs you %.1f dB" % (preset.get("tone", "defaults"), [round(s) for s in secs], you)
            self.assertGreater(you - secs[-3], 40, what)
            self.assertGreater(you - level(rest), 30, what)

    def test_speed(self):
        c = dsp.Chain(MODEL)
        c.apply(tone="radio", pitch=-3)
        x = (np.random.default_rng(6).standard_normal(SR) * .1).astype(np.float32)
        t = time.perf_counter()
        run(c, x)
        ms = (time.perf_counter() - t) / (SR // B) * 1000
        self.assertLess(ms, 6.0, "must stay well inside the 10.7 ms per block")


class TestMicQuality(unittest.TestCase):
    def test_gate_closes_between_words(self):
        noise = (np.random.default_rng(7).standard_normal(SR * 2) * 0.002).astype(np.float32)   # -54 dB room
        g = dsp.Gate()      # you talk at about -20 dB; the room is 34 dB under that
        y = np.concatenate([g.process(noise[i:i + B], 0.6, -20.0) for i in range(0, len(noise) - B + 1, B)])
        self.assertLess(level(y[SR:]), level(noise) - 20)
        g = dsp.Gate()                     # off: the voice passes untouched, one block (10.7 ms) late
        y0 = run_amt(g, noise, 0.0)
        np.testing.assert_array_equal(y0[B:], noise[:len(y0) - B])

    def test_smart_gate_keeps_soft_first_words(self):
        """21 Dec plan: a soft start ('hello', 'so') rose over two 10.7 ms blocks before the gate trusted it, so the
        first 10-20 ms of the word were lost. With the look-ahead the word comes out whole."""
        rng = np.random.default_rng(11)
        room = (rng.standard_normal(SR * 3) * 0.001).astype(np.float32)        # -60 dB room
        t = np.arange(int(SR * 0.4)) / SR
        word = (0.1 * np.sin(2 * np.pi * 180 * t) * np.minimum(1.0, t / 0.03)).astype(np.float32)   # 30 ms soft rise
        start = int(SR * 1.5) + 200                                             # not on a block edge
        x = room.copy()
        x[start:start + len(word)] += word
        g = dsp.Gate()
        y = run_amt(g, x, 0.6, talk_db=-20.0, silence=True)
        d = B                                                                   # the look-ahead delay
        first = slice(start + d, start + d + int(SR * 0.03))                    # the first 30 ms of the word
        ref = x[start:start + int(SR * 0.03)]
        got = y[first]
        self.assertGreater(float(np.sum(got * got)) / float(np.sum(ref * ref)), 0.97, "the word's start comes out whole")
        self.assertEqual(float(np.max(np.abs(y[SR + d:start - 3 * B]))), 0.0, "closed before the word")

    def test_smart_gate_still_ignores_short_blips(self):
        x = np.zeros(SR * 2, np.float32)
        x[int(SR * 1.5):int(SR * 1.5) + 100] = 0.004                                        # a 2 ms tick, -48 dB (talk at -20)
        g = dsp.Gate()
        y = run_amt(g, x, 0.6, talk_db=-20.0, silence=True)
        self.assertEqual(float(np.max(np.abs(y[SR + B:]))), 0.0, "a tiny tick doesn't open the mic")

    def test_total_silence_between_words(self):
        """Measured on a real clip (20 Dec): the -30 dB gate floor still let -71 dB of hiss/hum through."""
        v = fake.voice_and_noise(8, seed=3)                     # talking, then pauses with room noise
        quiet = np.zeros(SR * 3, dtype=np.float32)
        quiet += (np.random.default_rng(1).standard_normal(len(quiet)) * 0.002).astype(np.float32)   # -54 dB room
        x = np.concatenate([v, quiet]).astype(np.float32)
        on = dsp.Chain(MODEL)
        on.apply(silence=True)
        y = run(on, x)
        tail = y[len(v) + 2 * SR:]                               # hold 0.25 s + fade + 0.3 s, then exactly 0
        self.assertEqual(float(np.max(np.abs(tail))), 0.0, "exactly nothing goes out")
        self.assertGreater(level(y[SR * 2:len(v)][np.abs(y[SR * 2:len(v)]) > 1e-3]), -40, "the voice still comes through")
        off = dsp.Chain(MODEL)
        off.apply(silence=False)
        y2 = run(off, x)
        self.assertGreater(float(np.max(np.abs(y2[len(v) + 2 * SR:]))), 0.0, "off: the old -30 dB floor")
        self.assertTrue(dsp.DEFAULTS["silence"])

    def test_compressor_evens_out_sentences(self):
        v = 0.3 * fake.speechlike(8, seed=5).astype(np.float32)
        z = (v * np.repeat(np.tile([1.0, 0.3], 4), SR)[:len(v)]).astype(np.float32)
        y = run_amt(dsp.Compressor(), z, 0.5)
        gap_in = level(z[4 * SR:5 * SR]) - level(z[5 * SR:6 * SR])
        gap_out = level(y[4 * SR:5 * SR]) - level(y[5 * SR:6 * SR])
        self.assertLess(gap_out, gap_in - 4)

    def test_deesser_only_touches_sharp_s(self):
        rng = np.random.default_rng(0)
        v = 0.3 * fake.speechlike(4, seed=5).astype(np.float32)
        x, n = v.copy(), int(0.12 * SR)
        hp = lambda a: np.fft.irfft(np.fft.rfft(a) * (np.fft.rfftfreq(len(a), 1 / SR) > 5000), len(a))
        for t0 in (0.5, 1.5, 2.5, 3.3):
            i = int(t0 * SR)
            h = hp(rng.standard_normal(n))
            x[i:i + n] += (0.2 * h / np.max(np.abs(h))).astype(np.float32)
        y = run_amt(dsp.DeEsser(), x, 0.6)[dsp.DeEsser.D:]
        i, j = int(1.5 * SR), int(1.8 * SR)
        self.assertLess(level(hp(y[i:i + n])), level(hp(x[i:i + n])) - 4, "the 's' band goes down")
        np.testing.assert_allclose(y[j:j + SR // 2], x[j:j + SR // 2], atol=1e-5, err_msg="plain voice untouched")

    def test_warmth_adds_harmonics_keeps_level(self):
        x = (0.03 * np.sin(2 * np.pi * 200 * np.arange(SR) / SR)).astype(np.float32)
        y = run_amt(dsp.Warmth(), x, 0.35)[SR // 2:]
        F = np.abs(np.fft.rfft(y * np.hanning(len(y))))
        f = np.fft.rfftfreq(len(y), 1 / SR)
        h3 = 20 * np.log10(F[np.argmin(abs(f - 600))] / F[np.argmin(abs(f - 200))])
        self.assertGreater(h3, -50, "audible harmonics")
        self.assertLess(h3, -25, "but tasteful, not distortion")
        self.assertLess(abs(level(y) - level(x[SR // 2:])), 1.0)

    def test_studio_sound(self):
        for k, v in dsp.STUDIO.items():
            self.assertIn(k, dsp.DEFAULTS)
        self.assertIn(dsp.STUDIO["tone"], dsp.TONES)
        c = dsp.Chain(MODEL)
        c.apply(**dsp.STUDIO)
        v = fake.voice_and_noise(5, seed=4)
        t = time.perf_counter()
        y = run(c, v)
        self.assertLess((time.perf_counter() - t) / (len(v) // B) * 1000, 6.0)
        self.assertTrue(np.all(np.isfinite(y)))
        self.assertLessEqual(float(np.max(np.abs(y))), dsp.undb(dsp.Leveler.CEILING_DB) + 1e-4)
        self.assertGreater(level(y[SR * 3:]), -30)


class TestFifo(unittest.TestCase):
    def test_clock_drift_stays_bounded(self):
        f = audio.Fifo()
        for i in range(500):                         # writer 2% faster than the reader
            f.write(np.ones(B, np.float32))
            if i % 50 != 0:
                f.read(B)
        self.assertLessEqual(len(f.buf), f.max)

    @staticmethod
    def sim(f, minutes=5.0, out_fast=0.0, late_every=0, late_ms=0.0, tone=False):
        """Simulates the mic writing a block every 10.7 ms (sometimes late) and an output whose clock runs
        out_fast faster. Returns (gaps, the played sound)."""
        dt_w = B / SR
        dt_r = B / (SR * (1.0 + out_fast))
        t_nom, t_r, k, ph, ready = 0.0, 0.0, 0, 0, 0.0
        played = []
        end = minutes * 60.0
        while t_r < end:
            # a block is ready when the mic has it and the processing before it is done: a slow moment delays that
            # block, and the ones queued behind it follow straight after (the mic's own clock never slips)
            arrive = max(ready, t_nom + (late_ms / 1000.0 if late_every and k % late_every == late_every - 1 else 0.0))
            if arrive <= t_r:
                x = (np.sin(2 * np.pi * 220 * (np.arange(B) + ph) / SR) * 0.5).astype(np.float32) if tone \
                    else np.full(B, 0.5, np.float32)
                ph += B
                f.write(x)
                ready = arrive
                t_nom += dt_w
                k += 1
            else:
                played.append(f.read(B))
                t_r += dt_r
        return f.underruns, np.concatenate(played) if played else np.zeros(0)

    def test_no_gaps_when_the_output_clock_runs_fast(self):
        """Gk7o (20 Dec): stutters while talking - an output a hair faster than the mic used to run dry again and again."""
        gaps, _ = self.sim(audio.Fifo(), minutes=5, out_fast=0.0015)
        self.assertEqual(gaps, 0)

    def test_a_slow_moment_costs_at_most_a_gap_or_two(self):
        f = audio.Fifo()
        gaps, _ = self.sim(f, minutes=3, late_every=300, late_ms=30.0)      # a 30 ms hiccup every ~3 s
        self.assertLessEqual(gaps, 2, "the cushion grows after a gap")
        self.assertLessEqual(f.ms(), 86)

    def test_the_correction_is_smooth(self):
        _, y = self.sim(audio.Fifo(), minutes=0.5, out_fast=0.002, tone=True)
        y = y[SR:]                                                       # (after the start)
        jump = float(np.max(np.abs(np.diff(y))))
        self.assertLess(jump, 0.5 * 2 * np.pi * 220 / SR * 1.5, "no clicks: never a jump bigger than the tone's own slope")


class TestApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import miclab.app as A
        A.DATA = os.path.join(HERE, "_user_test")
        os.makedirs(A.DATA, exist_ok=True)
        A.SETTINGS = os.path.join(A.DATA, "settings.json")
        A.PORT_FILE = os.path.join(A.DATA, "port.txt")
        A.LOG = os.path.join(A.DATA, "log.txt")
        A.PORT = 18790
        A.autostart_get = lambda: False
        cls.autostart_calls = []
        A.autostart_set = lambda on: cls.autostart_calls.append(on)
        cls.A = A
        cls.app = A.App()
        cls.srv, cls.port = A.make_server(cls.app)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.app.start_audio()
        time.sleep(1.5)

    @classmethod
    def tearDownClass(cls):
        cls.app.shutdown()
        cls.srv.shutdown()
        import shutil
        shutil.rmtree(os.path.join(HERE, "_user_test"), ignore_errors=True)

    def post(self, path, body, header=True):
        h = {"Content-Type": "application/json"}
        if header:
            h["X-Mic-Lab"] = "1"
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=json.dumps(body).encode(), headers=h)
        return json.loads(urllib.request.urlopen(r).read())

    def test_finds_devices(self):
        st = self.app.state()
        self.assertTrue(st["cable_found"])
        self.assertTrue(st["status"]["running"])
        self.assertIn("CABLE Input", st["status"]["cable"])
        self.assertNotIn("CABLE Output (VB-Audio Virtual Cable)", st["mics"], "the virtual mic must never be our input")

    def test_never_picks_another_apps_virtual_mic_by_itself(self):
        nv = [i for i, d in enumerate(fake._dev) if d["name"] == "Microphone (NVIDIA Broadcast)"][0]
        old, fake.DEFAULT_IN = fake.DEFAULT_IN, nv           # Windows' default mic = NVIDIA Broadcast
        mic = self.app.settings.get("mic")
        self.app.settings["mic"] = ""
        try:
            st = self.app.start_audio()
            self.assertEqual(st["input"], "Microphone (Realtek)")
        finally:
            fake.DEFAULT_IN = old
            self.app.settings["mic"] = mic
            self.app.start_audio()

    def test_other_sites_cant_change_settings(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.post("/api/set", {"mute": True}, header=False)

    def test_settings_are_kept_in_range(self):
        st = self.post("/api/set", {"pitch": 99, "strength": -3, "bass": "4", "tone": "nonsense"})
        s = st["settings"]
        self.assertEqual((s["pitch"], s["strength"], s["bass"]), (12.0, 0.0, 4.0))
        self.assertIn(s["tone"], dsp.TONES)
        self.post("/api/set", {"pitch": 0, "strength": 0.9, "bass": 0})

    def test_first_run_turns_on_start_with_windows(self):
        self.assertEqual(self.autostart_calls[:1], [True])
        self.assertTrue(self.app.settings.get("autostart_init"))

    def test_old_gate_setting_is_replaced(self):
        import tempfile
        A, keep = self.A, self.A.SETTINGS
        with tempfile.TemporaryDirectory() as d:
            A.SETTINGS = os.path.join(d, "settings.json")
            try:
                with open(A.SETTINGS, "w", encoding="utf-8") as f:
                    json.dump({"gate": 0.15, "bass": 2.0}, f)
                s = A.load_settings()
            finally:
                A.SETTINGS = keep
        self.assertEqual(s["gate"], dsp.DEFAULTS["gate"])
        self.assertEqual(s["bass"], 2.0)
        self.assertEqual(s["version"], A.SETTINGS_VERSION)

    def test_accents_like_the_beat_lab(self):
        st = self.post("/api/set", {"accent": "sunset"})
        self.assertEqual(st["settings"]["accent"], "sunset")
        st = self.post("/api/set", {"accent": "<b>"})
        self.assertEqual(st["settings"]["accent"], "sunset")
        self.post("/api/set", {"accent": "default"})

    def test_studio_button_values_are_accepted(self):
        st = self.post("/api/set", dict(self.app.state()["studio"]))
        for k, v in dsp.STUDIO.items():
            self.assertEqual(st["settings"][k], v, k)
        self.post("/api/set", {k: dsp.DEFAULTS[k] for k in dsp.STUDIO})

    def test_watchdog_notices_a_dead_mic(self):
        self.assertTrue(self.app.engine.healthy())
        self.app.engine.last_in -= 10            # as if the headset got unplugged 10 s ago
        self.assertFalse(self.app.engine.healthy())
        self.app.start_audio(rescan=True)         # what the watchdog does
        time.sleep(0.5)
        self.assertTrue(self.app.engine.healthy())

    def test_sound_reaches_the_virtual_mic(self):
        time.sleep(1.5)                                # (other tests restart the audio)
        rec = fake.RECORD.get("CABLE Input (VB-Audio Virtual Cable)", [])
        y = np.concatenate(rec[-100:]) if rec else np.zeros(1)
        self.assertGreater(float(np.max(np.abs(y))), 0.01)


class TestRelease(unittest.TestCase):
    def test_bat_rules(self):
        for f in ("Setup.bat",):
            raw = open(os.path.join(ROOT, f), "rb").read()
            self.assertTrue(all(b < 128 for b in raw), f + " must be plain ASCII")
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""), f + " must use CRLF")
            self.assertFalse(b"powershell" in raw.lower(), f + " must not use PowerShell")

    def test_setup_has_everything_it_copies(self):
        for f in ("miclab/app.py", "miclab/selftest.py", "miclab/ui/index.html", "models/denoiser_model.onnx",
                  "launcher/MicLabWindow.cs", "icon.ico", "LICENSE", "CREDITS.md", "README.md", "GUIDE.md", "GUIDE.ar.md", "Setup.bat", "installer/Setup.cs"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, f)), f)

    def test_setup_bat_builds_with_windows_csc(self):
        bat = open(os.path.join(ROOT, "Setup.bat"), encoding="ascii").read()
        self.assertIn(r"Microsoft.NET\Framework64\v4.0.30319\csc.exe", bat)
        for ref in ("System.Windows.Forms.dll", "System.Drawing.dll", "System.IO.Compression.dll", "System.IO.Compression.FileSystem.dll"):
            self.assertIn(ref, bat)
        self.assertIn('"installer\\Setup.cs"', bat)
        self.assertIn('start "" "Setup.exe"', bat)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "Setup.exe")), "no prebuilt Setup.exe in the release")

    def test_setup_downloads_are_pinned(self):
        import re
        cs = open(os.path.join(ROOT, "installer", "Setup.cs"), encoding="utf-8").read()
        wheels = re.findall(r'new\[\] \{ "([^"]+\.whl)", "(https://files\.pythonhosted\.org/[^"]+)", "([0-9a-f]{64})" \}', cs)
        self.assertEqual(len(wheels), 7)
        for name, url, _ in wheels:
            self.assertTrue(url.endswith("/" + name), name)
        names = {w[0].split("-")[0] for w in wheels}
        self.assertEqual(names, {"cffi", "numpy", "onnxruntime", "pillow", "pystray", "six", "sounddevice"})
        self.assertIn('PyVer = "3.12', cs)
        self.assertIn("python312._pth", cs)

    def test_setup_only_uses_dotnet48_methods(self):
        """Setup.exe is built with Mono here but runs on Windows' .NET 4.8, which has no single-char TrimEnd/TrimStart/
        Split/Contains/StartsWith/EndsWith overloads (that was a MissingMethodException crash on the Folder page)."""
        import re
        for f in ("installer/Setup.cs", "launcher/MicLabWindow.cs"):
            src = open(os.path.join(ROOT, f), encoding="utf-8").read()
            bad = re.findall(r"\.(?:TrimEnd|TrimStart|Trim|Split|Contains|StartsWith|EndsWith|IndexOf)\('(?:[^'\\]|\\.)'\s*[,)]", src)
            self.assertEqual(bad, [], f)

    def test_release_zip_is_small_and_complete(self):
        import tempfile, zipfile
        sys.path.insert(0, os.path.join(ROOT, "installer"))
        import make_zip
        with tempfile.TemporaryDirectory() as d:
            p = make_zip.build(d)
            self.assertLess(os.path.getsize(p), 1 << 20, "the Setup zip should stay small")
            names = set(zipfile.ZipFile(p).namelist())
        pre = make_zip.NAME + "/"
        for need in ("Setup.bat", "installer/Setup.cs", "miclab/app.py", "miclab/audio.py", "miclab/dsp.py", "miclab/selftest.py",
                     "miclab/ui/index.html", "miclab/ui/app.js", "miclab/ui/app.css", "miclab/ui/icon.png",
                     "launcher/MicLabWindow.cs", "icon.ico", "LICENSE", "CREDITS.md", "README.md", "GUIDE.md", "GUIDE.ar.md",
                     "models/DeepFilterNet-LICENSE-MIT.txt", "models/DeepFilterNet-LICENSE-APACHE.txt"):
            self.assertIn(pre + need, names)
        # everything the app imports or serves is in it
        for base, dirs, files in os.walk(os.path.join(ROOT, "miclab")):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in files:
                if not f.endswith(".pyc"):
                    self.assertIn(pre + os.path.relpath(os.path.join(base, f), ROOT).replace(os.sep, "/"), names)
        for f in names:
            self.assertFalse(f.endswith(".onnx") or "/tests/" in f or "__pycache__" in f or "/user/" in f, f)
        # Setup copies only files that the zip has (or that it downloads)
        cs = open(os.path.join(ROOT, "installer", "Setup.cs"), encoding="utf-8").read()
        for f in ("icon.ico", "LICENSE", "CREDITS.md", "README.md", "GUIDE.md", "GUIDE.ar.md"):
            self.assertIn('"%s"' % f, cs)
            self.assertIn(pre + f, names)

    def test_no_minus_zero_in_the_pills(self):
        js = open(os.path.join(ROOT, "miclab", "ui", "app.js"), encoding="utf-8").read()
        self.assertNotIn("-{0}", js, "a minus sign in front of a value shows '-0.0' when nothing is happening")

    def test_csharp_is_csharp5(self):
        """Windows' built-in csc only knows C# 5 and Mono's -langversion:5 misses some C# 6 features (an "await" in a
        catch block slipped through and MicLab.exe silently failed to build). Look for every C# 6+ feature here."""
        import re
        for f in ("installer/Setup.cs", "launcher/MicLabWindow.cs"):
            src = open(os.path.join(ROOT, f), encoding="utf-8").read()
            code = re.sub(r'@"(?:[^"]|"")*"|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\])\'', '""', src)   # strings out
            code = re.sub(r"//[^\n]*|/\*.*?\*/", "", code, flags=re.S)                                        # comments out
            self.assertNotRegex(src, r'\$@?"', f + ": string interpolation $\"...\" is C# 6")
            self.assertNotRegex(code, r"\?\.[A-Za-z_]|\?\[", f + ": ?. / ?[ is C# 6")
            self.assertNotRegex(code, r"\bnameof\s*\(", f + ": nameof is C# 6")
            self.assertNotRegex(code, r"\busing\s+static\b", f + ": using static is C# 6")
            self.assertNotRegex(code, r"\bcatch\s*\([^)]*\)\s*when\b", f + ": exception filters are C# 6")
            self.assertNotRegex(code, r"\{\s*get;\s*(?:set;\s*)?\}\s*=", f + ": auto-property initializers are C# 6")
            self.assertNotRegex(code, r"\b(?:out\s+var|is\s+\w+\s+\w+\s*\)|default\s*[;,)])", f + ": C# 7 syntax")
            # await inside catch / finally (C# 6): walk the braces of every catch/finally block
            for m in re.finditer(r"\b(catch|finally)\b[^{;]*\{", code):
                depth, i = 1, m.end()
                while depth and i < len(code):
                    depth += {"{": 1, "}": -1}.get(code[i], 0)
                    i += 1
                self.assertNotRegex(code[m.end():i], r"\bawait\b", f + ": 'await' inside a %s block is C# 6" % m.group(1))
            # expression-bodied members (C# 6):  ...) => expr;  at class level - methods/properties declared with =>
            for line in code.splitlines():
                if re.match(r"\s*(?:(?:public|private|protected|internal|static|override|virtual|readonly)\s+)+[\w<>\[\],]+\s+\w+\s*(?:\([^)]*\))?\s*=>", line):
                    self.fail(f + ": expression-bodied member is C# 6: " + line.strip())

    def test_setup_downloads_the_voice_cleaner_pinned(self):
        import re, hashlib
        cs = open(os.path.join(ROOT, "installer", "Setup.cs"), encoding="utf-8").read()
        url = re.search(r'ModelUrl = "([^"]+)"', cs).group(1)
        sha = re.search(r'ModelSha = "([0-9a-f]{64})"', cs).group(1)
        self.assertRegex(url, r"^https://raw\.githubusercontent\.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/[0-9a-f]{40}/models/denoiser_model\.onnx$")
        with open(MODEL, "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), sha, "Setup's fingerprint must match the model")
        self.assertIn("Sha256(f) != Info.ModelSha", cs)
        self.assertNotIn(r'models\\denoiser_model.onnx")))', cs, "Setup must not require the model next to it")

    def test_versions_agree(self):
        import re
        import miclab.app as A
        cs = open(os.path.join(ROOT, "installer", "Setup.cs"), encoding="utf-8").read()
        self.assertEqual(re.search(r'Version = "([^"]+)"', cs).group(1), A.VERSION)

    @unittest.skipUnless(shutil.which("mcs") and shutil.which("mono"), "needs Mono to build Setup")
    def test_setup_builds_and_calls_only_dotnet48_methods(self):
        """Build Setup.cs like Windows' csc would (C# 5) and list every .NET method it calls: none of the overloads
        that exist in Mono but not in .NET Framework 4.8 (that was the MissingMethodException crash)."""
        import tempfile, subprocess
        with tempfile.TemporaryDirectory() as d:
            exe, tool = os.path.join(d, "Setup.exe"), os.path.join(d, "calls.exe")
            r = subprocess.run(["mcs", "-langversion:5", "-target:winexe", "-out:" + exe, "-r:System.Windows.Forms.dll",
                                "-r:System.Drawing.dll", "-r:System.dll", "-r:System.IO.Compression.dll",
                                "-r:System.IO.Compression.FileSystem.dll", os.path.join(ROOT, "installer", "Setup.cs")],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            subprocess.run(["mcs", "-out:" + tool, os.path.join(ROOT, "tests", "dotnet_calls.cs")], capture_output=True, check=True)
            calls = subprocess.run(["mono", tool, exe], capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertGreater(len(calls), 100)
        mono_only = [c for c in calls if re.match(r"System\.String::(TrimEnd|TrimStart|Trim|Split|Contains|StartsWith|EndsWith|"
                                                  r"IndexOf|LastIndexOf|Join|Concat)\((Char\)|Char,|ReadOnlySpan)", c)
                     or re.match(r"System\.String::Replace\(String,String,", c)
                     or re.match(r"System\.String::(Contains|IndexOf)\(String,StringComparison\)", c)]
        self.assertEqual(mono_only, [])

    def test_window_and_app_agree_on_the_port(self):
        import re
        py = open(os.path.join(ROOT, "miclab", "app.py"), encoding="utf-8").read()
        port = int(re.search(r"^PORT = (\d+)", py, re.M).group(1))
        cs = open(os.path.join(ROOT, "launcher", "MicLabWindow.cs"), encoding="utf-8").read()
        self.assertIn("Port = %d;" % port, cs)
        self.assertIn("Up(%d)" % port, cs)
        self.assertIn('"X-Mic-Lab", "1"', cs)



class TestVersion2(unittest.TestCase):
    """30 Dec, v2."""

    def test_usual_level_like_before(self):
        """A test version followed an average: typing in the pauses pulled it down and the voice came out squashed."""
        lv, old = dsp.TalkLevel(-50.0), -50.0
        r = np.random.default_rng(1)
        for i in range(9000):
            x = float(r.uniform(-34, -24)) if (i // 200) % 2 else float(r.uniform(-75, -45))
            old = max(x, old - 0.1 * B / SR)
            self.assertAlmostEqual(lv.feed(x, x > -45), old, places=6)

    def test_usual_level_forgets_a_bump(self):
        lv = dsp.TalkLevel(-50.0)
        for i in range(4000):
            lv.feed(-30.0 if i % 40 < 30 else -60.0, i % 40 < 30)
        for _ in range(8):
            lv.feed(-5.0)
        for i in range(200):
            lv.feed(-32.0 if i % 40 < 30 else -60.0, i % 40 < 30)
        self.assertLess(lv.db, -28.0, "after a bump on the desk you're heard again at once")

    def test_mute_key_names(self):
        from miclab import hotkey
        self.assertEqual(hotkey.parse("Shift+Ctrl+KeyQ")[2], "Ctrl+Shift+KeyQ")
        self.assertTrue(hotkey.parse("F8"))
        for bad in ("KeyM", "Shift+KeyM", "F12", "Ctrl+KeyC", "Ctrl+KeyV", "Alt+F4", "Enter", "", None, 5):
            self.assertFalse(hotkey.parse(bad), str(bad))

    def test_voice_check_says_what_is_wrong(self):
        from miclab import voicecheck as V
        n = (V.QUIET_N + V.TALK_N) * B
        model = os.path.join(ROOT, "models", "denoiser_model.onnx")
        self.assertEqual(V.decide(np.zeros(n, np.float32), dict(dsp.DEFAULTS), model), "nothing")
        room = (np.random.default_rng(2).standard_normal(n) * 0.003).astype(np.float32)
        self.assertEqual(V.decide(room, dict(dsp.DEFAULTS), model), "no_voice")

    def test_voice_check_never_writes_a_file(self):
        src = open(os.path.join(ROOT, "miclab", "voicecheck.py"), encoding="utf-8").read()
        for word in ("open(", "tofile", "np.save", "wave."):
            self.assertNotIn(word, src.replace("Popen(", ""))

    def test_one_program_in_task_manager(self):
        cs = open(os.path.join(ROOT, "launcher", "MicLabWindow.cs"), encoding="utf-8").read()
        self.assertIn('"MooNxShaDoOWsMicLab.Host"', cs)
        self.assertEqual(cs.count("static int Main("), 1)
        self.assertIn("host.EnsureEngine()", cs)

    @staticmethod
    def gated(levels, ahead=True, talk=-22.0, amount=0.45):
        """Blocks at these levels through the gate, as the chain does it: the mic is heard three blocks earlier."""
        r = np.random.default_rng(4)
        g, out = dsp.Gate(), []
        for i, v in enumerate(levels):
            x = r.standard_normal(B)
            x = (x / np.sqrt(np.mean(x * x)) * 10 ** (v / 20)).astype(np.float32)
            nxt = levels[min(i + 3, len(levels) - 1)]
            y = g.process(x, amount, talk, True, nxt if ahead else None)
            out.append(20 * np.log10(np.sqrt(np.mean(y * y)) + 1e-9))
        return out[1:], g                                       # (the gate is one block late)

    WORD = [-80] * 40 + [-72, -62, -55, -50, -46, -40, -30, -24, -22, -22, -22, -24]

    def test_first_letter_is_whole(self):
        """30 Dec: "the first letter gets killed by processing"."""
        out, _ = self.gated(self.WORD)
        for i in (41, 42, 43, 44):
            self.assertAlmostEqual(out[i], self.WORD[i], delta=5.5 if i == 41 else 0.5)      # (the first block fades in)
        before, _ = self.gated(self.WORD, ahead=False)
        self.assertLess(before[42], -90, "(without looking ahead that start was thrown away)")

    def test_a_key_the_cleaner_removed_does_not_open(self):
        r = np.random.default_rng(4)
        g = dsp.Gate()
        for i in range(120):
            x = (r.standard_normal(B) * 10 ** (-80 / 20)).astype(np.float32)
            g.process(x, 0.45, -22.0, True, -20.0 if i % 20 == 0 else -60.0)     # loud in the mic, gone after the cleaner
        self.assertEqual(g.g, 0.0)

    def test_someone_far_away_does_not_open(self):
        out, g = self.gated([-80] * 40 + [-62, -58, -55, -54, -55] * 6)
        self.assertLess(max(out[30:]), -90)

    def test_no_puff_of_air_after_a_word(self):
        c, r = dsp.Compressor(), np.random.default_rng(4)
        blk = lambda v: (r.standard_normal(B) * 10 ** (v / 20)).astype(np.float32)
        for i in range(300):
            c.process(blk(-22 if i % 30 < 24 else -30), 0.3)
        at_end = c.applied
        for i in range(20):
            c.process(blk(-65), 0.3, tail=True)
        self.assertLessEqual(c.applied, at_end + 1e-6)
        out, _ = self.gated([-22] * 30 + [-60] * 60)
        self.assertLess(out[50], -65.0, "the room fades with the word")
        self.assertLess(out[80], -100.0, "and then nothing at all")

    class SeeThrough:
        """Stands in for the cleaner: takes the room away and notes how strong it was asked to be."""
        def __init__(self):
            self.used, self.wait = [], [np.zeros(B, np.float32)] * 3

        def reset(self):
            pass

        def process(self, x, strength):
            self.used.append(strength)
            self.wait.append(x if np.sqrt(np.mean(x * x)) > 0.02 else x * 0.001)
            return self.wait.pop(0)

    def in_a_room(self, room_db, strength):
        c, r = dsp.Chain(None), np.random.default_rng(6)
        c.cleaner = self.SeeThrough()
        c.apply(strength=strength)
        out = []
        for i in range(1500):
            v = -24 if i % 150 > 90 else room_db
            out.append(c.process((r.standard_normal(B) * 10 ** (v / 20)).astype(np.float32)))
        return c, out

    def test_cleans_harder_when_the_room_is_loud(self):
        """30 Dec: 75 % was right in the morning; with the AC on, what it leaves in was air around every word."""
        c, _ = self.in_a_room(-41, 0.75)
        self.assertAlmostEqual(c.room_db, -41, delta=2.0)
        self.assertGreater(c.cleaner.used[-1], 0.93)
        c, _ = self.in_a_room(-66, 0.75)
        self.assertEqual(c.cleaner.used[-1], 0.75, "a quiet room: your own setting")
        c, _ = self.in_a_room(-41, 0.3)
        self.assertEqual(c.cleaner.used[-1], 0.3, "somebody who wants to hear the room keeps it")

    def test_a_loud_room_is_not_a_word(self):
        c, out = self.in_a_room(-41, 0.75)
        rest = [np.abs(y).max() for i, y in enumerate(out) if i > 600 and 55 < i % 150 <= 85]
        self.assertLess(max(rest), 1e-5, "an AC must not hold the gate open")

    def rides(self, *phrases):
        """Phrases of 1 s at these levels with 0.5 s of nothing between -> the gain at the end of each."""
        r, out = dsp.Ride(), []
        for v in phrases:
            for i in range(94):
                r.listen(v, 2 if v > -36 else 1)
            out.append(r.db)
            for i in range(47):
                r.listen(-80, 0)
        return r, out

    def test_quiet_talking_comes_up_and_shouting_stops_at_a_limit(self):
        """30 Dec, a user's idea: talk any way you like - quiet comes up, loud never passes a limit, normal is left alone."""
        r, g = self.rides(-22, -22, -22, -22, -24, -20.5, -32, -40, -10, -22)
        self.assertAlmostEqual(g[3], 0.0, delta=0.1)
        self.assertAlmostEqual(g[4], 0.0, delta=0.6, msg="a bit softer: left alone")
        self.assertAlmostEqual(g[5], 0.0, delta=0.6, msg="a bit louder: left alone")
        self.assertGreater(g[6], 2.0, "quiet talking comes up")
        self.assertGreater(g[7], 4.0, "very quiet talking too")
        self.assertLessEqual(max(g), dsp.Ride.MOST_UP + 0.01)
        for d in range(0, 40):
            self.assertLessEqual(d + r.shape(d), dsp.Ride.MOST + 1e-6, "never more than this above your usual loudness")

    def test_soft_talking_is_not_your_usual_loudness(self):
        r, _ = self.rides(-22, -22, -22, -22)
        u = r.usual
        for i in range(1000):
            r.listen(-37, 1)
        self.assertEqual(r.usual, u, "a TV or whispering must not move what 'normal' means")

    def test_compressor_knows_your_real_level(self):
        """The gaps between words made your 'usual' level far too low: normal talking was squeezed by 10 dB."""
        c, r = dsp.Compressor(), np.random.default_rng(4)
        for k in range(1500):
            you = k % 10 < 6
            c.process((r.standard_normal(B) * 10 ** ((-25 if you else -55) / 20)).astype(np.float32), 0.3, False, you)
        self.assertAlmostEqual(c.ref, -25, delta=1.0)
        self.assertLess(c.gr, 5.0)

    def test_simple_view_is_simple(self):
        """30 Dec: easy for people who never touched an audio setting - no slider and no sound word in the simple view."""
        html = open(os.path.join(ROOT, "miclab", "ui", "index.html"), encoding="utf-8").read()
        cards = re.findall(r'<section class="card([^"]*)"[^>]*>(.*?)</section>', html, re.S)
        self.assertIn('<body data-accent="default" class="simple">', html)
        self.assertIn('view(v !== "advanced")', open(os.path.join(ROOT, "miclab", "ui", "app.js"), encoding="utf-8").read())      # the default
        for cls, body in cards:
            if "adv" in cls:
                continue
            body = re.sub(r'<div class="slider adv">.*?</div>', "", body, flags=re.S)
            self.assertNotIn('type="range"', body)
            for word in ("Gate", "Compressor", "De-esser", "Clarity", "Mic boost"):
                self.assertNotIn(">%s<" % word, body)
        js = open(os.path.join(ROOT, "miclab", "ui", "app.js"), encoding="utf-8").read()
        ar, en = js[js.index("const AR"):js.index("const EN")], js[js.index("const EN"):js.index("function T(")]
        for k in ("easy_how", "view_full", "view_easy", "say_on", "say_mute", "say_need", "easy_low", "easy_high"):
            self.assertIn('"%s"' % k, ar)
            self.assertIn(k + ":", en)

    def test_muted_badge_stays_in_its_place(self):
        """The badge in the title bar and the Mute button shared the class 'mute': muted, the badge took the button's
        place in the corner and covered the minimise and close buttons."""
        css = open(os.path.join(ROOT, "miclab", "ui", "app.css"), encoding="utf-8").read()
        self.assertIsNone(re.search(r"(?m)^\s*\.mute\b", css), "a rule for every .mute also moves the badge")
        self.assertRegex(css, r"(?m)^#mute \{ position: absolute")

    def test_every_text_is_in_arabic(self):
        js = open(os.path.join(ROOT, "miclab", "ui", "app.js"), encoding="utf-8").read()
        ar = js[js.index("const AR"):js.index("const EN")] if "const EN" in js else js
        html = open(os.path.join(ROOT, "miclab", "ui", "index.html"), encoding="utf-8").read()
        for key in ("vc_sub", "vc_read", "vc_keep", "vc_drop", "hk_sub", "hk_press", "hk_mute", "hk_talk", "hk_sound", "snd_new", "health"):
            self.assertIn('"%s"' % key, ar)
        self.assertIn('id="vc_go"', html)



class TestPcSoundStereo(unittest.TestCase):
    """2 Jan (a user noticed: "our share your pc sound dont support stereo"): left stays left, right stays right."""

    def music(self, n=300):
        t = np.arange(n * B) / SR
        return np.stack([0.2 * np.sin(2 * np.pi * 440 * t), 0.1 * np.sin(2 * np.pi * 660 * t)], 1).astype(np.float32)

    def go(self, y, m, talking=False, wide=False):
        from miclab import pcsound as P
        from miclab.wide import Wide
        pc, w, out, mine = P.PcSound(lambda s: None), Wide(), [], []
        pc.on = True
        pc.sources = {1: types.SimpleNamespace(fifo=audio.Fifo(4), stop=False)}
        for i in range(0, len(y) - B + 1, B):
            pc.sources[1].fifo.write(m[i:i + B])
            v = y[i:i + B]
            if wide:
                v = w.spread(*w.process(v, True, 1.0, -1.0))
            mine.append(v)
            out.append(pc.mix(v, 1.0, talking, False))
        return out, mine

    def test_left_stays_left(self):
        m = self.music()
        out, _ = self.go(np.zeros(len(m), np.float32), m)
        y = np.concatenate(out[100:])
        f = np.fft.rfftfreq(len(y), 1 / SR)
        at = lambda c, hz: np.abs(np.fft.rfft(y[:, c] * np.hanning(len(y))))[np.argmin(np.abs(f - hz))]
        self.assertGreater(at(0, 440), 300 * at(0, 660))                       # nothing of the one in the other
        self.assertGreater(at(1, 660), 300 * at(1, 440))
        rms = np.sqrt((y.astype(float) ** 2).mean(0))
        self.assertAlmostEqual(rms[0] / rms[1], 2.0, delta=0.01)                  # and the balance is kept

    def test_starting_stopping_and_muting_does_not_click(self):
        """From one channel to two and back, through the cushion to the virtual mic, with Wide voice off and on."""
        from miclab import pcsound as P
        from miclab.wide import Wide
        n = 400
        t = np.arange(n * B) / SR
        voice, m = (0.2 * np.sin(2 * np.pi * 200 * t)).astype(np.float32), self.music(n)
        most = np.abs(np.diff(voice)).max() * 2 + np.abs(np.diff(m, axis=0)).max()
        for wide in (False, True):
            pc, w, cable, out = P.PcSound(lambda s: None), Wide(), audio.Fifo(4), []
            pc.on, pc.sources = True, {1: types.SimpleNamespace(fifo=audio.Fifo(4), stop=False)}
            for i in range(n):
                k = slice(i * B, (i + 1) * B)
                pc.sources[1].fifo.write(m[k])
                v = w.spread(*w.process(voice[k], True)) if wide else voice[k]
                cable.write(pc.mix(v, 1.0, False, (i // 80) % 2 == 0))             # muted, on, muted, on, muted
                y = cable.read(B)
                out.append(y if y.ndim == 2 else np.stack([y, y], 1))
            y = np.concatenate(out[20:])
            self.assertLess(np.abs(np.diff(y, axis=0)).max(), 1.1 * most)
            self.assertEqual(cable.underruns, 0)
            apart = lambda a, b: np.abs(y[(a - 20) * B:(b - 20) * B, 0] - y[(a - 20) * B:(b - 20) * B, 1]).max()
            self.assertGreater(apart(120, 150), 0.1)                            # the music is really there, in stereo
            if not wide:
                self.assertEqual(apart(380, 399), 0.0)                          # muted: only your voice, both ears the same

    def test_voice_is_untouched_and_nothing_is_too_loud(self):
        t = np.arange(300 * B) / SR
        y, m = (0.7 * np.sin(2 * np.pi * 200 * t)).astype(np.float32), self.music() * 4.9
        for wide in (False, True):
            out, mine = self.go(y, m, wide=wide)
            quiet, _ = self.go(y, m * 0, wide=wide)
            for a, b in zip(quiet, mine):                                       # nothing playing: exactly your voice
                self.assertTrue(np.array_equal(a, b))
            self.assertLessEqual(np.abs(np.concatenate(out[20:])).max(), dsp.undb(dsp.Leveler.CEILING_DB) + 1e-5)

    def test_one_channel_still_works(self):
        from miclab import pcsound as P
        u, v = P.Under(), np.full(B, 0.1, np.float32)
        self.assertEqual(u.process(v, v, 1.0, False, False).shape, (B,))
        self.assertEqual(u.process(np.stack([v, v], 1), v, 1.0, False, False).shape, (B, 2))
        self.assertEqual(u.process(v, np.stack([v, v], 1), 1.0, False, False).shape, (B, 2))

    def test_recorder_keeps_both_sides(self):
        src = open(os.path.join(ROOT, "miclab", "pcsound.py"), encoding="utf-8").read()
        self.assertNotIn(".mean(axis=1", src)


class TestWide(unittest.TestCase):
    """1 Jan: Wide voice. It must never cost clarity: off = nothing changes, mono = your normal voice, no echo, never louder."""

    def voice(self, n=200, seed=3):
        t = np.arange(n * B) / SR
        x = sum(np.sin(2 * np.pi * 140 * k * t + k * k) / k for k in range(1, 60)) * (0.5 + 0.5 * np.sin(2 * np.pi * 3 * t))
        return (0.25 * x / np.abs(x).max() + 0.002 * np.random.default_rng(seed).standard_normal(len(t))).astype(np.float32)

    def through(self, w, x, on=lambda i: True):
        got = []
        for i in range(0, len(x) - B + 1, B):
            m, s = w.process(x[i:i + B], on(i // B))
            got.append(np.repeat(m[:, None], 2, 1) if s is None else w.spread(m, s))
        return np.concatenate(got)

    def test_off_by_default_and_then_untouched(self):
        from miclab.wide import Wide
        self.assertIs(dsp.DEFAULTS["wide"], False)
        w, x = Wide(), self.voice(3)
        m, s = w.process(x[:B], False)
        self.assertIsNone(s)
        self.assertTrue(np.array_equal(m, x[:B]))
        self.assertIsNone(w.h)                                                  # nothing was even prepared

    def test_mono_listeners_hear_your_normal_voice(self):
        from miclab.wide import HALF, Wide
        x = self.voice()
        y = self.through(Wide(), x)
        self.assertLess(np.max(np.abs(y.mean(1)[B:] - x[B - HALF:-HALF])), 1e-6)
        self.assertGreater(level(y[:, 0] - y[:, 1]), level(x) - 15)              # and it really is wide
        x = (0.05 * np.random.default_rng(5).standard_normal(200 * B)).astype(np.float32)      # every pitch in it
        y = self.through(Wide(), x)
        f = np.fft.rfftfreq(len(x), 1 / SR)
        for ear in (0, 1):                                                     # one ear alone: nothing missing, nothing sticks out
            a, b = np.abs(np.fft.rfft(y[:, ear])) ** 2, np.abs(np.fft.rfft(x)) ** 2
            for c in 125 * 2 ** (np.arange(20) / 3):
                k = (f > c / 1.122) & (f < c * 1.122)
                self.assertLess(abs(10 * np.log10(a[k].sum() / b[k].sum())), 3.0, "%d Hz" % c)

    def test_no_echo_no_air_after_the_voice(self):
        from miclab.wide import HALF, Wide
        x = self.voice(40)
        x[20 * B:] = 0.0
        self.assertEqual(float(np.abs(self.through(Wide(), x)[20 * B + 2 * HALF:]).max()), 0.0)

    def test_never_louder_than_the_limit(self):
        from miclab.wide import Wide
        top = dsp.undb(dsp.Leveler.CEILING_DB)
        x = np.clip(self.voice() * 12, -top, top)
        self.assertLessEqual(float(np.abs(self.through(Wide(), x)).max()), top + 1e-5)

    def turned(self, x, *how):
        from miclab.wide import Wide
        w = Wide()
        return np.concatenate([w.spread(*w.process(x[i:i + B], True, *how)) for i in range(0, len(x) - B + 1, B)])

    def test_place_width_and_movement(self):
        """However it's set: in mono it's your normal voice, and never louder than the limit."""
        from miclab.wide import HALF
        x = self.voice(600)
        for how in ((0.0, 0.0, "off"), (1.3, 0.0, "off"), (1.0, -1.0, "off"), (1.3, 1.0, "fast"), (1.0, 0.0, "slow"), (1.0, 0.0, None)):
            y = self.turned(x, *how)
            self.assertLess(np.abs(y.mean(1)[B:] - x[B - HALF:-HALF]).max(), 1e-6, how)
            self.assertLessEqual(np.abs(y).max(), dsp.undb(dsp.Leveler.CEILING_DB) + 1e-5, how)
        y = self.turned(x, 0.0, 0.0, "off")
        self.assertEqual(np.abs(y[:, 0] - y[:, 1]).max(), 0.0)                    # width 0: both ears the same
        left, right = self.turned(x, 1.0, -1.0, "off"), self.turned(x, 1.0, 1.0, "off")
        self.assertGreater(level(left[:, 0]) - level(left[:, 1]), 7)             # -1 is left (the first channel), +1 is right
        self.assertGreater(level(right[:, 1]) - level(right[:, 0]), 7)
        y = self.turned(x, 1.0, 0.0, "fast")
        side = [level(y[i:i + 20 * B, 0]) - level(y[i:i + 20 * B, 1]) for i in range(0, 580 * B, 20 * B)]
        self.assertGreater(max(side), 4)                                       # it really goes around
        self.assertLess(min(side), -4)

    def test_moving_the_controls_does_not_click(self):
        from miclab.wide import Wide
        x = (0.2 * np.sin(2 * np.pi * 300 * np.arange(200 * B) / SR)).astype(np.float32)
        w, y = Wide(), []
        for i in range(200):
            how = (1.3, 1.0, "fast") if (i // 10) % 2 else (0.0, -1.0, "off")
            y.append(w.spread(*w.process(x[i * B:(i + 1) * B], True, *how)))
        self.assertLess(np.abs(np.diff(np.concatenate(y), axis=0)).max(), 1.9 * np.abs(np.diff(x)).max())

    def test_odd_values_are_refused(self):
        import miclab.app as A
        self.assertEqual(A.checked("wide_width", 9), 1.3)
        self.assertEqual(A.checked("wide_place", -5), -1)
        self.assertIsNone(A.checked("wide_place", float("nan")))
        self.assertIsNone(A.checked("wide_move", "sideways"))
        self.assertIsNone(A.checked("wide_move", ["fast"]))
        for k in ("wide_width", "wide_place", "wide_move"):
            self.assertIn(k, A.SOUND_KEYS)
            self.assertEqual(A.checked(k, dsp.DEFAULTS[k]), dsp.DEFAULTS[k])

    def test_switching_does_not_click(self):
        from miclab.wide import Wide
        t = np.arange(60 * B) / SR
        x = (0.3 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)
        y = self.through(Wide(), x, on=lambda i: 20 <= i < 40)
        self.assertLess(np.abs(np.diff(y, axis=0)).max(), 1.5 * np.abs(np.diff(x)).max())

    def test_cushion_with_two_sides(self):
        """The same reads as with one channel, sample for sample, and back to one channel when it's over - also through a gap."""
        x, a, b = self.voice(400), audio.Fifo(), audio.Fifo()
        rng, out = np.random.default_rng(1), [[], []]
        for i in range(400):
            blk = x[i * B:(i + 1) * B]
            if not 300 <= i < 310:                                              # a gap in the middle
                a.write(blk)
                b.write(np.stack([blk, blk], 1) if 100 <= i < 350 else blk)
            n = int(rng.integers(500, 525))
            p, q = a.read(n), b.read(n)
            self.assertEqual(q.shape[0], n)
            out[0].append(p)
            out[1].append(q if q.ndim == 1 else q[:, 0])
            if q.ndim == 2:
                self.assertTrue(np.array_equal(q[:, 0], q[:, 1]))
            self.assertEqual(len(a.buf), len(b.buf))
        self.assertGreater(a.underruns, 0)
        self.assertEqual(a.underruns, b.underruns)
        self.assertLess(np.abs(np.concatenate(out[0]) - np.concatenate(out[1])).max(), 1e-6)
        self.assertEqual(b.buf.ndim, 1)

    def test_every_kind_of_device(self):
        f = audio.Fifo()
        x = self.voice(8)
        for i in range(8):
            f.write(np.stack([x[i * B:(i + 1) * B], np.zeros(B, np.float32)], 1))
        cb, two, one = audio.Engine._out_cb(f), np.zeros((B, 2), np.float32), np.zeros((B, 1), np.float32)
        cb(two, B, None, None)
        self.assertGreater(np.abs(two[:, 0]).max(), 0)
        self.assertEqual(np.abs(two[:, 1]).max(), 0)
        cb(one, B, None, None)
        self.assertGreater(np.abs(one).max(), 0)

    def test_live_with_everything_else_on(self):
        """Engine, the PC's sound, 'Hear yourself' and the mute together: the music keeps its own sides, muted is silent."""
        class Pc:
            under = None
            def busy(self): return True
            def mix(self, y, v, talking, muted): return y + np.array([0.05, -0.02], np.float32)
        log, sent, heard = [], [], []
        chain = dsp.Chain(None)
        chain.apply(wide=True, monitor=True, auto_level=False, gate=0.0, silence=False, compressor=0.0, deess=0.0, low_cut=False)
        e = audio.Engine(chain, log.append)
        try:
            e.pc = Pc()
            e.cable_fifo = types.SimpleNamespace(write=lambda y: sent.append(y), underruns=0)
            e.mon_fifo = types.SimpleNamespace(write=lambda y: heard.append(y), underruns=0, buf=np.zeros(0), ending=False)
            x = self.voice(30)
            for i in range(30):
                e.q.put(x[i * B:(i + 1) * B])
            end = time.monotonic() + 10
            while len(heard) < 30 and time.monotonic() < end:
                time.sleep(0.02)
            a, h = np.concatenate(sent), np.concatenate(heard) / 0.8
            self.assertEqual(a.shape, (30 * B, 2))
            self.assertLess(np.abs((a - h) - [0.05, -0.02]).max(), 1e-5)            # you don't hear the PC's sound twice
            self.assertGreater(np.abs(a[:, 0] - a[:, 1]).max(), 0.01)
            chain.apply(mute=True)
            for i in range(20):
                e.q.put(x[i * B:(i + 1) * B])
            while len(heard) < 50 and time.monotonic() < end:
                time.sleep(0.02)
            self.assertEqual(float(np.abs(heard[-1]).max()), 0.0)
            self.assertEqual([m for m in log if "error" in m or "wide" in m], [])
        finally:
            e.close()

    def test_switch_is_in_the_window_and_in_my_sounds(self):
        import miclab.app as A
        self.assertIn("wide", A.SOUND_KEYS)
        self.assertIs(A.checked("wide", True), True)
        js = open(os.path.join(ROOT, "miclab", "ui", "app.js"), encoding="utf-8").read()
        self.assertEqual(js.count('"silence", "wide"]'), 2)
        self.assertIn('"wide_sub"', js[js.index("const AR"):js.index("const EN")])
        self.assertIn('id="wide"', open(os.path.join(ROOT, "miclab", "ui", "index.html"), encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()


class TestPrivateCable(unittest.TestCase):
    """20 Dec: a friend in his Discord live heard him twice - the whole-screen share recorded the voice Mic Lab plays
    into the cable. The cable is opened in WASAPI exclusive mode (past Windows' mixer), the shared way if refused."""

    class FakeSd:
        def __init__(self, refuse_exclusive=False):
            self.refuse, self.opened = refuse_exclusive, []

        class WasapiSettings:
            def __init__(self, exclusive=False, auto_convert=False):
                self.exclusive = exclusive

        def query_hostapis(self, i=None):
            h = [{"name": "Windows WASAPI", "default_input_device": 0, "default_output_device": 1}]
            return h if i is None else h[i]

        def query_devices(self, dev=None):
            d = [{"name": "Microphone (Test)", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0},
                 {"name": "CABLE Input (VB-Audio Virtual Cable)", "hostapi": 0, "max_input_channels": 0,
                  "max_output_channels": 2}]
            return d if dev is None else d[dev]

        def _stream(self, kind, **kw):
            ex = bool(kw.get("extra_settings") and kw["extra_settings"].exclusive)
            if ex and self.refuse:
                raise RuntimeError("Invalid device [PaErrorCode -9996]")
            sd = self
            sd.kw = getattr(sd, "kw", []) + [(kind, kw)]

            class S:
                def start(self_):
                    sd.opened.append((kind, kw["device"], ex, kw["channels"]))

                def stop(self_):
                    pass

                def close(self_):
                    pass
            return S()

        def InputStream(self, **kw):
            return self._stream("in", **kw)

        def OutputStream(self, **kw):
            return self._stream("out", **kw)

    def setUp(self):
        self._ex = audio.EXCLUSIVE_CABLE
        audio.EXCLUSIVE_CABLE = True                                    # (the code path, when turned on)

    def tearDown(self):
        audio.EXCLUSIVE_CABLE = self._ex

    def test_off_by_default(self):
        self.assertFalse(self._ex, "exclusive mode made a robot voice on a real PC")

    def open_both(self, refuse):
        sd = self.FakeSd(refuse)
        logs = []
        e = audio.Engine.__new__(audio.Engine)
        e.streams, e.log = [], logs.append
        e.status = {"private": None}
        e._open(sd, "in", 0, None)
        e._open(sd, "out", 1, None, private=True)
        return sd.opened, e.status["private"], logs

    def test_cable_is_exclusive(self):
        opened, private, logs = self.open_both(refuse=False)
        self.assertEqual(opened, [("in", 0, False, 1), ("out", 1, True, 2)], "the mic shared, the cable exclusive")
        self.assertTrue(private)
        self.assertTrue(any("can't pick up" in m for m in logs))

    def test_refused_exclusive_falls_back_to_shared(self):
        opened, private, logs = self.open_both(refuse=True)
        self.assertEqual(opened[-1], ("out", 1, False, 2))
        self.assertFalse(private)
        self.assertTrue(any("refused" in m for m in logs))


class TestHeadroom(unittest.TestCase):
    """20 Dec: his voice sat on the limiter (crest 8.5 dB, ceiling hit 8 % of the time) - unsteady and clipped after encoding."""

    def test_a_normal_voice_rarely_touches_the_limiter(self):
        rng = np.random.default_rng(3)
        lv = dsp.Leveler()
        hits = total = 0
        for k in range(int(20 * SR / B)):
            t = (np.arange(B) + k * B) / SR
            syll = 0.5 + 0.5 * np.sin(2 * np.pi * 4 * t) ** 2                 # syllables
            x = (0.05 * syll * (np.sin(2 * np.pi * 130 * t) + 0.5 * np.sin(2 * np.pi * 260 * t))
                 * (1 + 3.0 * (rng.random(B) < 0.002))).astype(np.float32)    # a voice with natural peaks
            y = lv.process(x, True, voice=True)
            if k > SR * 3 / B:
                total += 1
                hits += float(np.max(np.abs(y))) > dsp.undb(dsp.Leveler.CEILING_DB) * 0.97
        self.assertLess(hits / total, 0.03, "the limiter only for the odd peak")
        self.assertLessEqual(dsp.Leveler.CEILING_DB, -2.0)


class TestCleanClockSync(unittest.TestCase):
    """20 Dec (a weird sound in his headphones after v1.0.3): keeping the clocks together threw away a fraction of a
    sample every block and drew straight lines between samples - a rasp on high sounds (-26 dB at 8 kHz)."""

    def check(self, hz, faster):
        from miclab import audio
        f = audio.Fifo(target_blocks=3)
        t, out = 0, []
        for k in range(1500):
            f.write((0.5 * np.sin(2 * np.pi * hz * (np.arange(B) + t) / SR)).astype(np.float32))
            t += B
            if k % 300 == 0:
                if faster:
                    f.write((0.5 * np.sin(2 * np.pi * hz * (np.arange(B) + t) / SR)).astype(np.float32))
                    t += B
                else:
                    continue
            out.append(f.read(B))
        y = np.concatenate(out)[SR * 3:]
        Y = np.abs(np.fft.rfft(y * np.hanning(len(y))))
        fr = np.fft.rfftfreq(len(y), 1 / SR)
        band = (fr > hz - 60) & (fr < hz + 60)
        noise = 20 * np.log10(np.sqrt((Y[~band] ** 2).sum()) / np.sqrt((Y[band] ** 2).sum()))
        self.assertLess(noise, -70, "%d Hz: %.1f dB of noise from the clock sync" % (hz, noise))
        self.assertEqual(f.underruns, 0)

    def test_high_sounds_stay_clean(self):
        for hz in (3000, 8000, 14000):
            for faster in (True, False):
                self.check(hz, faster)



class TestDeviceHiccups(unittest.TestCase):
    """21 Dec (his Recording 11: 7 holes of 5-8 ms in 21 s with the Mic Lab's own buffer full): the devices' buffers ran
    dry because a callback came late. Outputs keep 30 ms in hand, Python's lock changes hands every 1 ms, and late
    callbacks are counted."""

    def test_outputs_keep_time_in_hand(self):
        from miclab import audio
        sd = TestPrivateCable.FakeSd(True)
        e = audio.Engine.__new__(audio.Engine)
        e.streams, e.log, e.status = [], (lambda m: None), {"private": None}
        e._open(sd, "out", 1, None, private=True)
        outs = [kw for k, kw in sd.kw if k == "out"]
        self.assertEqual(outs[-1]["latency"], audio.OUT_LATENCY)
        self.assertGreaterEqual(audio.OUT_LATENCY, 0.02)

    def test_python_hands_over_quickly(self):
        import sys
        from miclab import audio, dsp
        old = sys.getswitchinterval()
        try:
            e = audio.Engine(dsp.Chain() if hasattr(dsp, "Chain") else None, log=lambda m: None)
            self.assertLessEqual(sys.getswitchinterval(), 0.001 + 1e-9)
            e._stop = True
        finally:
            sys.setswitchinterval(old)

    def test_late_callbacks_are_counted(self):
        from miclab import audio
        import types
        f = audio.Fifo()
        seen = {"calls": 0, "sizes": set(), "under": 0}
        cb = audio.Engine._out_cb(f, seen)
        out = np.zeros((B, 1), np.float32)
        for k in range(3000):
            cb(out, B, None, types.SimpleNamespace(output_underflow=(k % 1000 == 0)))
        self.assertEqual(seen["late"], 3, "counted all the time, not only in the first 2000 calls")
        e = audio.Engine.__new__(audio.Engine)
        e.status = {}
        e.last_in, e.q = 0.0, __import__("queue").Queue(maxsize=32)
        e._in_cb(np.zeros((B, 1), np.float32), B, None, types.SimpleNamespace(input_overflow=True))
        self.assertEqual(e.status["mic_late"], 1)



class TestSetupKeepsGoing(unittest.TestCase):
    """21 Dec: a friend's Setup stopped at "Uninstaller and shortcuts" with "Attempted to perform an unauthorized
    operation" (Windows / an antivirus refused a registry write). The extras there are never fatal now."""

    def test_extras_never_stop_setup(self):
        cs = open(os.path.join(ROOT, "installer", "Setup.cs"), encoding="utf-8").read()
        part = cs[cs.index('Step("Uninstaller and shortcuts"'):cs.index('Step("Checking everything works"')]
        for what in ("File.Copy(me, un, true)", "CreateSubKey(Info.UninstallKey)", "CreateSubKey(Info.RunKey)"):
            i = part.index(what)
            self.assertGreater(part.rfind("try", 0, i), part.rfind("}", 0, part.rfind("try", 0, i)) - 1, what)
            self.assertIn("catch (Exception e)", part[i:i + 1400], what + " has its own catch")



class TestKernelCable(unittest.TestCase):
    """21 Dec, Option C: kernel streaming (WDM-KS) straight into VB-CABLE's driver, past the mixer screen shares record."""

    class Sd(TestPrivateCable.FakeSd):
        def __init__(self, ks_ok=True):
            super().__init__(False)
            self.ks_ok = ks_ok

        def query_hostapis(self, i=None):
            h = [{"name": "Windows WASAPI"}, {"name": "Windows WDM-KS"}]
            return h if i is None else h[i]

        def query_devices(self, dev=None):
            d = [{"name": "Microphone (Test)", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0},
                 {"name": "CABLE Input (VB-Audio Virtual Cable)", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2},
                 {"name": "Output (Voicemeeter Point 1)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2},
                 {"name": "Output (VB-Audio Point)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2}]
            return d if dev is None else d[dev]

        def _stream(self, kind, **kw):
            if kw["device"] == 3 and not self.ks_ok:
                raise RuntimeError("Unanticipated host error [PaErrorCode -9999]")
            return super()._stream(kind, **kw)

    def run_open(self, ks_ok):
        from miclab import audio
        old = audio.KS_CABLE
        audio.KS_CABLE = True
        try:
            sd = self.Sd(ks_ok)
            logs = []
            e = audio.Engine.__new__(audio.Engine)
            e.streams, e.log, e.status = [], logs.append, {"private": None}
            e._open(sd, "out", 1, None, private=True)
            return sd.opened, e.status["private"], logs
        finally:
            audio.KS_CABLE = old

    def test_kernel_twin_used(self):
        opened, private, logs = self.run_open(True)
        self.assertEqual(opened, [("out", 3, False, 2)], "VB-CABLE's kernel pin (VB-Audio Point), never Voicemeeter's")
        self.assertTrue(private)
        self.assertTrue(any("kernel mode" in m for m in logs))

    def test_refused_falls_back(self):
        opened, private, logs = self.run_open(False)
        self.assertEqual(opened[-1], ("out", 1, False, 2), "the normal way when the driver refuses")
        self.assertFalse(private)
        self.assertTrue(any("kernel streaming refused" in m for m in logs))

    def test_on_by_default(self):
        from miclab import audio
        self.assertTrue(audio.KS_CABLE, "tested on his PC: clean voice, heard once in a whole-screen share")
        self.assertFalse(audio.EXCLUSIVE_CABLE, "exclusive mode chopped the voice twice")

    def check(self, arrives):
        from miclab import audio
        import types
        logs, restarted = [], []
        e = audio.Engine(types.SimpleNamespace(cleaner=None, s={}), log=logs.append)
        e.status["running"] = True
        e.start = lambda *a: restarted.append(a)
        seen = e.cable_seen = {"check": True, "sent": 0}

        class Sd:
            def InputStream(self_, callback=None, **kw):
                class S:
                    def start(s2):
                        def feed():
                            for _ in range(60):
                                seen["sent"] += 1
                                callback(np.full((B, 1), 0.05 if arrives else 0.0, np.float32), B, None, None)
                                time.sleep(0.002)
                        threading.Thread(target=feed, daemon=True).start()

                    def stop(s2):
                        pass

                    def close(s2):
                        pass
                return S()
        e._open_check = lambda sd, dev, cb: self.opened(e, sd, cb)
        e._check_kernel(Sd(), {"id": 5, "name": "CABLE Output (VB-Audio Virtual Cable)"}, seen, need=40, wait=5)
        time.sleep(0.1)
        return e, logs, restarted

    @staticmethod
    def opened(e, sd, cb):
        st = sd.InputStream(callback=cb)
        st.start()
        e.check_stream = st
        return st

    def test_voice_arrives(self):
        e, logs, restarted = self.check(True)
        self.assertTrue(any("checked" in m for m in logs))
        self.assertIs(e.status["arrives"], True)
        self.assertEqual(restarted, [])

    def test_silence_only_warns(self):
        """30 Dec ("leave it working the way it is"): the check never switches the way to the cable, the window warns."""
        e, logs, restarted = self.check(False)
        self.assertIs(e.status["arrives"], False, "the window says that others may not hear you")
        self.assertEqual(restarted, [])


class TestKnownIssues(unittest.TestCase):
    """21 Dec: problems people know from other voice apps (NVIDIA Broadcast, Krisp, Voicemeeter), checked one by one."""

    def test_a_dead_virtual_mic_is_noticed(self):
        """After sleep / a driver reset the virtual mic's side can stop while the mic still works: Discord hears nothing.
        The watchdog must see it (it used to look at the mic only)."""
        from miclab import audio
        e = audio.Engine.__new__(audio.Engine)
        now = time.monotonic()
        e.status = {"running": True, "cable": "CABLE Input"}
        e.started_at, e.last_in = now - 60, now
        e.cable_seen = {"t": now - 5}
        self.assertFalse(e.healthy(), "the virtual mic stopped asking for sound 5 s ago")
        e.cable_seen = {"t": now - 0.01}
        self.assertTrue(e.healthy())
        e.status["cable"] = ""                                  # no virtual mic open: only the mic counts
        e.cable_seen = {"t": now - 50}
        self.assertTrue(e.healthy())
        f = audio.Fifo()
        seen = {"calls": 0, "sizes": set(), "under": 0}
        audio.Engine._out_cb(f, seen)(np.zeros((B, 1), np.float32), B, None, None)
        self.assertLess(time.monotonic() - seen["t"], 1.0, "every call from the device is noted")

    def test_bluetooth_handsfree_mic_is_never_picked_for_you(self):
        """A Bluetooth headset's mic in use = the headset in call mode (radio-quality sound in every app), for as long
        as the Mic Lab runs. Never chosen automatically while there's another mic; chosen on purpose -> a warning."""
        from miclab import audio
        self.assertTrue(audio.is_handsfree("Headset (WH-1000XM4 Hands-Free AG Audio)"))
        self.assertTrue(audio.is_handsfree("Microphone (Arctis 9 Hands-Free)"))
        self.assertFalse(audio.is_handsfree("Microphone (Realtek(R) Audio)"))
        devs = {"inputs": [{"id": 0, "name": "Headset (WH-1000XM4 Hands-Free AG Audio)"},
                           {"id": 1, "name": "Microphone (Realtek(R) Audio)"}],
                "outputs": [{"id": 2, "name": "Speakers (Realtek(R) Audio)"}], "default_in": 0, "default_out": 2}
        opened = []

        class E(audio.Engine):
            def _open(self, sd, kind, dev, cb, private=False):
                opened.append((kind, dev))
                return devs["inputs"][dev]["name"] if kind == "in" else "x"
        old = audio.list_devices
        audio.list_devices = lambda rescan=False: devs
        try:
            e = E(types.SimpleNamespace(cleaner=None, s={}), log=lambda m: None)
            e.start()
            self.assertEqual(opened[0], ("in", 1), "Windows' default is a hands-free mic: the other mic is used")
            self.assertFalse(e.status["handsfree"])
            opened.clear()
            e.start("Headset (WH-1000XM4 Hands-Free AG Audio)")
            self.assertEqual(opened[0], ("in", 0), "chosen on purpose: respected")
            self.assertTrue(e.status["handsfree"], "...and the window warns")
            devs["inputs"] = devs["inputs"][:1]                     # it's the only mic: use it
            opened.clear()
            e.start()
            self.assertEqual(opened[0], ("in", 0))
        finally:
            audio.list_devices = old
        ui = open(os.path.join(ROOT, "miclab", "ui", "index.html"), encoding="utf-8").read()
        js = open(os.path.join(ROOT, "miclab", "ui", "app.js"), encoding="utf-8").read()
        self.assertIn('id="btmic"', ui)
        self.assertIn('"bt_txt"', js)

    def test_power_throttling_off_is_safe(self):
        """Windows 11 slows programs in the tray (EcoQoS) - Voicemeeter's known crackles. Opting out must never crash."""
        from miclab import audio
        self.assertIn(audio.no_power_throttling(lambda m: None), (True, False))
        src = open(os.path.join(ROOT, "miclab", "app.py"), encoding="utf-8").read()
        self.assertIn("no_power_throttling(log)", src)

    def test_guide_says_turn_off_discords_own_processing(self):
        for g in ("GUIDE.md", "GUIDE.ar.md"):
            t = open(os.path.join(ROOT, g), encoding="utf-8").read()
            self.assertIn("Echo Cancellation", t)
            self.assertIn("Automatic Gain Control", t)


class TestStability(unittest.TestCase):
    """22 Dec soak test findings, kept as tests."""

    def test_bad_samples_from_a_driver_dont_break_the_mic(self):
        c = dsp.Chain(MODEL)
        v = fake.voice_and_noise(4, seed=2)
        bad = v.copy()
        bad[SR:SR + 2000:7] = np.nan
        bad[SR + 3000] = np.inf
        y = run(c, bad)
        self.assertTrue(np.all(np.isfinite(y)), "nothing but numbers goes out")
        self.assertGreater(level(y[SR * 3:][np.abs(y[SR * 3:]) > 1e-3]), -40, "the voice is back right after")

    def test_a_new_quieter_mic_is_heard_right_away(self):
        from miclab import audio
        c = dsp.Chain(MODEL)
        run(c, fake.voice_and_noise(6, seed=3) * 0.9)                # a loud mic first
        c.new_mic()                                                    # Engine.start() calls this when the mic changes
        y = run(c, fake.voice_and_noise(6, seed=4) * 0.03)            # 30 dB quieter
        self.assertGreater(level(y[SR * 3:]), -45, "the quieter mic comes through within a few seconds (was total silence)")
        src = open(os.path.join(ROOT, "miclab", "audio.py"), encoding="utf-8").read()
        self.assertIn("self.chain.new_mic()", src)


class TestFromTheLog(unittest.TestCase):
    """22 Dec, his log after installing the smart gate."""

    def test_mic_gone_for_a_moment_is_not_a_crash(self):
        """00:01: the QuadCast vanished for a moment, Windows had no default mic (-1), and the reconnect crashed twice
        (10 s of no voice each time). Now it's simply 'no mic' and the watchdog looks again 2 s later."""
        from miclab import audio
        devs = {"inputs": [{"id": 4, "name": "CABLE Output (VB-Audio Virtual Cable)"}], "outputs": [], "default_in": -1, "default_out": -1}
        old = audio.list_devices
        audio.list_devices = lambda rescan=False: devs
        try:
            e = audio.Engine(types.SimpleNamespace(cleaner=None, s={}), log=lambda m: None)
            st = e.start()
            self.assertEqual(st["error"], "no_mic")
        finally:
            audio.list_devices = old

    def test_quit_always_leaves(self):
        src = open(os.path.join(ROOT, "miclab", "app.py"), encoding="utf-8").read()
        self.assertIn("done.wait(3.0)", src)
        self.assertIn("os._exit(0)", src)
        q = src[src.index("app.run_tray(show_window"):]
        self.assertLess(q.index("srv.shutdown()"), q.index("app.shutdown()"), "stop answering before closing devices")
        self.assertLess(q.index("os.remove(PORT_FILE)"), q.index("app.shutdown()"))

    def test_power_call_uses_full_size_handles(self):
        src = open(os.path.join(ROOT, "miclab", "audio.py"), encoding="utf-8").read()
        self.assertIn("GetCurrentProcess.restype = wintypes.HANDLE", src)


class TestUpdateCheck(unittest.TestCase):
    """22 Dec: tell people about new versions on GitHub - lightly."""

    def setUp(self):
        from miclab import app as A
        self.A = A
        self.tmp = os.path.join(HERE, "_upd_tmp.json")
        self.old_file, A.UPDATE_FILE = A.UPDATE_FILE, self.tmp

    def tearDown(self):
        self.A.UPDATE_FILE = self.old_file
        if os.path.exists(self.tmp):
            os.remove(self.tmp)

    def fake_github(self, tag, url=None):
        import io
        A = self.A
        body = json.dumps({"tag_name": tag, "html_url": url or "https://github.com/%s/releases/tag/%s" % (A.REPO, tag)}).encode()
        calls = []

        class R(io.BytesIO):
            def __enter__(s): return s
            def __exit__(s, *a): return False

        def urlopen(rq, timeout=None):
            calls.append((rq.full_url, timeout))
            return R(body)
        return urlopen, calls

    def test_newer_version_shows_and_later_hides_it(self):
        import urllib.request
        A = self.A
        u = A.Updates(threading.Event())
        old = urllib.request.urlopen
        urllib.request.urlopen, calls = self.fake_github("v9.9.9")
        try:
            u.check_now()
        finally:
            urllib.request.urlopen = old
        self.assertEqual(calls[0][0], "https://api.github.com/repos/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/releases/latest")
        self.assertLessEqual(calls[0][1], 10)
        st = u.state()
        self.assertEqual((st["available"], st["version"], st["on"], st["auto"], st["can"]), (True, "9.9.9", True, False, False))
        self.assertTrue(A.Updates(threading.Event()).state()["available"], "remembered across restarts")
        u.set({"later": True})
        self.assertFalse(u.state()["available"], "'Later' hides this version")
        u.info["latest"] = "10.0.0"
        self.assertTrue(u.state()["available"], "...but not the next one")
        u.set({"on": False})
        self.assertFalse(u.state()["available"])
        self.assertFalse(u.state()["on"])

    def test_same_or_older_version_says_nothing(self):
        A = self.A
        u = A.Updates(threading.Event())
        for v in (A.VERSION, "1.0.0", "0.9"):
            u.info = {"latest": v}
            self.assertFalse(u.state()["available"], v)
        self.assertGreater(A._ver("1.0.10"), A._ver("1.0.9"), "numbers, not text")

    def test_strange_answers_are_ignored(self):
        import urllib.request
        A = self.A
        u = A.Updates(threading.Event())
        old = urllib.request.urlopen
        for tag, url in (("v9.9.9", "https://evil.example/x"), ("latest", None)):
            urllib.request.urlopen, _ = self.fake_github(tag, url)
            try:
                with self.assertRaises(ValueError):
                    u.check_now()
            finally:
                urllib.request.urlopen = old
        self.assertFalse(u.state()["available"])

    def test_at_most_once_a_day_and_never_at_startup(self):
        A = self.A
        src = open(os.path.join(ROOT, "miclab", "app.py"), encoding="utf-8").read()
        self.assertIn("wait = 60.0", src)
        self.assertEqual(A.Updates.DAY, 24 * 3600)
        ev = threading.Event()
        u = A.Updates(ev)
        u.info = {"checked": time.time(), "latest": "1.0.0"}
        called = []
        u.check_now = lambda: called.append(1)
        ev.set()                                           # quitting: the thread ends at once
        u.run()
        self.assertEqual(called, [])

    def test_window_has_the_banner_in_both_languages(self):
        ui = open(os.path.join(ROOT, "miclab", "ui", "index.html"), encoding="utf-8").read()
        js = open(os.path.join(ROOT, "miclab", "ui", "app.js"), encoding="utf-8").read()
        for k in ('id="upd"', 'id="upd_get"', 'id="upd_later"', 'id="updates_on"'):
            self.assertIn(k, ui)
        for k in ('"upd_title"', '"upd_get"', '"upd_later"', '"updates_on"'):
            self.assertIn(k, js)


class TestSelfUpdate(unittest.TestCase):
    """30 Dec (a user's wish): it can install a new version by itself - as an option, and never in the middle of something."""

    def setUp(self):
        import hashlib, tempfile, zipfile
        from miclab import app as A, updater
        sys.path.insert(0, os.path.join(ROOT, "installer"))
        import make_zip
        self.A, self.U = A, updater
        self.d = tempfile.mkdtemp()
        self.old = A.UPDATE_FILE, A.UPDATE_DIR, updater._open, A.popen_outside, updater.build
        A.UPDATE_FILE, A.UPDATE_DIR = os.path.join(self.d, "update.json"), os.path.join(self.d, "update")
        src = make_zip.build(self.d)
        self.zip = os.path.join(self.d, "new.zip")
        with zipfile.ZipFile(src) as a, zipfile.ZipFile(self.zip, "w", zipfile.ZIP_DEFLATED) as b:
            for n in a.namelist():
                raw = a.read(n)
                b.writestr(n, raw.replace(b'VERSION = "%s"' % A.VERSION.encode(), b'VERSION = "9.9.9"') if n.endswith("miclab/app.py") else raw)
        with open(self.zip, "rb") as f:
            self.raw = f.read()
        self.sha = hashlib.sha256(self.raw).hexdigest()
        self.asked, self.started = [], []

        def fake(url, agent):
            import io
            self.asked.append(url)
            return io.BytesIO(self.raw)
        updater._open = fake
        A.popen_outside = lambda args, **k: self.started.append(args)
        updater.build = lambda new: os.path.join(new, "Setup.exe")

    def tearDown(self):
        self.A.UPDATE_FILE, self.A.UPDATE_DIR, self.U._open, self.A.popen_outside, self.U.build = self.old
        shutil.rmtree(self.d, ignore_errors=True)

    def release(self, **k):
        a = {"name": self.U.ZIP, "size": len(self.raw), "digest": "sha256:" + self.sha,
             "browser_download_url": "https://github.com/%s/releases/download/v9.9.9/%s" % (self.A.REPO, self.U.ZIP)}
        a.update(k)
        return {"assets": [a]}

    def ups(self, **k):
        u = self.A.Updates(threading.Event())
        u.info = dict({"latest": "9.9.9", "file": self.U.asset(self.release(), self.A.REPO), "checked": time.time()}, **k)
        return u

    def test_only_our_own_file_with_a_fingerprint(self):
        R = self.A.REPO
        self.assertEqual(self.U.asset(self.release(), R)["sha"], self.sha)
        for bad in ({"browser_download_url": "https://evil.example/" + self.U.ZIP}, {"digest": None}, {"digest": "sha256:12"}, {"size": 0},
                    {"size": 1 << 30}, {"name": "other.zip"}, {"browser_download_url": "http://github.com/%s/releases/download/v9/x.zip" % R}):
            self.assertIsNone(self.U.asset(self.release(**bad), R), bad)
        self.assertIsNone(self.U.asset({}, R))

    def test_a_damaged_download_is_thrown_away(self):
        u = self.ups()
        for raw in (self.raw[:-1], self.raw[:-1] + b"x", self.raw + b"more"):
            good, self.raw = self.raw, raw
            with self.assertRaises(ValueError):
                u.get()
            self.raw = good
            self.assertFalse(u.ready())
        u.get()
        self.assertTrue(u.ready())
        n = len(self.asked)
        u.get()
        self.assertEqual(len(self.asked), n, "it's here already: not downloaded again")

    def test_strange_zips_are_refused(self):
        import zipfile
        F = self.U.FOLDER
        for name in ("../evil.txt", F + "/../../evil.txt", "other/x.txt", "C:/evil.txt", F + "/a:b"):
            p = os.path.join(self.d, "bad.zip")
            with zipfile.ZipFile(p, "w") as z:
                z.writestr(name, "x")
            with self.assertRaises(ValueError, msg=name):
                self.U.unpack(p, os.path.join(self.d, "out"), "9.9.9")
        self.assertFalse(os.path.exists(os.path.join(self.d, "evil.txt")))
        with self.assertRaises(ValueError, msg="another version inside than promised"):
            self.U.unpack(self.zip, os.path.join(self.d, "out"), "9.9.8")

    def test_by_itself_only_when_switched_on_and_only_at_a_start(self):
        u = self.ups()
        u.get()
        self.assertFalse(u.at_start(True), "off: nothing happens by itself")
        u = self.ups(auto=True)
        self.assertTrue(u.at_start(False))
        self.assertEqual(self.started[0][1:], ["/update", self.A.ROOT, "quiet"])
        self.assertFalse(self.A.Updates(threading.Event()).at_start(False), "tried once: never again by itself, never in circles")
        self.assertEqual(len(self.started), 1)
        for k in ({"skip": "9.9.9"}, {"off": True}, {"latest": self.A.VERSION}):
            self.assertFalse(self.ups(auto=True, **k).at_start(True), k)

    def test_a_broken_update_never_stops_the_start(self):
        u = self.ups(auto=True)
        u.get()

        def boom(new):
            raise ValueError("no compiler")
        self.U.build = boom
        self.assertFalse(u.at_start(True), "then your version simply starts")
        self.assertEqual(u.state()["step"], "failed")

    def test_update_now(self):
        u = self.ups()
        left = []
        u.leave = lambda: left.append(1)
        u.now()
        for _ in range(100):
            if left or u.step == "failed":
                break
            time.sleep(0.05)
        self.assertEqual((u.step, len(left)), ("go", 1))
        self.assertEqual(self.started[0][3], "show")
        u.now()
        self.assertEqual(len(self.started), 1, "a second click doesn't start a second one")

    def test_what_happened_is_said_once(self):
        u = self.ups()
        self.assertIsNone(u.finished())
        os.makedirs(self.A.UPDATE_DIR, exist_ok=True)
        with open(os.path.join(self.A.UPDATE_DIR, "result.txt"), "w") as f:
            f.write("ok|%s|" % self.A.VERSION)
        self.assertEqual(u.finished(), (True, self.A.VERSION))
        self.assertIsNone(u.finished())
        with open(os.path.join(self.A.UPDATE_DIR, "result.txt"), "w") as f:
            f.write("failed|9.9.9|a | b")
        self.assertEqual(u.finished(), (False, "9.9.9"))

    def test_the_switches(self):
        u = self.ups()
        u.set({"auto": True})
        self.assertTrue(u.state()["auto"])
        u.set({"on": False})
        self.assertFalse(u.state()["auto"], "no checking: nothing automatic either")
        u.set({"auto": True})
        self.assertTrue(u.state()["on"])
        u.info["checked"] = "nonsense"                       # a damaged file must not stop the checks
        u.check_now = lambda: u.quit_event.set()
        waits = iter([False, True])
        u.quit_event = types.SimpleNamespace(wait=lambda s: next(waits), set=lambda: None)
        u.info.pop("auto")
        u.run()

    def test_setup_can_update_and_go_back(self):
        cs = open(os.path.join(ROOT, "installer", "Setup.cs"), encoding="utf-8").read()
        for k in ('"/update"', "Backup(py);", "UpdateDone(false, e.Message)", 'result.txt', "FreeLibrary", "IShellLinkW"):
            self.assertIn(k, cs)
        self.assertNotIn("SetProcessDPIAware();", cs, "its sizes are fixed: Windows has to enlarge it")
        bat = open(os.path.join(ROOT, "Setup.bat"), encoding="ascii").read()
        for r in self.U.REFS:
            self.assertIn("/r:" + r, bat, "built the same way as Setup.bat does")

    @unittest.skipUnless(sys.platform == "win32", "needs Windows' own compiler")
    def test_setup_builds(self):
        self.U.build = self.old[4]
        u = self.ups()
        u.get()
        exe = self.U.build(self.U.unpack(u.zip(), os.path.join(self.d, "new"), "9.9.9"))
        self.assertGreater(os.path.getsize(exe), 50000)


class TestPcSound(unittest.TestCase):
    """30 Dec (a user's wish): share what the PC plays, under your voice."""

    def test_calls_and_the_mic_lab_are_never_shared(self):
        from miclab import pcsound as P
        procs = {1: (0, "explorer.exe"), 10: (1, "Discord.exe"), 11: (1, "chrome.exe"), 12: (1, "ms-teams.exe"), 13: (12, "msedgewebview2.exe"),
                 14: (1, "Spotify.exe"), 15: (1, "pythonw.exe"), 16: (1, "obs64.exe"), 17: (13, "msedgewebview2.exe"), 18: (1, "game.exe"),
                 19: (1, "ShinyCord-Lite.exe"), 20: (1, "MicLab.exe"), 21: (20, "pythonw.exe"), 22: (1, "legcord.exe"), 23: (1, "Recorder.exe")}
        take, names = P.wanted([10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 99], procs, {15}, ["Game"])
        self.assertEqual(take, {11: "Chrome", 14: "Spotify", 23: "Recorder"}, "no Discord (nor its cousins), no Teams (also not behind its web view), not itself")
        self.assertEqual(names, ["Chrome", "Game", "Recorder", "Spotify"], "switched off by you: still in the list")

    def run_mix(self, m, voice=None, talking=False, volume=0.6):
        from miclab import pcsound as P
        u, out = P.Under(), []
        for i in range(0, len(m) - B + 1, B):
            y = np.zeros(B, np.float32) if voice is None else voice[i:i + B]
            out.append(u.process(y, m[i:i + B], volume, talking, False))
        return np.concatenate(out), u

    def test_never_loud_and_your_voice_stays_as_it_is(self):
        rng = np.random.default_rng(0)
        loud = (rng.standard_normal(SR * 6) * 0.3).clip(-1, 1).astype(np.float32)
        y, _ = self.run_mix(loud, volume=1.0)
        self.assertLess(level(y[SR * 2:]), dsp.Leveler.TARGET_DB + 1, "the loudest song, the slider all the way up: still not louder than a voice")
        quiet = loud * 0.02
        a, _ = self.run_mix(quiet, volume=1.0)
        self.assertAlmostEqual(level(a[SR * 3:]), level(quiet[SR * 3:]), delta=0.5, msg="quiet things aren't pulled up")
        bang = np.concatenate([quiet[:SR * 2], loud[:SR]])
        b, _ = self.run_mix(bang, volume=1.0)
        self.assertLess(max(level(b[i:i + 2400]) for i in range(SR, len(b) - 2400, 2400)), dsp.Leveler.TARGET_DB + 11)
        voice = (0.7 * np.sin(np.arange(SR * 6) / 20)).astype(np.float32)
        mix, _ = self.run_mix(loud, voice, True, 1.0)
        self.assertLessEqual(float(np.max(np.abs(mix))), dsp.undb(dsp.Leveler.CEILING_DB) + 1e-4)
        rest = mix[SR * 2:] - voice[SR * 2:len(mix)]
        self.assertLess(level(rest), level(voice) - 10, "well under your voice while you talk")

    def test_mute_silences_it_too_and_off_is_off(self):
        from miclab import pcsound as P
        pc = P.PcSound(log=lambda *a: None)
        self.assertFalse(pc.busy(), "costs nothing until it's switched on")
        fifo = audio.Fifo(4)
        tone = (0.2 * np.sin(np.arange(SR * 2) / 10)).astype(np.float32)
        src = types.SimpleNamespace(fifo=fifo, stop=False)
        pc.on, pc.sources = True, {1: src}
        z, out = np.zeros(B, np.float32), []
        for i in range(0, SR, B):
            fifo.write(tone[i:i + B])
            y = pc.mix(z, 0.6, False, i > SR // 2)
            out.append(y if y.ndim == 2 else np.stack([y, y], 1))                # (nothing playing: one channel)
        y = np.concatenate(out)
        self.assertGreater(level(y[SR // 4:SR // 2]), -45)
        self.assertEqual(float(np.max(np.abs(y[int(SR * 0.7):]))), 0.0, "muted means nothing at all goes out")
        pc.on = False
        pc.mix(z, 0.6, False, False)
        self.assertTrue(src.stop and not pc.busy())

    def test_off_after_every_start(self):
        src = open(os.path.join(ROOT, "miclab", "app.py"), encoding="utf-8").read()
        self.assertNotIn('"pc_on"', src, "never saved: nobody should find out later that their videos went out")
        ui = open(os.path.join(ROOT, "miclab", "ui", "index.html"), encoding="utf-8").read()
        card = ui[ui.index('id="pcon"') - 40:ui.index('id="pcon"') + 80]
        self.assertNotIn("adv", card, "the reminder that it's on shows in the simple view too")


class TestAudit(unittest.TestCase):
    """30 Dec: what the big check before 2.0 found."""

    @staticmethod
    def talk(sec, seed=3, amp=0.12):
        return (fake.speechlike(sec, seed=seed) * amp).astype(np.float32)

    def test_first_words_after_a_long_quiet_start(self):
        """Started with Windows, first words a minute later: the boost had climbed 25 dB, the first word came out far too loud,
        and that was then taken for how loud you are - you stayed 10 dB too quiet for minutes."""
        rng = np.random.default_rng(1)
        room = (rng.standard_normal(SR * 34) * 10 ** (-66 / 20)).astype(np.float32)
        v = self.talk(12)
        out = {}
        for wait in (0, 20):
            c = dsp.Chain(MODEL)
            x = np.concatenate([np.zeros(SR * wait, np.float32), v])
            y = run(c, x + room[:len(x)])[SR * wait:]
            r = np.sqrt(np.mean(y[:len(y) // B * B].reshape(-1, B) ** 2, axis=1))
            out[wait] = [20 * np.log10(np.sqrt(np.mean(np.sort(r[int(a * 93.75):int(b * 93.75)])[-60:] ** 2)) + 1e-9) for a, b in ((0.5, 4), (6, 12))]
            self.assertLess(abs(c.talk_db - dsp.db(np.sqrt(np.mean(v[SR:SR * 11] ** 2))) - 4), 9, "knows how loud you are")
        self.assertAlmostEqual(out[0][1], out[20][1], delta=2.0, msg="%s" % out)
        self.assertGreater(out[20][0], out[20][1] - 6, "the first words are there, not 10 dB down: %s" % out)

    def test_a_long_silence_is_not_forgetting(self):
        lv = dsp.TalkLevel(-50.0)
        for _ in range(int(12 * SR / B)):
            lv.feed(-25.0, True)
        for _ in range(int(300 * SR / B)):
            lv.feed(-65.0, False)
        self.assertGreater(lv.steady(), -33.0)

    def test_bad_output_starts_the_filters_over(self):
        c = dsp.Chain(MODEL)
        run(c, self.talk(2))
        c.level.gain_db = float("nan")
        y = np.concatenate([c.process(b) for b in np.split(self.talk(2)[:B * 180], 180)])
        self.assertTrue(np.isfinite(y).all())
        self.assertGreater(level(y[-SR:]), -60, "and your voice is back")

    def test_a_cable_that_did_not_open_is_tried_again(self):
        e = audio.Engine.__new__(audio.Engine)
        e.status = {"running": True, "cable": "", "instead_of": ""}
        e.chain, e.mon_lost = types.SimpleNamespace(s={}), ""
        e.mic_back, e.mon_back, e.cable_back = audio.Comeback("Capture"), audio.Comeback("Render"), audio.Comeback("Render")
        old, audio.connected = audio.connected, lambda kind: {"cable input (vb-audio virtual cable)", "speakers (x)"}
        try:
            self.assertEqual([e.back(), e.back(), e.back(), e.back()], ["", "virtual mic", "", ""], "tried again, but not in circles")
            e.status["cable"] = "CABLE Input"
            self.assertEqual(e.back(), "")
        finally:
            audio.connected = old

    def test_port_file_that_cannot_be_written(self):
        from miclab import app as A
        old = A.PORT_FILE, A.PORT
        A.PORT_FILE, A.PORT = os.path.join(HERE, "no", "such", "folder", "port.txt"), 18990
        try:
            srv, port = A.make_server(types.SimpleNamespace())
            srv.server_close()
            self.assertEqual(port, 18990)
        finally:
            A.PORT_FILE, A.PORT = old

    def test_names_with_emoji_and_silly_numbers(self):
        from miclab import app as A
        self.assertTrue(A.sound_name("Dev \U0001F468\u200D\U0001F4BB"))
        self.assertEqual(A.sound_name("\u200f\u0628\u062b"), "\u0628\u062b")
        self.assertEqual(A.sound_name("\u200f "), "")
        self.assertIsNone(A.checked("bass", 10 ** 400))
        self.assertIsNone(A.checked("pc_skip", "x"))
        self.assertEqual(A.checked("pc_skip", ["Chrome", 5]), ["Chrome"])

    def test_window_says_what_is_wrong(self):
        ui = open(os.path.join(ROOT, "miclab", "ui", "index.html"), encoding="utf-8").read()
        for k in ("noreach", "keybad"):
            self.assertIn('<section id="%s" class="card warn hidden">' % k, ui, "in both views")
        js = open(os.path.join(ROOT, "miclab", "ui", "app.js"), encoding="utf-8").read()
        self.assertIn('e.code === "KeyM"', js, "Ctrl+M on an Arabic keyboard")

    def test_typing_before_you_talk(self):
        """A quiet mic and loud keys: the typing was taken for your voice, so you came out 10 dB too quiet and full of holes."""
        rng = np.random.default_rng(4)
        v = self.talk(8, amp=0.012)
        keys = (rng.standard_normal(SR * 20) * 1e-4).astype(np.float32)
        for i in range(SR // 2, len(keys) - 2000, SR // 6):
            keys[i:i + 700] += (rng.standard_normal(700) * 0.05 * np.exp(-np.arange(700) / 120)).astype(np.float32)
        out = [level(run(dsp.Chain(MODEL), np.concatenate([before, v]))[-SR * 5:]) for before in (keys[:0], keys)]
        self.assertAlmostEqual(out[0], out[1], delta=4.0, msg="without and with typing first: %s" % out)

    def test_shared_sound_that_is_pure_silence(self):
        """A paused video sends exact zeros: that was a division by zero while you talked loudly."""
        from miclab import pcsound as P
        u, loud = P.Under(), np.full(B, 0.99, np.float32)
        with np.errstate(all="raise"):
            for _ in range(5):
                y = u.process(loud, np.zeros(B, np.float32), 1.0, True, False)
        self.assertTrue(np.array_equal(y, loud))

    def plug(self, devs):
        opened = []

        class E(audio.Engine):
            def _open(self, sd, kind, dev, cb, private=False):
                opened.append((kind, dev))
                return next(d["name"] for d in devs["inputs"] + devs["outputs"] if d["id"] == dev)

            def _open_monitor(self, sd, dev):
                opened.append(("mon", dev))
        old, audio.list_devices = audio.list_devices, lambda rescan=False: devs
        self.addCleanup(setattr, audio, "list_devices", old)
        return E(types.SimpleNamespace(cleaner=None, s={"monitor": True}), log=lambda m: None), opened

    def test_your_mic_comes_back_when_windows_chooses_it(self):
        head, cam = {"id": 0, "name": "Headset (Arctis)"}, {"id": 1, "name": "Webcam (C920)"}
        devs = {"inputs": [head, cam], "outputs": [{"id": 2, "name": "Speakers (x)"}], "default_in": 0, "default_out": 2}
        e, _ = self.plug(devs)
        e.start()
        self.assertEqual((e.status["input"], e.status["instead_of"]), (head["name"], ""))
        devs.update(inputs=[cam], default_in=1)                     # unplugged
        e.start()
        self.assertEqual((e.status["input"], e.status["instead_of"]), (cam["name"], head["name"]), "the window says so")
        old, audio.connected = audio.connected, lambda kind: {"headset (arctis)", "webcam (c920)"}
        self.addCleanup(setattr, audio, "connected", old)
        self.assertEqual([e.back(), e.back()], ["", "mic"], "and it's noticed when it's plugged in again (seen twice, ~4 s)")

    def test_missing_headphones_never_become_the_speakers(self):
        devs = {"inputs": [{"id": 0, "name": "Mic (x)"}], "outputs": [{"id": 2, "name": "Speakers (x)"}], "default_in": 0, "default_out": 2}
        e, opened = self.plug(devs)
        e.start(None, "Headphones (y)")
        self.assertNotIn("mon", [k for k, _ in opened], "your voice out of the speakers would echo into the mic")
        self.assertEqual(e.status["monitor_lost"], "Headphones (y)")
        devs["outputs"].append({"id": 0, "name": "Headphones (y)"})
        e.start(None, "Headphones (y)")
        self.assertIn(("mon", 0), opened)

    def key(self, held=()):
        """A Hotkey whose Windows is a stand-in. Nothing is registered for real."""
        from miclab import hotkey as K
        old, K.sys = K.sys, types.SimpleNamespace(platform="test")
        k = K.Hotkey(lambda: None, lambda: None, lambda: None, log=lambda m: None)
        K.sys = old
        reg = {}
        k.u = types.SimpleNamespace(RegisterHotKey=lambda w, i, m, v: reg.__setitem__(i, (m & 7, v)) or True,
                                    UnregisterHotKey=lambda w, i: reg.pop(i, None), PostThreadMessageW=lambda *a: None)
        k.tid = 1
        return k, reg

    def test_mute_key_while_running_in_a_game(self):
        k, reg = self.key()
        k.set("F8", False)
        k._register()
        self.assertEqual({m for m, _ in reg.values()}, set(range(8)), "alone, and with Shift, Ctrl, Alt held")
        k.set("F4", False)
        k._register()
        self.assertNotIn((1, 0x73), reg.values(), "Alt+F4 stays what it is")
        k.set("Ctrl+KeyM", False)
        k._register()
        self.assertEqual(list(reg.values()), [(2, ord("M"))])

    def test_two_keys_never_get_in_each_others_way(self):
        """Mute on Ctrl+F8 and the PC's sound on F8: F8 alone would also have taken Ctrl+F8."""
        k, reg = self.key()
        k.set("F8", False, "Ctrl+F8")
        k._register()
        self.assertTrue(k.ok)
        self.assertNotIn((2, 0x77), reg.values())
        self.assertIn((4, 0x77), reg.values())
        no = [False, False, True]                                   # the other one lets go of it a moment later
        k.u.RegisterHotKey = lambda w, i, m, v: no.pop(0) if no else True
        k.set("Ctrl+F9", False)
        k._register()
        self.assertEqual((k.ok, k.error), (True, ""))

    def app_with_keys(self, **settings):
        from miclab import app as A
        a, said = A.App.__new__(A.App), []
        a.settings = dict(A.load_settings(), hotkey="", pc_key="")
        a.settings.update(settings)
        a.set_lock, a.pc_lock, a.held, a.tray, a.shown_mute = threading.RLock(), threading.RLock(), False, None, None
        a.chain = types.SimpleNamespace(apply=lambda **k: None)
        pc = types.SimpleNamespace(on=False)
        pc.set = lambda on, skip: setattr(pc, "on", on)
        a.engine = types.SimpleNamespace(pc=pc, pc_volume=0, playing=lambda: False, play=lambda y, *b, **k: said.append(len(y)))
        a.hotkey, a.pc_key, a.save = self.key()[0], self.key()[0], lambda: None
        a.set_keys(a.settings)
        return a, pc, said

    def test_key_switches_the_pc_sound(self):
        a, pc, said = self.app_with_keys(pc_key="F9")
        a.pc_toggle()
        self.assertTrue(pc.on)
        a.pc_toggle()
        self.assertFalse(pc.on)
        self.assertEqual(len(said), 2, "you hear that it worked")
        self.assertFalse(np.array_equal(audio.blip(True, True)[:2000], audio.blip(True)[:2000]), "and it isn't the mute sound")
        a.settings["hotkey_sound"] = False
        a.pc_toggle()
        self.assertEqual(len(said), 2)

    def test_one_key_cannot_do_both(self):
        a, _, _ = self.app_with_keys(hotkey="F8")
        a.set({"pc_key": "F8"})
        self.assertEqual((a.settings["hotkey"], a.settings["pc_key"]), ("F8", ""))
        a.set({"pc_key": "F9"})
        self.assertEqual((a.pc_key.want, a.pc_key.avoid, a.hotkey.avoid), ("F9", "F8", "F9"))
        a.set({"hotkey": "F9"})
        self.assertEqual((a.settings["hotkey"], a.settings["pc_key"]), ("F8", "F9"), "the key you had keeps its job")
        a.set({"pc_key": "KeyM"})
        self.assertEqual(a.settings["pc_key"], "F9", "a letter alone would stop typing everywhere")

    def test_pause_cannot_be_held_and_the_window_says_so(self):
        k, reg = self.key()
        k.set("Pause", True)
        k._register()
        self.assertEqual((k.ok, k.error, reg), (False, "pause", {}))
        k.set("Pause", False)
        k._register()
        self.assertTrue(k.ok)
        js = open(os.path.join(ROOT, "miclab", "ui", "app.js"), encoding="utf-8").read()
        self.assertEqual(js.count("hk_pause"), 4, "said in two places, in two languages")

    def test_hold_to_talk_stays_silent_while_you_change_the_key(self):
        from miclab import app as A
        me = types.SimpleNamespace(settings={"hotkey": "F8", "hotkey_mode": "talk", "mute": False}, held=False,
                                   hotkey=types.SimpleNamespace(ok=False, asking=True))
        self.assertTrue(A.App.muted(me), "nobody hears you while you choose")
        me.hotkey.asking = False
        self.assertFalse(A.App.muted(me), "another program has the key: you aren't left silent because of it")

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_another_copy_keeps_its_start_with_windows(self):
        """A second copy (a test, a backup) took over the entry of the one you use."""
        import winreg
        from unittest import mock
        from miclab import app as A
        for value, mine in (('"%s" --background' % os.path.join(A.ROOT, "MicLab.exe"), True),
                            ('"%s" --background' % sys.executable, False),                    # some other program that exists
                            ('"%s" --background' % os.path.join(HERE, "gone", "MicLab.exe"), True)):      # moved: put right
            with mock.patch.object(winreg, "OpenKey"), mock.patch.object(winreg, "QueryValueEx", return_value=(value, 1)):
                self.assertEqual(A.autostart_mine(), mine, value)

    def test_setup_touches_only_its_own(self):
        cs = open(os.path.join(ROOT, "installer", "Setup.cs"), encoding="utf-8").read()
        for k in ("Info.LnkIsFor(l, dir)", "Info.EntryIsFor(dir)", "Mine(int wait)", "working.txt", "microsoft.web.webview2.1.0.4402.50.nupkg"):
            self.assertIn(k, cs)
        self.assertNotIn("Image.FromFile", cs, "it keeps the picture open, and Uninstall can't remove the folder")
        win = open(os.path.join(ROOT, "launcher", "MicLabWindow.cs"), encoding="utf-8").read()
        start = win.index("UndoHalfAnUpdate();")
        self.assertLess(start, win.index("EnsureEngine();", start), "a power cut in the middle of an update is put right first")
