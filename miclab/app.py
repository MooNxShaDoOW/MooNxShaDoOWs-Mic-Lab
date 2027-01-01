"""MooNxShaDoOW's Mic Lab - starts the sound engine, the little window and the tray icon.

Run:  pythonw miclab\\app.py          (opens the window)
      pythonw miclab\\app.py --tray   (starts hidden in the tray - used by "Start with Windows")
"""
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from miclab import dsp, hotkey, updater, voicecheck    # noqa: E402

NAME = "MooNxShaDoOW's Mic Lab"
VERSION = "2.1.0"
PORT = 8790
UI = os.path.join(HERE, "ui")
MODEL = os.path.join(ROOT, "models", "denoiser_model.onnx")
DATA = os.path.join(ROOT, "user")             # settings + log (yours, never shipped)
SETTINGS = os.path.join(DATA, "settings.json")      # next to it: .bak = the same again, in case this one gets damaged
SOUNDS = os.path.join(DATA, "sounds.json")          # My sounds (with a .bak too)
SOUND_KEYS = ("input_gain", "clean_on", "strength", "tone", "low_cut", "bass", "clarity", "air", "gate", "silence",
              "compressor", "deess", "warmth", "pitch", "auto_level", "output_gain", "wide", "wide_width", "wide_place",
              "wide_move")
MAX_SOUNDS = 12
HOTKEY_MODES = ("press", "mute", "talk")            # press = on / off, mute = muted while held, talk = heard while held
MUTEX = "MooNxShaDoOWsMicLab.Engine"
LOG = os.path.join(DATA, "log.txt")
CABLE_URL = "https://vb-audio.com/Cable/"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "MooNxShaDoOWsMicLab"
SETTINGS_VERSION = 2
ACCENTS = ("default", "sunset", "lime", "ice", "gold")      # the same accents as the Beat Lab
REPO = "MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab"
RELEASES_API = "https://api.github.com/repos/%s/releases/latest" % REPO
RELEASES_PAGE = "https://github.com/%s/releases/latest" % REPO
UPDATE_FILE = os.path.join(ROOT, "user", "update.json")
UPDATE_DIR = os.path.join(ROOT, "user", "update")           # a new version, while it is being installed

os.makedirs(DATA, exist_ok=True)


_log_lock = threading.Lock()


def log(msg):
    try:
        with _log_lock:                                    # one line at a time, whichever thread it comes from
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(msg) + "\n")
            if os.path.getsize(LOG) > 512 * 1024:          # keep the log small
                with open(LOG, "r", encoding="utf-8", errors="ignore") as f:
                    tail = f.read()[-128 * 1024:]
                with open(LOG, "w", encoding="utf-8") as f:
                    f.write(tail)
    except Exception:
        pass


LIMITS = {"input_gain": (-12, 24), "strength": (0, 1), "gate": (0, 1), "compressor": (0, 1), "deess": (0, 1), "warmth": (0, 1),
          "bass": (-9, 9), "clarity": (-9, 9), "air": (-9, 9), "pitch": (-12, 12), "output_gain": (-12, 12), "monitor_volume": (0, 1.5),
          "pc_volume": (0, 1), "wide_width": (0, 1.3), "wide_place": (-1, 1)}
PC_VOLUME = 0.6


def session():
    """Which signed-in Windows user this is (two at once share 127.0.0.1, and each needs a Mic Lab of their own)."""
    if sys.platform != "win32":
        return 0
    import ctypes
    n = ctypes.c_uint32()
    return n.value if ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(n)) else 0


def checked(k, v):
    """The value for setting k in its allowed range - or None when it can't be one (then the current one stays)."""
    d = PC_VOLUME if k == "pc_volume" else dsp.DEFAULTS.get(k)
    if isinstance(d, bool):
        return bool(v) if isinstance(v, (bool, int)) else None
    if isinstance(d, float):
        try:
            v = float(v)
        except (TypeError, ValueError, OverflowError):
            return None
        a, b = LIMITS[k]
        return min(max(v, a), b) if math.isfinite(v) else None
    if k == "tone":
        return v if isinstance(v, str) and v in dsp.TONES else None
    if k == "wide_move":
        return v if v in ("off", "slow", "fast") else None
    if k in ("mic", "monitor_device", "home_mic"):
        return v if isinstance(v, str) else None
    if k == "lang":
        return v if v in ("en", "ar") else None
    if k == "accent":
        return v if isinstance(v, str) and v in ACCENTS else None
    if k in ("told_tray", "autostart_init"):
        return bool(v)
    if k in ("hotkey", "pc_key"):
        got = hotkey.parse(v) if v else None
        return got[2] if got else "" if v == "" else None
    if k == "pc_skip":
        return [x[:40] for x in v if isinstance(x, str)][:40] if isinstance(v, list) else None
    if k == "hotkey_mode":
        return v if v in HOTKEY_MODES else None
    if k == "hotkey_sound":
        return bool(v) if isinstance(v, (bool, int)) else None
    return None


