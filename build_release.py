# -*- coding: utf-8 -*-
"""One-click portable release builder for ZenBox."""
import os, shutil, subprocess, sys, zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, "dist")
OUT = os.path.join(ROOT, "release_out")
VERSION = "v1.0.0"

def main():
    pyi = os.path.join(ROOT, ".venv", "Scripts", "pyinstaller.exe")
    if not os.path.isfile(pyi):
        pyi = "pyinstaller"
    cmd = [
        pyi, "--noconfirm", "--clean", "--windowed",
        "--name", "ZenBox",
        "--add-data", f"{os.path.join(ROOT, 'assets')};assets",
        "--add-data", f"{os.path.join(ROOT, 'icons')};icons",
        "--add-binary", f"{os.path.join(ROOT, 'bin', '7z.exe')};bin",
        "--add-binary", f"{os.path.join(ROOT, 'bin', '7z.dll')};bin",
        "--add-binary", f"{os.path.join(ROOT, 'bin', 'texconv.exe')};bin",
        os.path.join(ROOT, "app.py"),
    ]
    subprocess.run(cmd, cwd=ROOT, check=True)
    os.makedirs(OUT, exist_ok=True)
    zip_path = os.path.join(OUT, f"ZenBox_{VERSION}_Windows_x64.zip")
    src_dir = os.path.join(DIST, "ZenBox")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for r, _, fs in os.walk(src_dir):
            for fn in fs:
                fp = os.path.join(r, fn)
                arc = os.path.join("ZenBox", os.path.relpath(fp, src_dir))
                zf.write(fp, arc)
        for doc in ("README.md", "LICENSE"):
            dp = os.path.join(ROOT, doc)
            if os.path.isfile(dp):
                zf.write(dp, os.path.join("ZenBox", doc))
    print(f"Built portable release -> {zip_path}")

if __name__ == "__main__":
    main()
