"""Share what you hear (30 Dec, a user's wish: "what I hear, I can broadcast it in my mic") - a video, a song, a game.

Each program that plays sound is recorded on its own ("process loopback", Windows 10 version 2004 and newer) and mixed under
your voice on its way to the virtual mic. On its own, and not simply everything the speakers play, because of the echo:
the voices of your friends come out of Discord on this same PC, and would go straight back to them. So call apps are never
taken, and neither is the Mic Lab itself. Your voice isn't touched by any of this: the music makes room for it.
2 Jan (a user noticed it was mono): left and right stay left and right. Whoever hears you in mono gets both together, as before.

Nothing here runs (or is even loaded) until you switch it on, and it is off again after every start of the Mic Lab.
"""
import ctypes
import os
import sys
import threading
import time

import numpy as np

from . import dsp
from .audio import Fifo, slope

SR, BLOCK = dsp.SR, dsp.BLOCK
MOST = 6                              # programs at once

# their sound is other people talking to you: it would go back to them as an echo
CALLS = {"discord", "discordptb", "discordcanary", "vesktop", "teams", "ms-teams", "msteams", "zoom", "skype", "lync", "slack", "telegram",
         "whatsapp", "whatsapp.root", "signal", "ts3client_win64", "ts3client_win32", "teamspeak", "teamspeak3", "mumble", "guilded", "viber",
         "ciscocollabhost", "webex", "element", "steam", "steamwebhelper", "wechat", "weixin", "line", "messenger", "facebook", "mumble-x64"}
# programs that only pass sound on
PASS_ON = {"voicemeeter", "voicemeeterpro", "voicemeeter8", "voicemeeter8x64", "obs64", "obs32", "audiodg", "miclab", "nvidia broadcast"}
NICE = {"msedge": "Edge", "vlc": "VLC", "wmplayer": "Media Player", "microsoft.media.player": "Media Player", "chrome": "Chrome",
        "applicationframehost": "Windows app", "mpc-hc64": "MPC-HC", "pythonw": "Python app", "python": "Python app"}


def is_call(stem):
    """Discord has many cousins (Vesktop, Legcord, WebCord...): anything with "cord" in it, except recorders."""
    return stem in CALLS or "cord" in stem.replace("record", "")


def app_name(exe):
    """'spotify.exe' -> 'Spotify'"""
    stem = exe[:-4] if exe.lower().endswith(".exe") else exe
    return NICE.get(stem.lower()) or (stem[:1].upper() + stem[1:])[:32]


def owner(pid, procs):
    """The exe a sound belongs to. A program built on Windows' web view plays through it: then it's the program behind it
    (the new Teams is one of those). The same for one made with Python (another Mic Lab, the Beat Lab)."""
    for _ in range(6):
        parent, exe = procs.get(pid, (0, ""))
        low = exe.lower()
        if parent not in procs or not (low == "msedgewebview2.exe" or low in ("pythonw.exe", "python.exe")
                                       and procs[parent][1].lower() not in ("explorer.exe", "cmd.exe", "powershell.exe", "svchost.exe")):
            return exe
        pid = parent
    return exe


def wanted(sessions, procs, me, skip=()):
    """{pid: name} of the programs to share, and the names of all that could be shared."""
    take, names = {}, []
    for pid in sessions:
        exe = owner(pid, procs)
        stem = exe[:-4].lower() if exe.lower().endswith(".exe") else exe.lower()
        if not exe or pid in me or is_call(stem) or stem in PASS_ON:
            continue
        name = app_name(exe)
        if name not in names:
            names.append(name)
        if name not in skip and len(take) < MOST:
            take[pid] = name
    return take, sorted(names, key=str.lower)