def load_settings():
    s = dict(dsp.DEFAULTS)
    s.update({"mic": "", "monitor_device": "", "home_mic": "", "lang": "en", "accent": "default", "version": SETTINGS_VERSION,
              "hotkey": "", "hotkey_mode": "press", "hotkey_sound": True,
              "pc_volume": PC_VOLUME, "pc_skip": [], "pc_key": ""})
    saved = None
    for path in (SETTINGS, SETTINGS + ".bak"):
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if not isinstance(saved, dict):
                raise ValueError("not a list of settings")
            if path != SETTINGS:
                log("settings: using the spare copy")
            break
        except FileNotFoundError:
            saved = None
        except Exception as e:
            saved = None
            log("settings: %s can't be read (%s)" % (os.path.basename(path), str(e)[:100]))
            try:
                if path == SETTINGS:
                    shutil.copyfile(path, os.path.join(DATA, "settings.damaged.json"))      # nothing thrown away
            except OSError:
                pass
    if saved:
        try:
            old = int(saved.get("version") or 1) < 2
        except (TypeError, ValueError):
            old = False
        if old:
            saved.pop("gate", None)       # v1 gate used a fixed -70..-35 dB threshold; v2 follows your voice
        for k, v in saved.items():
            if k == "version":
                continue
            ok = checked(k, v)
            if ok is not None:
                s[k] = ok
            elif k in s:
                log("settings: %s can't be %r - using %r" % (k, v, s[k]))
    if s["pc_key"] == s["hotkey"]:
        s["pc_key"] = ""                                   # one key can't do both: muting comes first
    return s


_save_lock = threading.Lock()


def save_settings(s):
    save_json(SETTINGS, s)


def save_json(where, s):
    with _save_lock:                                       # one at a time (two at once got in each other's way)
        for path in (where, where + ".bak"):               # written whole next to it, then swapped in
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(s, f, indent=1)
                f.flush()
                os.fsync(f.fileno())
            for go in range(6):
                try:
                    os.replace(tmp, path)
                    break
                except PermissionError:                    # a virus scanner is looking at it: a moment later it works
                    if go == 5:
                        raise
                    time.sleep(0.05)


# --------------------------------------------------------------------------- My sounds
def sound_name(v):
    # (invisible characters go - direction marks, the joiners inside some emoji - the rest of the name stays)
    v = "".join(c for c in v if c.isprintable() or c.isspace()) if isinstance(v, str) else ""
    return " ".join(v.split())[:24].strip()


def load_sounds():
    """[{"name", "v": {settings}}] or None when nothing was ever saved."""
    for path in (SOUNDS, SOUNDS + ".bak"):
        try:
            with open(path, "r", encoding="utf-8") as f:
                got = json.load(f)
            out, seen = [], set()
            for it in got["list"][:MAX_SOUNDS]:
                name = sound_name(it.get("name"))
                if not name or name.lower() in seen:
                    continue
                v = {k: dsp.DEFAULTS[k] for k in SOUND_KEYS}
                for k in SOUND_KEYS:
                    ok = checked(k, it["v"].get(k))
                    if ok is not None:
                        v[k] = ok
                out.append({"name": name, "v": v})
                seen.add(name.lower())
            return out
        except FileNotFoundError:
            continue
        except Exception as e:
            log("my sounds: %s can't be read (%s)" % (os.path.basename(path), str(e)[:100]))
            try:
                if path == SOUNDS:
                    shutil.copyfile(path, os.path.join(DATA, "sounds.damaged.json"))
            except OSError:
                pass
    return None


# --------------------------------------------------------------------------- start with Windows
def autostart_get():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except Exception:
        return False


def autostart_mine():
    """Does "Start with Windows" start THIS Mic Lab? (Another copy on the PC must not take that over.)"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            v = str(winreg.QueryValueEx(k, RUN_NAME)[0])
        exe = v.split('"')[1] if v.startswith('"') else v.split(" --")[0]
        return (ROOT + os.sep).lower() in v.lower() or not os.path.exists(exe)      # (its folder was moved or renamed: put it right)
    except Exception:
        return False


def autostart_set(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            exe = os.path.join(ROOT, "MicLab.exe")
            if os.path.exists(exe):         # its own program in background mode: shows under its name in Task Manager
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, '"%s" --background' % exe)
                return
            pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            if not os.path.exists(pyw):
                pyw = sys.executable
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, '"%s" "%s" --tray' % (pyw, os.path.abspath(__file__)))
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass


# --------------------------------------------------------------------------- the window
def edge_path():
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.exists(p):
                return p
    return None


BREAKAWAY = 0x01000000          # CREATE_BREAKAWAY_FROM_JOB


def open_outside(target):
    """Opens a file, folder, web link or settings page for you OUTSIDE this app's Windows job - so your player or
    browser isn't closed when the app quits (everything the app itself runs ends with it - Task Manager)."""
    if sys.platform != "win32":
        return webbrowser.open(target) if "://" in target else None
    try:
        subprocess.Popen(["explorer.exe", target], creationflags=BREAKAWAY)
    except OSError:
        os.startfile(target)


def popen_outside(args, **kw):
    try:
        return subprocess.Popen(args, creationflags=BREAKAWAY, **kw)
    except OSError:
        return subprocess.Popen(args, **kw)


