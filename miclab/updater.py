"""Installing a new version by itself (30 Dec, a user's wish: "make it self update, as an option").

What happens, in this order - and nothing of it unless you click "Update now" or switched the automatic updates on:
  1. fetch()   the release's own zip from this project's GitHub page (about 250 KB), checked against the size and the
               SHA-256 fingerprint GitHub gives for it
  2. unpack()  into user/update, only files that belong in there
  3. build()   the new version's Setup, with the C# compiler that comes with Windows - exactly what Setup.bat does
  4. start()   that Setup with "/update": it closes the Mic Lab, keeps a copy of the old version, installs the new one,
               tests it, and opens it again. If anything goes wrong it puts the old version back.
"""
import hashlib
import os
import re
import shutil
import subprocess
import urllib.request
import zipfile

ZIP = "MooNxShaDoOWs-Mic-Lab-Setup.zip"
FOLDER = "MooNxShaDoOWs-Mic-Lab"
MOST = 20 << 20                         # a release zip is a quarter of a MB; anything huge isn't ours
MOST_UNPACKED = 100 << 20


def asset(release, repo):
    """The Setup zip in GitHub's answer: {"url", "size", "sha"} - or None when it can't be checked."""
    for a in release.get("assets") or []:
        try:
            url, size, sha = str(a["browser_download_url"]), int(a["size"]), str(a.get("digest") or "")
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if a.get("name") == ZIP and url.startswith("https://github.com/%s/releases/download/" % repo) and 0 < size <= MOST \
                and re.fullmatch(r"sha256:[0-9a-f]{64}", sha):
            return {"url": url, "size": size, "sha": sha[7:]}
    return None


class _OnlyHttps(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise ValueError("redirected to something that isn't https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, agent):
    return urllib.request.build_opener(_OnlyHttps).open(urllib.request.Request(url, headers={"User-Agent": agent}), timeout=20)


def right(path, a):
    """Is this exactly the file GitHub described?"""
    try:
        if os.path.getsize(path) != a["size"]:
            return False
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest() == a["sha"]
    except OSError:
        return False


def fetch(a, path, agent="MicLab", progress=None):
    if right(path, a):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part, got = path + ".part", 0
    with _open(a["url"], agent) as r, open(part, "wb") as f:
        while True:
            b = r.read(65536)
            if not b:
                break
            got += len(b)
            if got > a["size"]:
                raise ValueError("the download is bigger than it should be")
            f.write(b)
            if progress:
                progress(int(100 * got / a["size"]))
    if not right(part, a):
        os.remove(part)
        raise ValueError("the download didn't match its fingerprint")
    os.replace(part, path)
    return path


def unpack(path, to, version):
    """The new version's folder - or ValueError if the zip isn't what it should be."""
    shutil.rmtree(to, ignore_errors=True)
    root = os.path.realpath(to)
    with zipfile.ZipFile(path) as z:
        items = z.infolist()
        if sum(i.file_size for i in items) > MOST_UNPACKED:
            raise ValueError("the zip is too big")
        for i in items:
            n = i.filename
            if not n.startswith(FOLDER + "/") or "\\" in n or ":" in n or ".." in n.split("/") \
                    or not os.path.realpath(os.path.join(root, n)).startswith(root + os.sep):
                raise ValueError("a file in the zip doesn't belong there")
        z.extractall(root)
    new = os.path.join(root, FOLDER)
    for need in ("Setup.bat", "icon.ico", os.path.join("installer", "Setup.cs"), os.path.join("miclab", "app.py")):
        if not os.path.isfile(os.path.join(new, need)):
            raise ValueError("%s is missing in the zip" % need)
    with open(os.path.join(new, "miclab", "app.py"), encoding="utf-8") as f:
        m = re.search(r'^VERSION = "([^"]+)"', f.read(), re.M)
    if not m or m.group(1) != version:
        raise ValueError("the zip has version %s inside, not %s" % (m.group(1) if m else "?", version))
    with open(os.path.join(new, "installer", "Setup.cs"), encoding="utf-8") as f:
        if '"/update"' not in f.read():
            raise ValueError("that version's Setup can't update by itself")
    return new


def compiler():
    win = os.environ.get("WINDIR") or r"C:\Windows"
    for fw in ("Framework64", "Framework"):
        p = os.path.join(win, "Microsoft.NET", fw, "v4.0.30319", "csc.exe")
        if os.path.exists(p):
            return p
    raise ValueError("the C# compiler that comes with Windows isn't here")


REFS = ("System.Windows.Forms.dll", "System.Drawing.dll", "System.dll", "System.IO.Compression.dll", "System.IO.Compression.FileSystem.dll")


def build(new):
    """Setup.exe, built like Setup.bat does it."""
    exe = os.path.join(new, "Setup.exe")
    r = subprocess.run([compiler(), "/nologo", "/target:winexe", "/optimize+", "/out:" + exe, "/win32icon:" + os.path.join(new, "icon.ico")]
                       + ["/r:" + x for x in REFS] + [os.path.join(new, "installer", "Setup.cs")],
                       cwd=new, capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode or not os.path.exists(exe):
        raise ValueError("Setup couldn't be prepared: %s" % (r.stdout + r.stderr).decode("utf-8", "replace")[:400])
    return exe


def result(folder):
    """What the last update left: (worked, version, message) or None."""
    try:
        with open(os.path.join(folder, "result.txt"), encoding="utf-8-sig") as f:
            p = f.read().strip().split("|", 2)
        return p[0] == "ok", p[1], p[2] if len(p) > 2 else ""
    except (OSError, IndexError, UnicodeDecodeError):
        return None
