"""Builds the release download: dist/MooNxShaDoOWs-Mic-Lab-Setup.zip (small - the voice cleaner model is fetched by
Setup from this repository, pinned and fingerprint-checked).   python installer/make_zip.py"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "MooNxShaDoOWs-Mic-Lab"
FILES = ["Setup.bat", "installer/Setup.cs", "icon.ico", "LICENSE", "CREDITS.md", "README.md", "GUIDE.md", "GUIDE.ar.md",
         "models/DeepFilterNet-LICENSE-APACHE.txt", "models/DeepFilterNet-LICENSE-MIT.txt"]
DIRS = ["miclab", "launcher"]
SKIP_DIRS = {"__pycache__", "user", "runtime"}


def members():
    out = list(FILES)
    for d in DIRS:
        for base, dirs, files in os.walk(os.path.join(ROOT, d)):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            for f in sorted(files):
                if not f.endswith((".pyc", ".pyo")):
                    out.append(os.path.relpath(os.path.join(base, f), ROOT).replace(os.sep, "/"))
    return out


def build(out_dir=None):
    out_dir = out_dir or os.path.join(ROOT, "dist")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, NAME + "-Setup.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in members():
            z.write(os.path.join(ROOT, rel), NAME + "/" + rel)
    return path


if __name__ == "__main__":
    p = build(sys.argv[1] if len(sys.argv) > 1 else None)
    print(p, os.path.getsize(p), "bytes")