def open_window(port):
    url = "http://127.0.0.1:%d/" % port
    exe = os.path.join(ROOT, "MicLab.exe")          # the Mic Lab's own window (built by Setup)
    if os.path.exists(exe):
        try:
            popen_outside([exe], cwd=ROOT)     # its own process: its links / browser aren't tied to this app
            return
        except Exception as e:
            log("window failed: %r" % (e,))
    edge = edge_path()
    if edge:
        prof = os.path.join(DATA, "window")
        try:
            subprocess.Popen([edge, "--app=" + url, "--window-size=470,820", "--user-data-dir=" + prof,
                              "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync",
                              "--disable-features=Translate,msEdgeSidebarV2,msImplicitSignin"],
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return
        except Exception as e:
            log("edge failed: %r" % (e,))
    open_outside(url)


# --------------------------------------------------------------------------- the app
def _ver(v):
    """'v1.0.10' -> (1, 0, 10); anything odd -> ()"""
    try:
        return tuple(int(x) for x in str(v).strip().lstrip("vV").split("-")[0].split("."))
    except ValueError:
        return ()


class Updates:
    """22 Dec: tells you when a newer Mic Lab is on GitHub. Kept light on purpose: ONE small request (about 3 KB), at
    most once a day, a minute after start, in a thread that sleeps the rest of the time. The answer is remembered in
    user/update.json, so restarting doesn't ask again. Off switch in Setup; 'Later' hides that one version.

    30 Dec (a user's wish): it can install the new version too - when you click "Update now", or by itself if you switch
    that on. By itself means: fetched quietly in the background, installed the next time the Mic Lab STARTS, never while
    it's running - so never in the middle of a call or a game. See updater.py."""

    DAY = 24 * 3600

    def __init__(self, quit_event):
        self.quit_event = quit_event
        self.lock = threading.RLock()
        self.step, self.pct = "", 0                     # "" / "get" (downloading) / "go" (installing) / "failed"
        self.leave = lambda: None                       # closes this Mic Lab (App sets it)
        self.info = self._load()

    def _load(self):
        try:
            with open(UPDATE_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _save(self):
        try:
            tmp = UPDATE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.info, f)
            os.replace(tmp, UPDATE_FILE)
        except OSError:
            pass

    def check_now(self):
        import urllib.request
        rq = urllib.request.Request(RELEASES_API, headers={"User-Agent": "MicLab/" + VERSION,
                                                           "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(rq, timeout=10) as r:
            d = json.loads(r.read(200000).decode("utf-8", "replace"))
        tag = str(d.get("tag_name") or "")
        url = str(d.get("html_url") or "")
        if not _ver(tag) or not url.startswith("https://github.com/%s/" % REPO):
            raise ValueError("unexpected answer")
        with self.lock:
            self.info.update(checked=time.time(), latest=tag.lstrip("vV"), url=url, file=updater.asset(d, REPO))
            self._save()
        log("updates: latest on GitHub is %s (this is %s)" % (tag, VERSION))

    def run(self):
        wait = 60.0                                             # never in the way of starting up
        while not self.quit_event.wait(wait):
            self.tidy()
            if self.info.get("off"):
                wait = 3600.0
                continue
            try:
                left = self.DAY - (time.time() - float(self.info.get("checked") or 0))
            except (TypeError, ValueError):
                left = 0
            if 0 < left <= self.DAY:                            # (more than a day: the PC's clock was set back)
                wait = min(left, 6 * 3600.0)
            else:
                try:
                    self.check_now()
                    wait = self.DAY
                except Exception as e:                          # offline / GitHub busy: quietly try again later
                    log("updates: couldn't check (%s)" % str(e)[:120])
                    self.info["checked"] = time.time() - self.DAY + 6 * 3600   # try again in 6 h
                    wait = 6 * 3600.0
            if self.info.get("auto") and self.new() and self.info.get("file") and self.info.get("tried") != self.info["latest"]:
                try:
                    if not self.ready():
                        self.get()
                        log("updates: %s is here - it's installed at the next start" % self.info["latest"])
                except Exception as e:
                    log("updates: couldn't download (%s)" % str(e)[:160])
                    wait = min(wait, 6 * 3600.0)

    def new(self):
        latest = self.info.get("latest")
        return bool(latest and _ver(latest) > _ver(VERSION) and latest != self.info.get("skip") and not self.info.get("off"))

    def state(self):
        new = self.new()
        return {"available": new, "version": self.info["latest"] if new else "", "on": not self.info.get("off"),
                "auto": bool(self.info.get("auto")) and not self.info.get("off"), "can": bool(new and self.info.get("file")),
                "step": self.step or ("failed" if new and self.info.get("tried") == self.info.get("latest") else ""), "pct": self.pct}

    def set(self, data):
        with self.lock:
            if "on" in data:
                self.info["off"] = not bool(data["on"])
                if self.info["off"] is False:
                    self.info["checked"] = 0                     # turned back on: check soon
                else:
                    self.info["auto"] = False
            if "auto" in data:
                self.info["auto"] = bool(data["auto"])
                if self.info["auto"]:
                    self.info["off"] = False
                    if not self.info.get("file"):
                        self.info["checked"] = 0
            if data.get("later"):
                self.info["skip"] = self.info.get("latest")
            self._save()

    # ----------------------------------------------------------------- installing it
    def zip(self):
        return os.path.join(UPDATE_DIR, "%s.zip" % ".".join(str(n) for n in _ver(self.info.get("latest"))))

    def ready(self):
        return bool(self.info.get("file")) and updater.right(self.zip(), self.info["file"])

    def get(self):
        def progress(n):
            self.pct = n
        return updater.fetch(self.info["file"], self.zip(), "MicLab/" + VERSION, progress)

    def install(self, show):
        """Unpacks the checked download, builds its Setup and starts it. That one closes this Mic Lab and opens the new one."""
        v = self.info["latest"]
        new = updater.unpack(self.zip(), os.path.join(UPDATE_DIR, "new"), v)
        exe = updater.build(new)
        with self.lock:
            self.info["tried"] = v                               # by itself: once per version, never in circles
            self._save()
        log("updates: installing %s" % v)
        popen_outside([exe, "/update", ROOT, "show" if show else "quiet"], cwd=UPDATE_DIR)

    def at_start(self, show):
        """A new version that was fetched earlier goes in now, before anything opens your mic. True: this start is over."""
        try:
            if self.info.get("auto") and self.new() and self.info.get("tried") != self.info["latest"] and self.ready():
                self.install(show)
                return True
        except Exception as e:
            log("updates: couldn't install (%s)" % str(e)[:300])
            self.info["tried"] = self.info.get("latest")
            self._save()
        return False

    def now(self):
        """'Update now' was clicked."""
        with self.lock:
            if self.step in ("get", "go") or not self.new() or not self.info.get("file"):
                return
            self.step, self.pct = "get", 0

        def go():
            try:
                self.get()
                self.step = "go"
                self.install(True)
                self.leave()
            except Exception as e:
                log("updates: %s" % str(e)[:300])
                self.step = "failed"
        threading.Thread(target=go, daemon=True, name="update-now").start()

    def finished(self):
        """After an update: did it work? (worked, version), once - or None."""
        r = updater.result(UPDATE_DIR)
        if r is None:
            return None
        try:
            os.remove(os.path.join(UPDATE_DIR, "result.txt"))
        except OSError:
            pass
        log("updates: %s %s %s" % ("now on" if r[0] else "couldn't install", r[1], r[2]))
        return r[0] and _ver(r[1]) == _ver(VERSION), r[1]

    def tidy(self):
        """The leftovers of an update that went in (its Setup needs a moment to close, so not right at the start)."""
        if os.path.isdir(UPDATE_DIR) and not self.new() and self.step == "" and not os.path.exists(os.path.join(UPDATE_DIR, "working.txt")):
            shutil.rmtree(UPDATE_DIR, ignore_errors=True)


# what the tray says (the window has its own words)
AR = {
    "Open Mic Lab": "افتح مختبر المايك", "Mute my mic": "اكتم مايكي", "My sounds": "أصواتي", "Quit": "اقفل", "muted": "مكتوم",
    "%s isn't connected. Using %s until it's back.": "%s مو موصول. نستخدم %s لين يرجع.",
    "Back on your mic: %s": "رجعنا على مايكك: %s",
    "Your mic keeps working. Right-click the Mic Lab icon next to the clock to open it again or quit.":
        "مايكك لسى شغّال. كلك يمين على أيقونة مختبر المايك جنب الساعة عشان تفتحه أو تقفله.",
    "The Mic Lab is now version %s.": "مختبر المايك صار إصدار %s.",
    "The update to version %s didn't work. Your Mic Lab is as it was.": "التحديث للإصدار %s ما ضبط. مختبر المايك باقي مثل ما كان.",
    "Another program uses your mute key, so it doesn't work now. Choose another one in the Mic Lab.":
        "برنامج ثاني يستخدم زر الكتم حقك، فما يشتغل الحين. اختر زر غيره من مختبر المايك.",
}


class App:
    def __init__(self):
        self.settings = load_settings()
        self.set_lock = threading.RLock()
        self.save_failed = False
        self.chain = dsp.Chain(MODEL)
        self.chain.apply(**self.settings)
        from miclab.audio import Engine
        self.engine = Engine(self.chain, log=log)
        self.sounds = load_sounds()
        if self.sounds is None:                       # the sound you have now is the first one, so it can't get lost
            self.sounds = [{"name": "صوتي" if self.settings.get("lang") == "ar" else "My sound",
                            "v": {k: self.settings[k] for k in SOUND_KEYS}}]
            self.save_sounds()
        self.check = voicecheck.VoiceCheck(self.engine, lambda: self.settings, MODEL, log=log)
        self.held = False                             # the mute key is being held down
        self.shown_mute = None
        self.tray = None
        self.told_instead = ""
        self.port = PORT
        self.quit_event = threading.Event()
        self.updates = Updates(self.quit_event)
        self.updates.leave = self.leave
        self.engine.pc_volume = self.settings["pc_volume"]
        self.told_key = False
        self.hotkey = hotkey.Hotkey(self.key_down, self.key_up, self.refresh_mute, log=log)
        self.pc_lock = threading.RLock()
        self.pc_key = hotkey.Hotkey(self.pc_toggle, lambda: None, lambda: None, log=log, name="PC sound key")
        self.set_keys(self.settings)
        decided = os.path.exists(os.path.join(DATA, "setup_autostart.txt"))     # Setup asked you - leave it as you chose
        if not self.settings.get("autostart_init") and not decided:          # first run: start with Windows
            try:
                if not autostart_get() or autostart_mine():      # (another Mic Lab on this PC keeps its entry)
                    autostart_set(True)
            except Exception as e:
                log("autostart: %r" % (e,))
            self.settings["autostart_init"] = True
            self.save()

    def tr(self, text):
        return AR.get(text, text) if self.settings.get("lang") == "ar" else text

    def leave(self):
        self.quit_event.set()
        if self.tray:
            self.tray.stop()

    # ----------------------------------------------------------------- your PC's sound through the mic
    def set_keys(self, s):
        self.hotkey.set(s["hotkey"], s["hotkey_mode"] != "press", s["pc_key"])
        self.pc_key.set(s["pc_key"], False, s["hotkey"])

    def pc_toggle(self):
        """The key for it, from inside a game: on / off, and a soft sound so you know which."""
        with self.pc_lock:
            on = not (self.engine.pc is not None and self.engine.pc.on)
            self.pc_set({"on": on})
        self.key_sound(on, True)

    def pc_set(self, data):
        """Off after every start on purpose: nobody should find out later that their videos went out with their voice."""
        with self.pc_lock:
            self._pc_set(data)

    def _pc_set(self, data):
        if isinstance(data.get("app"), str):
            name, skip = data["app"][:40], [x for x in self.settings["pc_skip"] if x != data["app"]]
            self.set({"pc_skip": skip if data.get("share") else skip + [name]})
        if "on" in data:
            if data["on"] and self.engine.pc is None:
                from miclab.pcsound import PcSound
                self.engine.pc = PcSound(log)
        if self.engine.pc is not None:
            self.engine.pc.set(bool(data["on"]) if "on" in data else self.engine.pc.on, self.settings["pc_skip"])

    def save(self):
        try:
            save_settings(self.settings)
            self.save_failed = False
        except OSError as e:
            self.save_failed = True                       # the window says so
            log("settings: couldn't save (%s)" % e)

    def save_sounds(self):
        try:
            save_json(SOUNDS, {"list": self.sounds})
            self.save_failed = False
        except OSError as e:
            self.save_failed = True
            log("my sounds: couldn't save (%s)" % e)

    # ----------------------------------------------------------------- mute, and the key for it
    def muted(self, s=None):
        """Is nothing going out right now? The Mute button, or what the key does while it's (not) held."""
        s = s or self.settings
        m = bool(s.get("mute"))
        if s.get("hotkey") and (self.hotkey.ok or getattr(self.hotkey, "asking", False)):
            # the key doesn't work (taken): never leave you muted because of it. While a new one is being chosen: as before
            if s.get("hotkey_mode") == "mute":
                m = m or self.held
            elif s.get("hotkey_mode") == "talk":
                m = m or not self.held
        return m

    def refresh_mute(self):
        if getattr(self, "hotkey", None) is not None:
            self.chain.apply(mute=self.muted())
            self.show_mute()

    def key_down(self):
        mode = self.settings["hotkey_mode"]
        if mode == "press":
            on = not self.settings.get("mute")
            self.chain.apply(mute=on)                 # first the sound, then everything around it
            self.key_sound(not on)
            self.set({"mute": on})
            return
        self.held = True
        self.refresh_mute()
        if mode == "mute":
            self.key_sound(False)

    def key_up(self):
        self.held = False
        self.refresh_mute()
        if self.settings["hotkey_mode"] == "mute":
            self.key_sound(True)

    def key_sound(self, up, pc=False):
        if self.settings.get("hotkey_sound") and not self.engine.playing():
            from miclab.audio import blip
            self.engine.play(blip(up, pc), "", alone=False)

    def show_mute(self):
        """The icon by the clock gets a red mark while you're muted (not for hold-to-talk: it would blink all day)."""
        m = bool(self.settings.get("mute")) if self.settings.get("hotkey_mode") == "talk" else self.muted()
        if self.tray and m != self.shown_mute:
            self.shown_mute = m
            try:
                self.tray.icon = self.icons[m]
                self.tray.title = NAME + (" - " + self.tr("muted") if m else "")
            except Exception:
                pass

    # ----------------------------------------------------------------- My sounds
    def sound_op(self, data):
        do, name = data.get("do"), sound_name(data.get("name"))
        with self.set_lock:
            at = next((i for i, x in enumerate(self.sounds) if x["name"].lower() == name.lower()), None)
            now = {k: self.settings[k] for k in SOUND_KEYS}
            if do == "save" and name and at is None and len(self.sounds) < MAX_SOUNDS:
                self.sounds = self.sounds + [{"name": name, "v": now}]
            elif do == "update" and at is not None:
                self.sounds = [dict(x, v=now) if i == at else x for i, x in enumerate(self.sounds)]
            elif do == "delete" and at is not None:
                self.sounds = [x for i, x in enumerate(self.sounds) if i != at]
            elif do == "use" and at is not None:
                return self.set(dict(self.sounds[at]["v"]))
            else:
                return
            self.save_sounds()
        self.menu_changed()

    def sound_on(self, x):
        return all(abs(x["v"][k] - self.settings[k]) < 0.001 if isinstance(x["v"][k], float) else x["v"][k] == self.settings[k]
                   for k in SOUND_KEYS)

    def menu_changed(self):
        if self.tray:
            try:
                self.tray.update_menu()
            except Exception:
                pass

    def tell(self, text):
        """A small Windows message from the tray icon."""
        try:
            if self.tray:
                self.tray.notify(text, NAME)
        except Exception:
            pass

    def watchdog(self):
        """Every couple of seconds: if the mic went away (unplugged headset, driver reset) or there was none,
        look for it again - so the Mic Lab never just sits there silent."""
        wait = 2.0
        while not self.quit_event.wait(wait):
            try:
                if bool(self.hotkey.error) != self.told_key:            # say it once: you would think you're muted, and be heard
                    self.told_key = not self.told_key
                    if self.told_key:
                        self.tell(self.tr("Another program uses your mute key, so it doesn't work now. Choose another one in the Mic Lab."))
                if self.engine.status.get("running") and self.engine.healthy():
                    wait = 2.0
                    if self.engine.monitor_quiet():
                        self.engine.fix_monitor()
                    back = self.engine.back()
                    if not back:
                        continue
                    log("%s: plugged in again - switching back" % back)
                elif self.engine.status.get("running"):
                    log("mic stream went quiet - reconnecting")
                st = self.start_audio(rescan=True)
                wait = 2.0 if st.get("running") else min(wait * 1.5, 10.0)     # back off while nothing's there
            except Exception:
                log(traceback.format_exc())
                wait = 10.0

    def start_audio(self, rescan=False):
        self.engine.home_mic = getattr(self.engine, "home_mic", "") or self.settings["home_mic"]     # (it may be plugged in after the start)
        st = self.engine.start(self.settings.get("mic") or None, self.settings.get("monitor_device") or None,
                               rescan=rescan)
        log("audio: %s" % json.dumps(st))
        if self.engine.home_mic != self.settings["home_mic"]:
            self.settings["home_mic"] = self.engine.home_mic
            self.save()
        instead = st.get("instead_of") or ""
        if instead != self.told_instead:
            if instead:
                self.tell(self.tr("%s isn't connected. Using %s until it's back.") % (instead, st.get("input")))
            elif self.told_instead and st.get("running"):
                self.tell(self.tr("Back on your mic: %s") % st.get("input"))
            if instead or st.get("running"):
                self.told_instead = instead
        return st

    def state(self):
        from miclab.audio import list_devices, is_cable, is_cable_mic
        try:
            devs = list_devices()
        except Exception as e:
            devs = {"inputs": [], "outputs": [], "error": str(e)}
        st = dict(self.chain.stats)
        return {
            "name": NAME, "version": VERSION,
            "settings": {k: self.settings.get(k) for k in list(dsp.DEFAULTS) + ["mic", "monitor_device", "lang", "accent",
                                                                                            "hotkey", "hotkey_mode", "hotkey_sound", "pc_volume",
                                                                                            "pc_key"]},
            "stats": st,
            "status": self.engine.status,
            "mics": [d["name"] for d in devs.get("inputs", []) if not is_cable_mic(d["name"])],
            "outputs": [d["name"] for d in devs.get("outputs", []) if not is_cable(d["name"])],
            "cable_found": any(is_cable(d["name"]) for d in devs.get("outputs", [])),
            "cable_kind": "voicemeeter" if "voicemeeter" in (self.engine.status.get("cable") or "").lower() else "cable",
            "cleaner_ready": self.chain.cleaner is not None,
            "autostart": autostart_get(),
            "tones": list(dsp.TONES),
            "defaults": dict(dsp.DEFAULTS, pc_volume=PC_VOLUME),
            "studio": dsp.STUDIO,
            "accents": list(ACCENTS),
            "update": self.updates.state(),
            "save_failed": self.save_failed,
            "sounds": [{"name": x["name"], "v": x["v"], "on": self.sound_on(x)} for x in self.sounds],
            "sounds_full": len(self.sounds) >= MAX_SOUNDS,
            "hotkey_error": self.hotkey.error,
            "pc_key_error": self.pc_key.error,
            "check": self.check.state(),
            "pc": self.engine.pc.state() if self.engine.pc is not None else {"on": False, "error": "", "apps": []},
        }

    def set(self, changes):
        restart = False
        with self.set_lock:
            new = dict(self.settings)
            for k, v in changes.items():
                ok = checked(k, v)
                if ok is None or k in ("told_tray", "autostart_init"):
                    log("settings: ignored %s = %r" % (str(k)[:40], str(v)[:60]))      # not possible: keep the current one
                    continue
                restart = restart or k in ("mic", "monitor_device")
                new[k] = ok
            if new["pc_key"] and new["pc_key"] == new["hotkey"]:           # one key can't do both: the newer choice loses
                k = "hotkey" if new["hotkey"] != self.settings["hotkey"] else "pc_key"
                new[k] = self.settings[k] if new["hotkey"] != self.settings[k] else ""
                log("settings: that key is already used by the Mic Lab itself")
            self.settings = new
            self.set_keys(new)
            self.engine.pc_volume = new["pc_volume"]
            self.chain.apply(**dict(new, mute=self.muted(new)))
            self.save()
        self.show_mute()
        if restart:
            self.start_audio()
        self.menu_changed()

    # ----------------------------------------------------------------- tray
    def run_tray(self, show_window):
        try:
            import pystray
            from PIL import Image
        except Exception as e:
            log("no tray: %r" % (e,))
            if show_window:
                open_window(self.port)
            self.quit_event.wait()
            return
        img = Image.open(os.path.join(UI, "icon.png")).convert("RGBA").resize((64, 64))
        off = img.copy()                              # muted: the same icon with a red mark
        from PIL import ImageDraw
        dr = ImageDraw.Draw(off)
        dr.ellipse((26, 26, 63, 63), fill=(225, 29, 72, 255), outline=(255, 255, 255, 255), width=3)
        dr.line((35, 54, 54, 35), fill=(255, 255, 255, 255), width=6)
        self.icons = {False: img, True: off}

        def is_muted(item):
            return bool(self.settings.get("mute"))

        def toggle_mute(icon, item):
            self.set({"mute": not self.settings.get("mute")})

        def use(name):
            return lambda icon, item: self.sound_op({"do": "use", "name": name})

        def is_on(x):
            return lambda item: self.sound_on(x)

        def my_sounds():
            return [pystray.MenuItem(x["name"].replace("&", "&&"), use(x["name"]), checked=is_on(x), radio=True) for x in self.sounds]

        def do_open(icon, item):
            open_window(self.port)

        def do_quit(icon, item):
            self.quit_event.set()
            icon.stop()

        menu = pystray.Menu(
            pystray.MenuItem(lambda item: self.tr("Open Mic Lab"), do_open, default=True),
            pystray.MenuItem(lambda item: self.tr("Mute my mic"), toggle_mute, checked=is_muted),
            pystray.MenuItem(lambda item: self.tr("My sounds"), pystray.Menu(my_sounds), visible=lambda item: bool(self.sounds)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda item: self.tr("Quit"), do_quit),
        )
        self.tray = pystray.Icon("MooNxShaDoOWsMicLab", img, NAME, menu)
        self.show_mute()
        if show_window:
            threading.Timer(0.6, open_window, args=(self.port,)).start()
        done = self.updates.finished()
        if done:
            text = "The Mic Lab is now version %s." if done[0] else "The update to version %s didn't work. Your Mic Lab is as it was."
            threading.Timer(3.0, lambda: self.tell(self.tr(text) % done[1])).start()
        self.tray.run()

    def window_closed(self):
        """The first time the window is closed, say once that the mic keeps working in the tray."""
        if self.settings.get("told_tray"):
            return
        self.settings["told_tray"] = True
        self.save()
        self.tell(self.tr("Your mic keeps working. Right-click the Mic Lab icon next to the clock to open it again or quit."))

    def shutdown(self):
        try:
            self.engine.close()
        except Exception:
            pass


def make_handler(app):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode("utf-8")
            elif isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _local(self):
            # only this PC, and only our own page (blocks other websites from poking the API)
            host = (self.headers.get("Host") or "").split(":")[0]
            return host in ("127.0.0.1", "localhost")

        def do_GET(self):
            if not self._local():
                return self._send(403, {"error": "forbidden"})
            path = self.path.split("?")[0]
            if path == "/api/ping":
                if app.quit_event.is_set():                       # quitting: a new start must not count on this one
                    return self._send(503, {"error": "quitting"})
                return self._send(200, {"app": "miclab", "version": VERSION, "session": session()})
            if path == "/api/state":
                return self._send(200, app.state())
            if path == "/api/meter":
                return self._send(200, {"stats": app.chain.stats, "status": app.engine.status,
                                        "mute": app.muted(), "mute_button": bool(app.settings.get("mute")),
                                        "delay": app.engine.delay_ms(), "check": app.check.state(),
                                        "update": [app.updates.step, app.updates.pct]})
            if path == "/":
                path = "/index.html"
            f = os.path.normpath(os.path.join(UI, path.lstrip("/")))
            if not f.startswith(UI + os.sep) or not os.path.isfile(f):
                return self._send(404, {"error": "not found"})
            ctype = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                     ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml",
                     ".ico": "image/x-icon"}.get(os.path.splitext(f)[1], "application/octet-stream")
            with open(f, "rb") as fh:
                return self._send(200, fh.read(), ctype)

        def do_POST(self):
            if not self._local() or self.headers.get("X-Mic-Lab") != "1":
                return self._send(403, {"error": "forbidden"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 <= n <= 100000:
                    raise ValueError("size")
                data = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(data, dict):
                    raise ValueError("not an object")
            except Exception:
                self.close_connection = True
                return self._send(400, {"error": "bad request"})
            path = self.path.split("?")[0]
            try:
                if path == "/api/set":
                    app.set(data)
                elif path == "/api/rescan":
                    app.start_audio(rescan=True)
                elif path == "/api/autostart":
                    autostart_set(bool(data.get("on")))
                elif path == "/api/get_cable":
                    open_outside(CABLE_URL)
                elif path == "/api/open_sound_settings":
                    open_outside("ms-settings:sound")
                elif path == "/api/update":
                    if data.get("open"):
                        open_outside(RELEASES_PAGE)               # the release page: notes + the download
                    app.updates.set(data)
                    if data.get("now"):
                        app.updates.now()
                elif path == "/api/pcsound":
                    app.pc_set(data)
                elif path == "/api/sounds":
                    app.sound_op(data)
                elif path == "/api/hotkey":
                    app.hotkey.listen(bool(data.get("listen")))      # both let go, so any key can be pressed
                    app.pc_key.listen(bool(data.get("listen")))
                elif path == "/api/check":
                    do = data.get("do")
                    if do == "start":
                        app.check.start()
                    elif do == "play":
                        app.check.play(data.get("what"))
                    elif do == "close":
                        app.check.close()
                elif path == "/api/window_closed":
                    app.check.close()                             # nobody's there to decide: forget the recording
                    app.window_closed()
                elif path == "/api/reset_clips":
                    app.chain.stats["clips"] = 0
                elif path == "/api/quit":
                    app.quit_event.set()
                    if app.tray:
                        app.tray.stop()
                else:
                    return self._send(404, {"error": "unknown"})
            except Exception as e:
                log("api %s: %s" % (path, traceback.format_exc()))
                return self._send(500, {"error": str(e)})
            return self._send(200, app.state())
    return H


PORT_FILE = os.path.join(DATA, "port.txt")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, "reuse address" would let a second copy bind the same port - so claim it exclusively there
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def already_running():
    """The port of a Mic Lab that's already running on this PC, or None."""
    ports = [PORT]
    try:
        with open(PORT_FILE, "r") as f:
            ports.insert(0, int(f.read().strip()))
    except Exception:
        pass
    for port in ports:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/api/ping" % port, timeout=0.8) as r:
                d = json.loads(r.read())
                if d.get("app") == "miclab" and d.get("session", session()) == session():      # not another signed-in user's
                    return port
        except Exception:
            continue
    return None


def only_one(show_window):
    """True: this is the only Mic Lab, go on. False: another one runs (its window was opened, if wanted).
    30 Dec: two starts close together (Windows starting it while you click it) both looked for a running one before
    either could answer, and then both ran - your voice went out twice. Now the first claims a name in Windows before it
    loads anything; the second waits for the first one's answer, or takes over if the first was just quitting."""
    port = already_running()
    k32 = None
    if not port and sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = wintypes.HANDLE
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        h = k32.CreateMutexW(None, False, MUTEX)
        if not h:
            return True
        for _ in range(60):                                       # up to about a minute, on a very busy PC
            if k32.WaitForSingleObject(h, 500) in (0, 0x80):      # ours now (0x80: the one that had it is gone)
                return True                                       # kept until this program ends
            port = already_running()
            if port:
                break
        else:
            log("start: another Mic Lab is starting but doesn't answer - leaving it to that one")
            return False
    if not port:
        return True
    if show_window:
        open_window(port)
    return False


def make_server(app):
    last = None
    for p in range(PORT, PORT + 30):
        try:
            srv = Server(("127.0.0.1", p), make_handler(app))
        except OSError as e:
            last = e
            continue
        try:
            with open(PORT_FILE, "w") as f:
                f.write(str(p))
        except OSError as e:                              # (read-only, protected folder: the window then tries the usual port)
            log("port.txt: couldn't save (%s)" % e)
        return srv, p
    raise last


def main():
    tray_only = "--tray" in sys.argv
    if not only_one(show_window=not tray_only):          # second start: just show the window of the running one
        return
    log("start %s %s" % (NAME, VERSION))
    if Updates(threading.Event()).at_start(not tray_only or "--shown" in sys.argv):      # a new version goes in first
        return
    if sys.platform == "win32" and autostart_mine():
        try:
            autostart_set(True)          # older installs started plain Python - now its own program (Task Manager)
        except Exception:
            pass
    try:
        from miclab.audio import no_power_throttling
        no_power_throttling(log)
    except Exception:
        log(traceback.format_exc())
    app = App()
    srv, app.port = make_server(app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        app.start_audio()
    except Exception:
        log(traceback.format_exc())
    threading.Thread(target=app.watchdog, daemon=True).start()
    threading.Thread(target=app.updates.run, daemon=True, name="updates").start()
    try:
        app.run_tray(show_window=not tray_only)
    finally:
        # 22 Dec: after Quit a bare "Python" stayed in Task Manager - closing a device stream can hang inside the
        # driver. Clean up in the background and leave for sure within 3 s, so nothing keeps the mic or the cable.
        # 22 Dec ("after Quit I have to open it, see 'engine starting', close it and open it again"): the old
        # program still answered while it was closing its devices, so the next start talked to it and waited.
        # Stop answering FIRST and forget the port - a new start then starts a fresh engine straight away.
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass
        try:
            os.remove(PORT_FILE)
        except OSError:
            pass
        done = threading.Event()

        def _close():
            try:
                app.shutdown()
            finally:
                done.set()
        threading.Thread(target=_close, daemon=True).start()
        if not done.wait(3.0):
            log("quit: a device didn't close in 3 s - leaving anyway")
        log("quit")
        if sys.platform == "win32":
            os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log(traceback.format_exc())
        raise
