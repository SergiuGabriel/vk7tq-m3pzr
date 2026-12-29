"""Build machine only: what the Upscaler needs beside Python. On a Mac: native/awup (Core ML: Neural Engine + graphics chip) from native/awup.mm,
which comes out of the encrypted source and is deleted after it. On Windows: ort_card = ONNX Runtime with DirectML (every DirectX 12 graphics card),
in a folder of its own beside the normal one (upcard.py loads it in its own process). No secret inside."""
import glob
import os
import platform
import shutil
import subprocess
import sys
import zipfile

CARD = "onnxruntime-directml==1.24.4"           # MIT; DirectML.dll inside it: Microsoft's redistributable
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def mac():
    out, src = os.path.join(ROOT, "native", "awup"), os.path.join(ROOT, "native", "awup.mm")
    arch = (os.environ.get("AWUP_ARCH") or platform.machine()).split()
    subprocess.run(["clang++", "-std=c++17", "-O3", "-fobjc-arc", "-Wall", "-mmacosx-version-min=14.0"] + [q for a in arch for q in ("-arch", a)] +
                   [q for f in ("Foundation", "CoreML", "CoreVideo", "IOSurface", "Metal") for q in ("-framework", f)] + ["-o", out, src], check=True)
    if "--keep" not in sys.argv:
        os.remove(src)
    print("native/awup:", os.path.getsize(out), "bytes,", *arch)


def windows():
    w, d = os.path.join(ROOT, "card_wheel"), os.path.join(ROOT, "ort_card")
    subprocess.run([sys.executable, "-m", "pip", "download", "--no-deps", "--only-binary=:all:", "-d", w, CARD], check=True)
    shutil.rmtree(d, ignore_errors=True)
    with zipfile.ZipFile(glob.glob(os.path.join(w, "*.whl"))[0]) as z:
        z.extractall(d)
    for q in ("transformers", "tools", "quantization", "datasets", "backend"):          # nothing of these is used
        shutil.rmtree(os.path.join(d, "onnxruntime", q), ignore_errors=True)
    n = sum(os.path.getsize(f) for f in glob.glob(os.path.join(d, "**", "*"), recursive=True) if os.path.isfile(f))
    names = {os.path.basename(f).lower() for f in glob.glob(os.path.join(d, "onnxruntime", "capi", "*"))}
    if not {"directml.dll", "onnxruntime.dll"} & names or not any(q.endswith(".pyd") for q in names):
        raise SystemExit(f"up_build: the package has another shape: {sorted(names)}")
    print("ort_card:", n // 1000000, "MB", sorted(q for q in names if q.endswith((".dll", ".pyd"))))
    shutil.rmtree(w, ignore_errors=True)


if __name__ == "__main__":
    mac() if sys.platform == "darwin" else windows() if sys.platform == "win32" else print("up_build: nothing to do here")
