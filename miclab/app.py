"""MooNxShaDoOW's Mic Lab - starts the sound engine, the little window and the tray icon.

Run:  pythonw miclab\\app.py          (opens the window)
      pythonw miclab\\app.py --tray   (starts hidden in the tray - used by "Start with Windows")
"""
import json
import os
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

from miclab import dsp                       # noqa: E402

NAME = "MooNxShaDoOW's Mic Lab"
VERSION = "1.0.8"
PORT = 8790
UI = os.path.join(HERE, "ui")
MODEL = os.path.join(ROOT, "models", "denoiser_model.onnx")
DATA = os.path.join(ROOT, "user")             # settings + log (yours, never shipped)
SETTINGS = os.path.join(DATA, "settings.json")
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

os.makedirs(DATA, exist_ok=True)


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(msg) + "\n")
        if os.path.getsize(LOG) > 512 * 1024:          # keep the log small
            with open(LOG, "r", encoding="utf-8", errors="ignore") as f:
                tail = f.read()[-128 * 1024:]
            with open(LOG, "w", encoding="utf-8") as f:
                f.write(tail)
    except Exception:
        pass


def load_settings():
    s = dict(dsp.DEFAULTS)
    s.update({"mic": "", "monitor_device": "", "lang": "en", "accent": "default", "version": SETTINGS_VERSION})
    try:
        with open(SETTINGS, "r", encoding="utf-8") as f:
            saved = json.load(f)
        if int(saved.get("version", 1)) < 2:
            saved.pop("gate", None)       # v1 gate used a fixed -70..-35 dB threshold; v2 follows your voice
        saved["version"] = SETTINGS_VERSION
        s.update(saved)
    except Exception:
        pass
    return s


def save_settings(s):
    tmp = SETTINGS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, SETTINGS)