class Under:
    """The mix: the music goes under your voice and looks after its own loudness (a user's wish: "so it doesn't be loud"). A
    loud video is turned down to the loudness of a voice, a sudden bang is caught at once, quiet things are left alone. Then your
    volume, a bit less while you talk, and it gives way if both together would still be too loud. The voice stays as it is."""
    DUCK = dsp.undb(-6.0)               # this much quieter while you talk
    LOUD = dsp.Leveler.TARGET_DB        # never louder than your voice, whatever the program plays
    BANG = 10.0                         # dB above that: a single moment can't be more

    def __init__(self):
        self.g, self.room = 0.0, 1.0
        self.pw = 0.0                   # how loud it is (power, over about a second)
        self.held = 1.0

    def tame(self, m):
        dt = BLOCK / SR
        pw = float(np.mean(m * m))
        self.pw += (pw - self.pw) * (1 - np.exp(-dt / (0.3 if pw > self.pw else 3.0)))
        top = dsp.undb(self.LOUD)
        want = min(1.0, top / max(np.sqrt(self.pw), 1e-9), top * dsp.undb(self.BANG) / max(np.sqrt(pw), 1e-9))
        new = want if want < self.held else self.held + (want - self.held) * (1 - np.exp(-dt / 0.5))
        m = m * slope(m, min(self.held, new), new)      # down at once, up slowly
        self.held = new
        return m

    def process(self, y, m, volume, talking, off):
        """y = your voice, m = the music, each with one channel or with left and right."""
        dt = BLOCK / SR
        m = self.tame(m)
        want = 0.0 if off else float(volume) * (self.DUCK if talking else 1.0)
        tau = 0.01 if off else 0.08 if want < self.g else 0.5
        new = self.g + (want - self.g) * (1 - np.exp(-dt / tau))
        if want == 0.0 and new < 1e-4:
            new = 0.0
        m = m * slope(m, self.g, new)
        self.g = new
        ceiling = dsp.undb(dsp.Leveler.CEILING_DB)
        pm, py = float(np.max(np.abs(m))), float(np.max(np.abs(y)))
        need = 1.0 if pm <= 0.0 or pm + py <= ceiling else max(0.0, ceiling - py) / pm
        room = min(need, self.room + (1.0 - self.room) * (1 - np.exp(-dt / 0.2)))
        m = m * slope(m, min(self.room, need), room)      # never above what fits
        self.room = room
        if pm <= 0.0:
            return y
        if y.ndim != m.ndim:
            y, m = (y[:, None], m) if y.ndim == 1 else (y, m[:, None])
        return y + m

# --------------------------------------------------------------------------- Windows' own sound interfaces (COM), by hand
class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, s=None):
        super().__init__()
        if s:
            h = s.replace("-", "")
            self.a, self.b, self.c = int(h[:8], 16), int(h[8:12], 16), int(h[12:16], 16)
            self.d = (ctypes.c_ubyte * 8)(*bytes.fromhex(h[16:]))


