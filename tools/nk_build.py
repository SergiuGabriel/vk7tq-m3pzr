"""Build machine only: compiles every app module to machine code with Nuitka (--module), then deletes its source.

After tools/unlock.py the app source sits in the repo folder. This script
  1. writes pyi_hidden.txt = one --hidden-import per module the app imports (PyInstaller cannot look inside compiled
     modules, so it is told what they need), the app's own modules included;
  2. compiles each module into a native extension (app.cpython-312-darwin.so / app.cp312-win_amd64.pyd), several at a
     time, the biggest first;
  3. puts the extensions where the .py files were and DELETES the .py files, so PyInstaller bundles machine code only.
Any module that does not compile stops the build.
"""
import ast
import glob
import importlib.machinery
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

KEEP = {"main.py", "make_icons.py"}
NOT_HIDDEN = {"__future__", "PySide6.QtWebEngineCore", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.Qt3DCore", "torch"}


def app_modules(root="."):
    return sorted(f for f in os.listdir(root) if f.endswith(".py") and f not in KEEP)


def imports_of(path):
    out = set()
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out.update(a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            out.add(n.module)
            for a in n.names:                        # "from PySide6 import QtCore" imports a submodule
                if a.name != "*" and a.name[:1].isupper() and n.module in ("PySide6",):
                    out.add(n.module + "." + a.name)
    return out


def main(root="."):
    os.chdir(root)
    mods = app_modules()
    if not mods:
        raise SystemExit("nk_build: no app source here (run tools/unlock.py first)")
    hidden = set()
    for m in mods:
        hidden |= imports_of(m)
    hidden |= {m[:-3] for m in mods}
    with open("app_modules.txt", "w", newline="\n") as f:    # for tools/bundle_check.py after PyInstaller
        f.write("\n".join(m[:-3] for m in mods) + "\n")
    hidden = sorted(h for h in hidden if h not in NOT_HIDDEN and not h.startswith("tools"))
    with open("pyi_hidden.txt", "w", newline="\n") as f:     # one line: read by $(cat ...) in bash, also on Windows
        f.write(" ".join("--hidden-import=" + h for h in hidden) + "\n")
    print(f"nk_build: {len(mods)} modules, {len(hidden)} imports for PyInstaller")

    out = "_nk"
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    order = sorted(mods, key=os.path.getsize, reverse=True)

    def one(m):
        log = os.path.join(out, m + ".log")
        with open(log, "w") as lf:
            r = subprocess.run([sys.executable, "-m", "nuitka", "--mode=module", m, "--output-dir=" + out, "--remove-output",
                                "--no-pyi-file", "--assume-yes-for-downloads", "--quiet"], stdout=lf, stderr=subprocess.STDOUT)
        return m, r.returncode, log

    bad = []
    # the smallest module first and alone: Nuitka downloads its helpers (ccache...) once, not 3 at a time
    # (measured on the Intel Mac runner: two parallel downloads of ccache -> "need 'ccache'" and a failed module)
    first = order.pop()
    for m, rc, log in [one(first)] + list(ThreadPoolExecutor(max(2, os.cpu_count() or 2)).map(one, order)):
        if rc:                                       # once more alone before giving up
            m, rc, log = one(m)
        print(f"  {m}: {'ok' if rc == 0 else 'FAILED'}", flush=True)
        if rc:
            bad.append(m)
            print(open(log, encoding="utf-8", errors="replace").read()[-3000:])
    if bad:
        raise SystemExit("nk_build: did not compile: " + ", ".join(bad))
    sfx = importlib.machinery.EXTENSION_SUFFIXES
    for m in mods:
        stem = m[:-3]
        built = [p for p in glob.glob(os.path.join(out, stem + ".*")) if any(p.endswith(s) for s in sfx)]
        if len(built) != 1:
            raise SystemExit(f"nk_build: no extension for {m}: {os.listdir(out)}")
        shutil.move(built[0], os.path.basename(built[0]))
        os.remove(m)                                  # no source goes into the app
    shutil.rmtree(out, ignore_errors=True)
    shutil.rmtree("__pycache__", ignore_errors=True)
    left = [m for m in mods if os.path.exists(m)]
    if left:
        raise SystemExit("nk_build: source still here: " + ", ".join(left))
    print("nk_build: every module is machine code, no source left")


if __name__ == "__main__":
    main(*sys.argv[1:])
