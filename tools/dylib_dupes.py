"""Libraries with the same name in two packages of Afterwedd.app (v8.1.2).

PyInstaller keeps ONE copy of a library name at the top of Contents/Frameworks (a link into one package's .dylibs)
and every library that asks for "@rpath/<name>" gets THAT copy. In v8.1.0 / v8.1.1 libharfbuzz.0.dylib was taken
from PyAV (built without FreeType) while OpenCV's own libraries need hb_ft_font_create: "import cv2" failed on every
Mac ("Symbol not found: _hb_ft_font_create"), so face recognition, covers, Screen grabs, Postcards and Reels were off.

For every such name this reads which symbols the libraries of the bundle really take from it (nm -m -u) and which
symbols each copy gives (nm -gU), and points the top link (Frameworks and Resources) to a copy that gives all of them.
When no copy gives everything the build stops with the list of what is missing.

    python tools/dylib_dupes.py dist/Afterwedd.app          (macOS only: needs nm and otool)
"""
import os
import subprocess
import sys


def run(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def macho(p):
    try:
        with open(p, "rb") as f:
            m = f.read(4)
        return m in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca")
    except OSError:
        return False


def leaf(name):
    """libharfbuzz.0.dylib -> libharfbuzz (how nm -m names the library a symbol comes from)."""
    return name.split(".")[0]


def main(app):
    fw = os.path.realpath(os.path.join(app, "Contents", "Frameworks"))
    res = os.path.realpath(os.path.join(app, "Contents", "Resources"))
    files = []
    for d, dirs, fs in os.walk(fw):
        for f in fs:
            p = os.path.join(d, f)
            if not os.path.islink(p) and macho(p):
                files.append(p)
    by_name = {}
    for p in files:
        by_name.setdefault(os.path.basename(p), []).append(p)
    deps = {p: run("otool", "-L", p) for p in files}
    bad, fixed = [], []
    for name, copies in sorted(by_name.items()):
        top = os.path.join(fw, name)
        if len(copies) < 2 or not os.path.islink(top):
            continue
        users = [p for p in files if p not in copies and ("/" + name + " ") in deps[p]]
        need = set()
        tag = f"(from {leaf(name)})"
        for u in users:
            for line in run("nm", "-m", "-u", u).splitlines():
                t = line.split()
                if tag in line and "external" in t and t.index("external") + 1 < len(t):
                    need.add(t[t.index("external") + 1])
        gives = {}
        for c in copies:
            gives[c] = {ln.split()[-1] for ln in run("nm", "-gU", c).splitlines() if ln.strip()}
        cur = os.path.realpath(top)
        ok = [c for c in copies if need <= gives[c]]
        print(f"{name}: {len(copies)} copies, {len(users)} libraries use it, {len(need)} symbols needed")
        for c in copies:
            miss = need - gives[c]
            print(f"   {os.path.relpath(c, fw)}: {'gives every symbol' if not miss else str(len(miss)) + ' missing, e.g. ' + ', '.join(sorted(miss)[:4])}")
        if not ok:
            bad.append(name)
            continue
        if cur in ok:
            continue
        pick = ok[0]
        rel = os.path.relpath(pick, fw)
        for base in (fw, res):
            link = os.path.join(base, name)
            if os.path.islink(link):
                target = rel if base == fw else os.path.relpath(pick, base)
                os.unlink(link)
                os.symlink(target, link)
        fixed.append(f"{name} -> {rel}")
    for f in fixed:
        print("relinked:", f)
    if bad:
        print("NO copy gives every symbol for:", ", ".join(bad))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
