"""Setup's last step: checks the Mic Lab really works on this PC (plain text, no window)."""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def main():
    ok = True
    try:
        import numpy as np
        from miclab import dsp
        c = dsp.Chain(os.path.join(os.path.dirname(HERE), "models", "denoiser_model.onnx"))
        if c.cleaner is None:
            print("  [!!] The voice cleaner model is missing (models\\denoiser_model.onnx).")
            ok = False
        x = (np.random.randn(48000) * 0.05).astype("float32")
        t = time.perf_counter()
        for i in range(0, 48000 - 511, 512):
            y = c.process(x[i:i + 512])
        ms = (time.perf_counter() - t) / 93 * 1000
        print("  [ok] Voice cleaner works - %.1f ms of work per 10.7 ms of sound (%d%% of one CPU core)" % (ms, ms / 10.7 * 100))
        assert np.all(np.isfinite(y))
    except Exception as e:
        print("  [!!] The sound engine didn't start: %r" % (e,))
        ok = False
    try:
        from miclab import app, hotkey, pcsound, updater, voicecheck      # noqa: F401  (every part loads)
        for f in ("index.html", "app.js", "app.css"):
            if not os.path.getsize(os.path.join(HERE, "ui", f)):
                raise ValueError(f + " is empty")
        print("  [ok] Every part of the Mic Lab loads")
    except Exception as e:
        print("  [!!] A part of the Mic Lab doesn't load: %r" % (e,))
        ok = False
    try:
        from miclab.audio import list_devices, find_cable, is_cable_mic
        d = list_devices()
        mics = [m["name"] for m in d["inputs"] if not is_cable_mic(m["name"])]
        print("  [ok] Microphones found: %d%s" % (len(mics), (" - " + mics[0]) if mics else ""))
        if not mics:
            print("  [!!] No microphone - plug one in, or allow mic access: Settings > Privacy > Microphone.")
        cable = find_cable(d)
        if cable:
            print("  [ok] Virtual mic found: %s" % cable["name"])
        else:
            print("  [--] Virtual mic (VB-CABLE) not installed yet.")
            return 2 if ok else 1          # 2 = everything works, only VB-CABLE is missing
    except Exception as e:
        print("  [!!] Couldn't read the sound devices: %r" % (e,))
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