class _Format(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", ctypes.c_uint16), ("ch", ctypes.c_uint16), ("rate", ctypes.c_uint32), ("bytes", ctypes.c_uint32),
                ("align", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("extra", ctypes.c_uint16)]


class _Who(ctypes.Structure):                     # AUDIOCLIENT_ACTIVATION_PARAMS
    _fields_ = [("kind", ctypes.c_int), ("pid", ctypes.c_uint32), ("mode", ctypes.c_int)]


class _Blob(ctypes.Structure):                    # PROPVARIANT holding a blob
    _fields_ = [("vt", ctypes.c_uint16), ("r", ctypes.c_uint16 * 3), ("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


class _Process(ctypes.Structure):                 # PROCESSENTRY32W
    _fields_ = [("size", ctypes.c_uint32), ("usage", ctypes.c_uint32), ("pid", ctypes.c_uint32), ("heap", ctypes.c_void_p),
                ("module", ctypes.c_uint32), ("threads", ctypes.c_uint32), ("parent", ctypes.c_uint32), ("pri", ctypes.c_long),
                ("flags", ctypes.c_uint32), ("exe", ctypes.c_wchar * 260)]


ENUM = "BCDE0395-E52F-467C-8E3D-C4579291692E"
I_ENUM = "A95664D2-9614-4F35-A746-DE8DB63617E6"
I_SESSIONS = "77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"
I_CONTROL2 = "BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"
I_CLIENT = "1CB9AD4C-DBFA-4C32-B178-C2F568A703B2"
I_CAPTURE = "C8ADBD64-E71E-48A0-A4DE-185C395CD317"
I_UNKNOWN = "00000000-0000-0000-C000-000000000046"
I_HANDLER = "41D949AB-9862-444A-80F6-C261334DA5EB"
I_AGILE = "94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90"
LOOPBACK, EVENTS, CONVERT = 0x00020000, 0x00040000, 0x80000000 | 0x08000000


def _call(p, slot, *args, types=()):
    """Method number `slot` of the COM object p."""
    table = ctypes.cast(p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[slot])(p, *args)


def _ok(hr, what):
    if hr < 0:
        raise OSError("%s: 0x%08X" % (what, hr & 0xFFFFFFFF))


def _release(p):
    if p:
        _call(p, 2)


def _processes():
    """{pid: (parent, exe)}"""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Process)]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.CreateToolhelp32Snapshot(2, 0)
    e, out = _Process(), {}
    e.size = ctypes.sizeof(e)
    try:
        go = k.Process32FirstW(h, ctypes.byref(e))
        while go:
            out[e.pid] = (e.parent, e.exe)
            go = k.Process32NextW(h, ctypes.byref(e))
    finally:
        k.CloseHandle(h)
    return out


def _playing():
    """The process ids that are playing something right now, on any speaker or headphones."""
    P, I = ctypes.c_void_p, ctypes.c_int
    PP = ctypes.POINTER(P)
    en, pids = P(), []
    _ok(ctypes.windll.ole32.CoCreateInstance(ctypes.byref(GUID(ENUM)), None, 23, ctypes.byref(GUID(I_ENUM)), ctypes.byref(en)), "devices")
    col = P()
    try:
        _ok(_call(en, 3, 0, 1, ctypes.byref(col), types=(I, ctypes.c_uint32, PP)), "speakers")
        n = ctypes.c_uint32()
        _call(col, 3, ctypes.byref(n), types=(P,))
        for i in range(n.value):
            dev, man, ses, cnt = P(), P(), P(), I()
            try:
                if _call(col, 4, i, ctypes.byref(dev), types=(ctypes.c_uint32, PP)) < 0 \
                        or _call(dev, 3, ctypes.byref(GUID(I_SESSIONS)), 23, None, ctypes.byref(man), types=(P, ctypes.c_uint32, P, PP)) < 0 \
                        or _call(man, 5, ctypes.byref(ses), types=(PP,)) < 0:
                    continue
                _call(ses, 3, ctypes.byref(cnt), types=(P,))
                for j in range(cnt.value):
                    c, c2, state, pid = P(), P(), I(), ctypes.c_uint32()
                    try:
                        if _call(ses, 4, j, ctypes.byref(c), types=(I, PP)) < 0:
                            continue
                        _call(c, 3, ctypes.byref(state), types=(P,))
                        if state.value != 1 or _call(c, 0, ctypes.byref(GUID(I_CONTROL2)), ctypes.byref(c2), types=(P, PP)) < 0:
                            continue
                        _call(c2, 14, ctypes.byref(pid), types=(P,))
                        if pid.value and pid.value not in pids:
                            pids.append(pid.value)
                    finally:
                        _release(c2)
                        _release(c)
            finally:
                for p in (ses, man, dev):
                    _release(p)
    finally:
        _release(col)
        _release(en)
    return pids


class _Answer:
    """The little COM object Windows calls when a recording is ready (it has to be one that any thread may call)."""

    def __init__(self):
        self.done = threading.Event()
        P = ctypes.c_void_p
        ids = [bytes(GUID(x)) for x in (I_UNKNOWN, I_HANDLER, I_AGILE)]

        def query(this, iid, out):
            ok = ctypes.string_at(iid, 16) in ids
            ctypes.cast(out, ctypes.POINTER(P))[0] = this if ok else None
            return 0 if ok else -2147467262                                  # E_NOINTERFACE

        def called(this, op):
            self.done.set()
            return 0
        self.keep = (ctypes.WINFUNCTYPE(ctypes.c_long, P, P, P)(query), ctypes.WINFUNCTYPE(ctypes.c_ulong, P)(lambda t: 2),
                     ctypes.WINFUNCTYPE(ctypes.c_ulong, P)(lambda t: 1), ctypes.WINFUNCTYPE(ctypes.c_long, P, P)(called))
        self.table = (P * 4)(*[ctypes.cast(f, P) for f in self.keep])
        self.obj = P(ctypes.addressof(self.table))
        self.ptr = ctypes.byref(self.obj)


_waiting = []                             # an answer that never came must stay alive: Windows still has its address


def _open(pid):
    """A recording of one program (and its helpers): the IAudioClient."""
    P = ctypes.c_void_p
    who = _Who(1, pid, 0)                                                    # process loopback, this process and its children
    blob = _Blob(vt=65, size=ctypes.sizeof(who), data=ctypes.addressof(who))
    act = ctypes.WinDLL("mmdevapi").ActivateAudioInterfaceAsync
    act.restype, act.argtypes = ctypes.c_long, [ctypes.c_wchar_p, P, P, P, P]
    ans, op = _Answer(), P()
    _waiting.append((ans, who, blob))
    _ok(act("VAD\\Process_Loopback", ctypes.byref(GUID(I_CLIENT)), ctypes.byref(blob), ans.ptr, ctypes.byref(op)), "recording")
    try:
        if not ans.done.wait(5.0):
            raise OSError("recording: no answer")
        hr, client = ctypes.c_long(), P()
        _ok(_call(op, 3, ctypes.byref(hr), ctypes.byref(client), types=(P, P)), "recording")
        _ok(hr.value, "recording")
        _waiting.pop()
        return client
    finally:
        _release(op)


class Source:
    """One program's sound, on its way into the mix."""

    def __init__(self, pid, name, log):
        self.pid, self.name, self.log = pid, name, log
        self.fifo = Fifo(4)                                                  # its clock isn't the mic's: the cushion evens that out
        self.stop = False
        self.failed = ""
        self.thread = threading.Thread(target=self._run, daemon=True, name="pcsound")
        self.thread.start()

    def _run(self):
        client = cap = ev = None
        k = ctypes.windll.kernel32
        k.CreateEventW.restype = ctypes.c_void_p
        k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        P, U = ctypes.c_void_p, ctypes.c_uint32
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        try:
            client = _open(self.pid)
            f = _Format(3, 2, SR, SR * 8, 8, 32, 0)                          # float, stereo, 48 kHz
            _ok(_call(client, 3, 0, LOOPBACK | EVENTS | CONVERT, 2000000, 0, ctypes.byref(f), None,
                      types=(ctypes.c_int, U, ctypes.c_longlong, ctypes.c_longlong, P, P)), "format")
            ev = k.CreateEventW(None, False, False, None)
            _ok(_call(client, 13, ev, types=(P,)), "event")
            cap = P()
            _ok(_call(client, 14, ctypes.byref(GUID(I_CAPTURE)), ctypes.byref(cap), types=(P, P)), "reader")
            _ok(_call(client, 10), "start")
            data, n, flags = P(), U(), U()
            while not self.stop:
                k.WaitForSingleObject(ev, 200)
                while not self.stop:
                    _ok(_call(cap, 5, ctypes.byref(n), types=(P,)), "read")
                    if not n.value:
                        break
                    _ok(_call(cap, 3, ctypes.byref(data), ctypes.byref(n), ctypes.byref(flags), None, None, types=(P, P, P, P, P)), "read")
                    if n.value:
                        if flags.value & 2 or not data.value:                # Windows says: silence
                            x = np.zeros((n.value, 2), np.float32)
                        else:
                            x = np.ctypeslib.as_array(ctypes.cast(data, ctypes.POINTER(ctypes.c_float)), (n.value, 2))
                            x = np.clip(np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0), -1.0, 1.0)
                        _call(cap, 4, n.value, types=(U,))
                        self.fifo.write(x)
            _call(client, 11)
        except Exception as e:
            self.failed = str(e)[:120] or "failed"
            self.log("pc sound: %s can't be shared (%s)" % (self.name, self.failed))
        finally:
            _release(cap)
            _release(client)
            if ev:
                k.CloseHandle(ev)
            ctypes.windll.ole32.CoUninitialize()