# --------------------------------------------------------------------------- start with Windows
def autostart_get():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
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
    most once a day, a minute after start, in a thread that sleeps the rest of the time - no downloads, nothing
    installed for you. The answer is remembered in user/update.json, so restarting doesn't ask again. Off switch in
    Setup; 'Later' hides that one version."""

    DAY = 24 * 3600

    def __init__(self, quit_event):
        self.quit_event = quit_event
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
            with open(UPDATE_FILE, "w", encoding="utf-8") as f:
                json.dump(self.info, f)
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
        self.info.update(checked=time.time(), latest=tag.lstrip("vV"), url=url)
        self._save()
        log("updates: latest on GitHub is %s (this is %s)" % (tag, VERSION))

    def run(self):
        wait = 60.0                                             # never in the way of starting up
        while not self.quit_event.wait(wait):
            if self.info.get("off"):
                wait = 3600.0
                continue
            left = self.DAY - (time.time() - float(self.info.get("checked") or 0))
            if left > 0:
                wait = min(left, 6 * 3600.0)
                continue
            try:
                self.check_now()
                wait = self.DAY
            except Exception as e:                              # offline / GitHub busy: quietly try again later
                log("updates: couldn't check (%s)" % str(e)[:120])
                self.info["checked"] = time.time() - self.DAY + 6 * 3600   # try again in 6 h
                wait = 6 * 3600.0

    def state(self):
        latest = self.info.get("latest")
        new = bool(latest and _ver(latest) > _ver(VERSION) and latest != self.info.get("skip") and not self.info.get("off"))
        return {"available": new, "version": latest if new else "", "on": not self.info.get("off")}

    def set(self, data):
        if "on" in data:
            self.info["off"] = not bool(data["on"])
            if self.info["off"] is False:
                self.info["checked"] = 0                         # turned back on: check soon
        if data.get("later"):
            self.info["skip"] = self.info.get("latest")
        self._save()


class App:
    def __init__(self):
        self.settings = load_settings()
        self.chain = dsp.Chain(MODEL)
        self.chain.apply(**self.settings)
        from miclab.audio import Engine
        self.engine = Engine(self.chain, log=log)
        self.tray = None
        self.port = PORT
        self.quit_event = threading.Event()
        self.updates = Updates(self.quit_event)
        decided = os.path.exists(os.path.join(DATA, "setup_autostart.txt"))     # Setup asked you - leave it as you chose
        if not self.settings.get("autostart_init") and not decided:          # first run: start with Windows
            try:
                autostart_set(True)
            except Exception as e:
                log("autostart: %r" % (e,))
            self.settings["autostart_init"] = True
            save_settings(self.settings)

    def watchdog(self):
        """Every couple of seconds: if the mic went away (unplugged headset, driver reset) or there was none,
        look for it again - so the Mic Lab never just sits there silent."""
        wait = 2.0
        while not self.quit_event.wait(wait):
            try:
                if self.engine.status.get("running") and self.engine.healthy():
                    wait = 2.0
                    continue
                if self.engine.status.get("running"):
                    log("mic stream went quiet - reconnecting")
                st = self.start_audio(rescan=True)
                wait = 2.0 if st.get("running") else min(wait * 1.5, 10.0)     # back off while nothing's there
            except Exception:
                log(traceback.format_exc())
                wait = 10.0

    def start_audio(self, rescan=False):
        st = self.engine.start(self.settings.get("mic") or None, self.settings.get("monitor_device") or None,
                               rescan=rescan)
        log("audio: %s" % json.dumps(st))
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
            "settings": {k: self.settings.get(k) for k in list(dsp.DEFAULTS) + ["mic", "monitor_device", "lang", "accent"]},
            "stats": st,
            "status": self.engine.status,
            "mics": [d["name"] for d in devs.get("inputs", []) if not is_cable_mic(d["name"])],
            "outputs": [d["name"] for d in devs.get("outputs", []) if not is_cable(d["name"])],
            "cable_found": any(is_cable(d["name"]) for d in devs.get("outputs", [])),
            "cable_kind": "voicemeeter" if "voicemeeter" in (self.engine.status.get("cable") or "").lower() else "cable",
            "cleaner_ready": self.chain.cleaner is not None,
            "autostart": autostart_get(),
            "tones": list(dsp.TONES),
            "defaults": dsp.DEFAULTS,
            "studio": dsp.STUDIO,
            "accents": list(ACCENTS),
            "update": self.updates.state(),
        }

    def set(self, changes):
        restart = False
        for k, v in changes.items():
            if k in dsp.DEFAULTS:
                d = dsp.DEFAULTS[k]
                if isinstance(d, bool):
                    v = bool(v)
                elif isinstance(d, float):
                    v = float(v)
                elif isinstance(d, str):
                    if str(v) not in dsp.TONES:
                        continue                  # unknown tone name: keep the current one
                    v = str(v)
                self.settings[k] = v
            elif k in ("mic", "monitor_device"):
                self.settings[k] = str(v)
                restart = True
            elif k == "lang":
                self.settings[k] = str(v)[:5]
            elif k == "accent" and v in ACCENTS:
                self.settings[k] = v
        # keep the sliders in their ranges
        lim = {"input_gain": (-12, 24), "strength": (0, 1), "gate": (0, 1), "compressor": (0, 1), "deess": (0, 1), "warmth": (0, 1), "bass": (-9, 9), "clarity": (-9, 9), "air": (-9, 9),
               "pitch": (-12, 12), "output_gain": (-12, 12), "monitor_volume": (0, 1.5)}
        for k, (a, b) in lim.items():
            self.settings[k] = min(max(float(self.settings[k]), a), b)
        self.chain.apply(**self.settings)
        save_settings(self.settings)
        if restart:
            self.start_audio()
        if self.tray:
            try:
                self.tray.update_menu()
            except Exception:
                pass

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
        img = Image.open(os.path.join(UI, "icon.png"))

        def is_muted(item):
            return bool(self.settings.get("mute"))

        def toggle_mute(icon, item):
            self.set({"mute": not self.settings.get("mute")})

        def do_open(icon, item):
            open_window(self.port)

        def do_quit(icon, item):
            self.quit_event.set()
            icon.stop()

        menu = pystray.Menu(
            pystray.MenuItem("Open Mic Lab", do_open, default=True),
            pystray.MenuItem("Mute my mic", toggle_mute, checked=is_muted),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", do_quit),
        )
        self.tray = pystray.Icon("MooNxShaDoOWsMicLab", img, NAME, menu)
        if show_window:
            threading.Timer(0.6, open_window, args=(self.port,)).start()
        self.tray.run()

    def window_closed(self):
        """The first time the window is closed, say once that the mic keeps working in the tray."""
        if self.settings.get("told_tray"):
            return
        self.settings["told_tray"] = True
        save_settings(self.settings)
        try:
            if self.tray:
                self.tray.notify("Your mic keeps working. Right-click the Mic Lab icon next to the clock to open it again "
                                 "or quit.", NAME)
        except Exception:
            pass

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
                return self._send(200, {"app": "miclab", "version": VERSION})
            if path == "/api/state":
                return self._send(200, app.state())
            if path == "/api/meter":
                return self._send(200, {"stats": app.chain.stats, "status": app.engine.status,
                                        "mute": app.settings.get("mute")})
            if path == "/":
                path = "/index.html"
            f = os.path.normpath(os.path.join(UI, path.lstrip("/")))
            if not f.startswith(UI) or not os.path.isfile(f):
                return self._send(404, {"error": "not found"})
            ctype = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                     ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml",
                     ".ico": "image/x-icon"}.get(os.path.splitext(f)[1], "application/octet-stream")
            with open(f, "rb") as fh:
                return self._send(200, fh.read(), ctype)

        def do_POST(self):
            if not self._local() or self.headers.get("X-Mic-Lab") != "1":
                return self._send(403, {"error": "forbidden"})
            n = int(self.headers.get("Content-Length") or 0)
            try:
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = {}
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
                elif path == "/api/window_closed":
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
                if json.loads(r.read()).get("app") == "miclab":
                    return port
        except Exception:
            continue
    return None


def make_server(app):
    last = None
    for p in range(PORT, PORT + 30):
        try:
            srv = Server(("127.0.0.1", p), make_handler(app))
            with open(PORT_FILE, "w") as f:
                f.write(str(p))
            return srv, p
        except OSError as e:
            last = e
    raise last


def main():
    tray_only = "--tray" in sys.argv
    running = already_running()
    if running:                               # second start: just show the window of the running one
        if not tray_only:
            open_window(running)
        return
    log("start %s %s" % (NAME, VERSION))
    if sys.platform == "win32" and autostart_get():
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
