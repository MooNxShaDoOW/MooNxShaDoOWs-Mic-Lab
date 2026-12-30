"""The keys that work inside games (30 Dec): one mutes, one switches the PC's sound on and off.

It uses Windows' own shortcut keys (RegisterHotKey): nothing is put into the game and no typing is read - Windows only
tells the Mic Lab "that one key was pressed". It costs nothing while you don't press it (the thread sleeps)."""
import sys
import threading
import time

MODS = {"Ctrl": 0x2, "Alt": 0x1, "Shift": 0x4}
NOREPEAT = 0x4000
# keys that are fine alone: no game or program types with them
SOLO = {"Pause": 0x13, "ScrollLock": 0x91, "Insert": 0x2D, "Home": 0x24, "End": 0x23, "PageUp": 0x21, "PageDown": 0x22,
        "NumpadMultiply": 0x6A, "NumpadAdd": 0x6B, "NumpadSubtract": 0x6D, "NumpadDecimal": 0x6E, "NumpadDivide": 0x6F}
SOLO.update({"F%d" % i: 0x6F + i for i in range(1, 25)})
SOLO.update({"Numpad%d" % i: 0x60 + i for i in range(10)})
# letters and numbers only together with Ctrl or Alt - alone they would stop working everywhere else
WITH = {"Key" + c: ord(c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
WITH.update({"Digit%d" % i: 0x30 + i for i in range(10)})
WITH.update({"Backquote": 0xC0, "Minus": 0xBD, "Equal": 0xBB, "BracketLeft": 0xDB, "BracketRight": 0xDD, "Backslash": 0xDC,
             "Semicolon": 0xBA, "Quote": 0xDE, "Comma": 0xBC, "Period": 0xBE, "Slash": 0xBF})
# Windows (or every program) needs these itself
TAKEN = {"F12", "Alt+F4", "Ctrl+Pause", "Ctrl+ScrollLock"} | {"Ctrl+Key" + c for c in "ACVXZYS"}


def parse(text):
    """'Ctrl+Shift+KeyM' -> (modifiers, key number, tidy text), or None when it can't be a mute key."""
    if not isinstance(text, str) or len(text) > 60:
        return None
    *mods, key = text.split("+")
    if any(m not in MODS for m in mods) or len(set(mods)) != len(mods):
        return None
    tidy = "+".join([m for m in MODS if m in mods] + [key])
    if tidy in TAKEN:
        return None
    if key in WITH:
        if "Ctrl" not in mods and "Alt" not in mods:
            return None
        vk = WITH[key]
    elif key in SOLO:
        vk = SOLO[key]
    else:
        return None
    return sum(MODS[m] for m in mods), vk, tidy


class Hotkey:
    """down() / up() are called on this thread. hold=False: only down(). ok: Windows gave us the key."""
    WM_HOTKEY, WM_APP = 0x0312, 0x8000
    TAIL = 0.25                                   # after letting go: the end of the last word still gets through

    def __init__(self, down, up, changed, log=print, name="mute key"):
        self.down, self.up, self.changed, self.log, self.name = down, up, changed, log, name
        self.want, self.hold, self.avoid = "", False, ""
        self.ok, self.error = False, ""
        self.paused_until = 0.0
        self.asking = False                       # a key is being chosen or changed: "hold to talk" stays muted meanwhile
        self.extra = []
        self.tid = 0
        self.ready = threading.Event()
        if sys.platform == "win32":
            threading.Thread(target=self._run, daemon=True, name="hotkey").start()
            self.ready.wait(2.0)

    def set(self, text, hold, avoid=""):
        """avoid: what the Mic Lab's other key uses (Ctrl+F8 there, F8 here: then F8 with Ctrl held is left to that one)."""
        if (text, hold, avoid) != (self.want, self.hold, self.avoid) or self.paused_until:
            self.want, self.hold, self.avoid, self.paused_until = text, hold, avoid, 0.0
            self._poke()

    def listen(self, on):
        """The window is asking for a new key: let go of the old one meanwhile, so it can be pressed too."""
        self.paused_until = time.monotonic() + 15.0 if on else 0.0
        self._poke()
        if on:
            t = threading.Timer(15.5, self._poke)          # in case the window was closed halfway
            t.daemon = True
            t.start()

    def _poke(self):
        if self.tid:
            self.asking = True
            self.u.PostThreadMessageW(self.tid, self.WM_APP, 0, 0)

    def _register(self):
        if self.ok:
            self.u.UnregisterHotKey(None, 1)
        for i in self.extra:
            self.u.UnregisterHotKey(None, i)
        self.ok, self.error, self.extra = False, "", []
        key = parse(self.want) if self.want else None
        if time.monotonic() >= self.paused_until:
            self.paused_until = 0.0
            if key and self.hold and key[1] == SOLO["Pause"]:
                self.error = "pause"                                  # keyboards say "let go" at once: it can't be held
                self.log("%s: Pause can't be held down" % self.name)
            elif key:
                for wait in (0.0, 0.04, 0.08):                        # our other key may be letting go of it right now
                    time.sleep(wait)
                    self.ok = bool(self.u.RegisterHotKey(None, 1, key[0] | NOREPEAT, key[1]))
                    if self.ok:
                        break
                self.error = "" if self.ok else "taken"
                self.log("%s: %s %s" % (self.name, self.want, "on" if self.ok else "is used by another program"))
                if self.ok and not key[0]:                            # a key alone has to work while you run (Shift) or
                    for m in range(1, 8):                             # crouch (Ctrl) in a game too
                        name = "+".join([k for k in MODS if MODS[k] & m] + [key[2]])
                        if name not in TAKEN and name != self.avoid and self.u.RegisterHotKey(None, 1 + m, m | NOREPEAT, key[1]):
                            self.extra.append(1 + m)
            self.asking = False
        self.changed()

    def _pressed(self, vk):
        return bool(self.u.GetAsyncKeyState(vk) & 0x8000)

    def _held(self, vk, more):
        """Waits until the key is let go (and stays so for a moment). more(): takes away one "pressed" message, if any."""
        last = time.monotonic()
        while True:
            again = False
            while more():
                again = True                                      # pressed again meanwhile: that is all one hold
            if again or self._pressed(vk):
                last = time.monotonic()
            elif time.monotonic() - last >= self.TAIL:
                return
            time.sleep(0.01)

    def _run(self):
        import ctypes
        from ctypes import wintypes
        self.u = u = ctypes.WinDLL("user32", use_last_error=True)
        u.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        u.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        u.GetAsyncKeyState.restype = ctypes.c_short
        msg = wintypes.MSG()
        u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)              # gives this thread its message queue
        self.tid = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        self.ready.set()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            try:
                if msg.message == self.WM_APP:
                    self._register()
                elif msg.message == self.WM_HOTKEY and self.ok:
                    key = parse(self.want)
                    self.down()
                    if self.hold and key:
                        self._held(key[1], lambda: u.PeekMessageW(ctypes.byref(msg), None, self.WM_HOTKEY, self.WM_HOTKEY, 1))
                        self.up()
            except Exception as e:
                self.log("%s: %r" % (self.name, e))