class PcSound:
    def __init__(self, log=print, me=None):
        self.log = log
        self.me = me or {os.getpid()}
        self.on = False
        self.error = ""                   # "old_windows" / "failed"
        self.apps = []                    # what could be shared right now
        self.skip = ()                    # what you switched off
        self.sources = {}
        self.under = Under()
        self.level = -90.0
        self.gen = 0

    def set(self, on, skip=()):
        self.skip = tuple(skip)
        if on == self.on:
            return
        self.on, self.error = on, ""
        self.gen += 1
        if on:
            self.log("pc sound: on")
            threading.Thread(target=self._watch, args=(self.gen,), daemon=True, name="pcsound-list").start()
        else:
            self.log("pc sound: off")

    def _watch(self, gen):
        if sys.platform != "win32" or sys.getwindowsversion().build < 19041:
            self.error, self.on = "old_windows", False
            return
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        bad = {}
        try:
            while self.on and gen == self.gen:
                try:
                    procs = _processes()
                    take, self.apps = wanted(_playing(), procs, self.me, self.skip)
                    now = dict(self.sources)
                    for pid, s in list(now.items()):
                        # a program that is only pausing stays (it starts again without a hiccup); gone, switched off or broken: out
                        if s.failed:
                            bad[pid] = time.monotonic() + 20.0
                        if pid not in procs or s.name in self.skip or s.failed:
                            now.pop(pid).stop = True
                    for pid, name in take.items():
                        if pid not in now and len(now) >= MOST:               # full: a program that's silent now makes room
                            quiet = next((q for q in now if q not in take), None)
                            if quiet is None:
                                break
                            now.pop(quiet).stop = True
                        if pid not in now and bad.get(pid, 0) < time.monotonic():
                            now[pid] = Source(pid, name, self.log)
                    self.sources = now
                    self.error = "failed" if take and not now else ""
                except Exception as e:
                    if self.error != "failed":
                        self.log("pc sound: %r" % (e,))
                    self.error = "failed"
                for _ in range(10):
                    if not self.on or gen != self.gen:
                        break
                    time.sleep(0.1)
        finally:
            ctypes.windll.ole32.CoUninitialize()

    def busy(self):
        """Does the sound thread have to do anything?"""
        return self.on or bool(self.sources) or self.under.g > 0.0

    def mix(self, y, volume, talking, muted):
        """Your voice y with the PC's sound under it (called for every block while busy)."""
        m = np.zeros((len(y), 2), np.float32)
        for s in list(self.sources.values()):
            x = s.fifo.read(len(y))
            m += x if x.ndim == 2 else x[:, None]                              # (one channel: nothing has arrived yet)
        out = self.under.process(y, m, volume, talking, muted or not self.on)
        if not self.on and self.under.g == 0.0 and self.sources:              # faded out: now it can go
            old, self.sources = self.sources, {}
            for s in old.values():
                s.stop = True
        self.level = dsp.db(float(np.sqrt(np.mean(m * m))))
        return out

    def state(self):
        return {"on": self.on, "error": self.error, "apps": [{"name": n, "on": n not in self.skip} for n in self.apps] if self.on else []}
