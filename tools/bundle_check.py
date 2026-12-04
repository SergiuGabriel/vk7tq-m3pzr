"""Build machine only, after PyInstaller: the app inside the bundle must be machine code only.

Fails when any app module is found as Python bytecode in the bundle's archive (PYZ) or as a .py / .pyc file, or when
its compiled extension (.so / .pyd) is missing.
"""
import glob
import os
import subprocess
import sys


def main(exe, folder):
    mods = [m.strip() for m in open("app_modules.txt") if m.strip()]
    out = subprocess.run(["pyi-archive_viewer", "-r", "-b", exe], capture_output=True, text=True).stdout
    names = {ln.strip() for ln in out.splitlines() if ln.startswith(" ")}
    if len(names) < 50:
        raise SystemExit("bundle_check: could not read the bundle's archive:\n" + out[-2000:])
    bad = [m for m in mods if m in names]
    paths = glob.glob(os.path.join(folder, "**", "*"), recursive=True)
    is_ext = lambda p: p.endswith((".so", ".pyd"))
    # where the app's modules live = the folder(s) of app.* (a name no library uses); other folders are libraries'
    # (av/container/core.so, faster_whisper/transcribe.py are not ours)
    roots = {os.path.dirname(p) for p in paths if is_ext(p) and os.path.basename(p).split(".")[0] == "app"}
    if not roots:
        raise SystemExit("bundle_check: the app module (app.*.so / .pyd) is not in the bundle")
    top = [p for p in paths if os.path.dirname(p) in roots]
    ext = {os.path.basename(p).split(".")[0] for p in top if is_ext(p)}
    src = [p for p in top if os.path.basename(p).split(".")[0] in mods and p.endswith((".py", ".pyc"))]
    missing = [m for m in mods if m not in ext]
    if bad or src or missing:
        raise SystemExit(f"bundle_check: bytecode {bad}, source files {src}, no machine code for {missing}")
    print(f"bundle_check: {len(mods)} app modules, all machine code; none as Python code in the bundle")


if __name__ == "__main__":
    main(*sys.argv[1:])
