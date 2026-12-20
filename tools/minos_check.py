"""Does every binary inside Afterwedd.app run on the macOS we promise? (v8.1.0)

v8.0.2 shipped Qt built for macOS 14 and OpenCV built for macOS 15 while the app declared nothing: on an older Mac it
simply did not open (and OpenCV failed on 14). This reads the minimum macOS written in every Mach-O file of the bundle
(LC_BUILD_VERSION / LC_VERSION_MIN_MACOSX, every architecture of a universal file) and stops the build when one asks
for more than tools/pins/requires.json, unless it is listed as an exception (only parts loaded on demand that the app
can do without, never something needed at start).

    python tools/minos_check.py dist/Afterwedd.app [--allow mlx]...
    python tools/minos_check.py --selftest
"""
import json
import os
import struct
import sys

LC_VERSION_MIN_MACOSX = 0x24
LC_BUILD_VERSION = 0x32
PLATFORM_MACOS = 1
CPU = {0x01000007: "x86_64", 0x0100000C: "arm64", 7: "i386", 12: "arm"}


def _ver(v):
    return (v >> 16, (v >> 8) & 0xFF)


def _thin(b, off):
    """(arch, (major, minor) or None) of the Mach-O image starting at b[off:]."""
    magic = struct.unpack_from("<I", b, off)[0]
    if magic == 0xFEEDFACF:
        hdr, end = 32, "<"
    elif magic == 0xFEEDFACE:
        hdr, end = 28, "<"
    else:
        return None
    cputype, _sub, _ft, ncmds, _size = struct.unpack_from(end + "iIIII", b, off + 4)
    p, found = off + hdr, None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from(end + "II", b, p)
        if cmd == LC_BUILD_VERSION:
            plat, minos = struct.unpack_from(end + "II", b, p + 8)
            if plat == PLATFORM_MACOS:
                found = _ver(minos)
        elif cmd == LC_VERSION_MIN_MACOSX and found is None:
            found = _ver(struct.unpack_from(end + "I", b, p + 8)[0])
        if size <= 0:
            break
        p += size
    return CPU.get(cputype & 0xFFFFFFFF, hex(cputype & 0xFFFFFFFF)), found


def slices(b):
    """[(arch, (major, minor) or None)] of a Mach-O file (thin or universal); [] when it is not one."""
    if len(b) < 32:
        return []
    magic = struct.unpack_from(">I", b, 0)[0]
    if magic in (0xCAFEBABE, 0xCAFEBABF):        # universal: big-endian table of slices (Java class files share
        n = struct.unpack_from(">I", b, 4)[0]      # CAFEBABE: they have a version number here, never < 40)
        if n == 0 or n > 20:
            return []
        out, wide = [], magic == 0xCAFEBABF
        for i in range(n):
            if wide:
                _ct, _st, off, _size, _al, _r = struct.unpack_from(">iiQQII", b, 8 + i * 32)
            else:
                _ct, _st, off, _size, _al = struct.unpack_from(">iiIII", b, 8 + i * 20)
            if off + 32 <= len(b):
                r = _thin(b, off)
                if r:
                    out.append(r)
        return out
    r = _thin(b, 0)
    return [r] if r else []


def _head(path, need=1 << 16):
    """Enough of the file to read its load commands (a universal file's slices may start far in: read those too)."""
    with open(path, "rb") as f:
        b = f.read(need)
        if len(b) >= 8 and struct.unpack_from(">I", b, 0)[0] in (0xCAFEBABE, 0xCAFEBABF):
            n = min(20, struct.unpack_from(">I", b, 4)[0])
            wide = struct.unpack_from(">I", b, 0)[0] == 0xCAFEBABF
            parts = {}
            for i in range(n):
                try:
                    off = (struct.unpack_from(">Q", b, 8 + i * 32 + 8)[0] if wide
                           else struct.unpack_from(">I", b, 8 + i * 20 + 8)[0])
                except struct.error:
                    break
                f.seek(off)
                parts[off] = f.read(need)
            big = bytearray(b)
            for off, chunk in parts.items():
                if len(big) < off + len(chunk):
                    big.extend(b"\0" * (off + len(chunk) - len(big)))
                big[off:off + len(chunk)] = chunk
            return bytes(big)
        return b


def scan(root):
    """{relative path: [(arch, (major, minor))]} for every Mach-O file under root."""
    out = {}
    for dp, _dn, fn in os.walk(root):
        for n in fn:
            p = os.path.join(dp, n)
            if os.path.islink(p) or not os.path.isfile(p):
                continue
            try:
                with open(p, "rb") as f:
                    m = f.read(4)
                if len(m) < 4 or m not in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe",
                                           b"\xca\xfe\xba\xbf"):
                    continue
                s = slices(_head(p))
            except (OSError, struct.error):
                continue
            if s:
                out[os.path.relpath(p, root)] = s
    return out


def too_new(found, limit, allow=()):
    """[(path, arch, 'major.minor')] asking for more than limit (major, minor); paths containing an allowed word skip."""
    bad = []
    for rel, sl in sorted(found.items()):
        if any(a and a.lower() in rel.lower() for a in allow):
            continue
        for arch, v in sl:
            if v and v > limit:
                bad.append((rel, arch, f"{v[0]}.{v[1]}"))
    return bad


# Binaries whose header asks for more than they need, checked by hand for ONE pinned version. The exception holds only
# while tools/pins/app.txt pins exactly that version: a new version must be checked again (llvm-nm -m -u on its
# binaries: every system function they call has to exist on the promised macOS).
KNOWN = [
    # PySide6 6.12.1: its Python glue (*.abi3.so, libpyside6, shiboken6) is stamped with the SDK it was built with
    # (minos = sdk = 26.0, no deployment target set); dyld does not refuse a library for that. Checked 2026-12-14:
    # libc++ (newest symbol __libcpp_verbose_abort, macOS 13.3), libSystem / libobjc basics, AVFoundation
    # AVCaptureDevice / AVMediaType*, CoreBluetooth CBCentralManager, Contacts CNContactStore, EventKit EKEventStore:
    # all older than macOS 14. Qt itself (QtCore.framework...) says 14.4 and is NOT excused (requires.json = 14.4).
    ("pyside6-essentials==6.12.1", ("PySide6/Qt/", ), ("PySide6/", "shiboken6/")),
]


def known(rel, pins_text):
    """True when this binary is one of KNOWN and its package is still pinned at the checked version."""
    r = rel.replace(os.sep, "/")
    for pin, never, paths in KNOWN:
        if pin.lower() not in pins_text.lower():
            continue
        if any(n in r for n in never):
            continue
        if any(x in r for x in paths):
            return True
    return False


def pins_text():
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(here, "pins", "app.txt"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def requires():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "pins", "requires.json"), encoding="utf-8") as f:
        return json.load(f)


def _fake(arch, minos, kind="build"):
    """A tiny Mach-O 64 image with one load command (for the self test)."""
    ct = {"arm64": 0x0100000C, "x86_64": 0x01000007}[arch]
    if kind == "build":
        lc = struct.pack("<IIIIII", LC_BUILD_VERSION, 24, PLATFORM_MACOS, (minos[0] << 16) | (minos[1] << 8), 0, 0)
    else:
        lc = struct.pack("<IIII", LC_VERSION_MIN_MACOSX, 16, (minos[0] << 16) | (minos[1] << 8), 0)
    return struct.pack("<IiIIIIII", 0xFEEDFACF, ct, 0, 6, 1, len(lc), 0, 0) + lc


def selftest():
    import tempfile
    a = _fake("arm64", (14, 0))
    x = _fake("x86_64", (15, 0), "min")
    assert slices(a) == [("arm64", (14, 0))], slices(a)
    assert slices(x) == [("x86_64", (15, 0))], slices(x)
    # universal: header + table, slices at 4096 and 8192
    fat = bytearray(struct.pack(">II", 0xCAFEBABE, 2) + struct.pack(">iiIII", 0x01000007, 3, 4096, len(x), 12)
                    + struct.pack(">iiIII", 0x0100000C, 0, 8192, len(a), 14))
    fat.extend(b"\0" * (4096 - len(fat))); fat.extend(x); fat.extend(b"\0" * (8192 - len(fat))); fat.extend(a)
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "Contents", "Frameworks", "mlx"))
        for name, data in (("Contents/MacOS/Afterwedd", a), ("Contents/Frameworks/cv2.so", bytes(fat)),
                           ("Contents/Frameworks/mlx/libmlx.dylib", _fake("arm64", (15, 0))),
                           ("Contents/Resources/Thing.class", b"\xca\xfe\xba\xbe\x00\x00\x00\x34" + b"\0" * 64),
                           ("Contents/Resources/text.txt", b"hello")):
            p = os.path.join(d, *name.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
        found = scan(d)
        assert set(found) == {os.path.join("Contents", "MacOS", "Afterwedd"), os.path.join("Contents", "Frameworks", "cv2.so"),
                              os.path.join("Contents", "Frameworks", "mlx", "libmlx.dylib")}, found
        bad = too_new(found, (14, 0))
        assert {(b[0].split(os.sep)[-1], b[1]) for b in bad} == {("cv2.so", "x86_64"), ("libmlx.dylib", "arm64")}, bad
        bad = too_new(found, (14, 0), allow=["mlx"])
        assert [b[0].split(os.sep)[-1] for b in bad] == ["cv2.so"], bad
        assert too_new(found, (15, 0)) == []
    pt = "pyside6-essentials==6.12.1\n"
    assert known("Contents/Frameworks/PySide6/QtCore.abi3.so", pt) and known("Contents/Frameworks/shiboken6/x.dylib", pt)
    assert not known("Contents/Frameworks/PySide6/Qt/lib/QtCore.framework/Versions/A/QtCore", pt)
    assert not known("Contents/Frameworks/PySide6/QtCore.abi3.so", "pyside6-essentials==6.13.0\n")
    print("minos check self test OK")


SUBS_MAC = (15, 0)


def main(argv):
    if "--selftest" in argv:
        selftest()
        return 0
    allow = [argv[i + 1] for i, a in enumerate(argv) if a == "--allow" and i + 1 < len(argv)]
    paths = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] != "--allow")]
    if not paths:
        print(__doc__)
        return 2
    want = requires()["mac"]
    limit = tuple(int(x) for x in want.split(".")[:2])
    found = scan(paths[0])
    print(f"{len(found)} binaries read; promised macOS {want}")
    hist = {}
    for sl in found.values():
        for _arch, v in sl:
            if v:
                hist[v] = hist.get(v, 0) + 1
    print("minimum macOS asked by the binaries:", ", ".join(f"{a}.{b}: {n}" for (a, b), n in sorted(hist.items())))
    bad = too_new(found, limit, allow)
    pt = pins_text()
    excused = [b for b in bad if known(b[0], pt)]
    bad = [b for b in bad if not known(b[0], pt)]
    # The Subtitles page (the owner's Subtitra 1.2.0, unchanged): its whisper.node is built for macOS 15. The page itself
    # checks the macOS version (subtitles.why_not, SUBS_MAC) and says so; the rest of Afterwedd keeps requires.json.
    subs = [b for b in bad if "subtitra/" in b[0].replace(os.sep, "/") and tuple(int(x) for x in b[2].split(".")[:2]) <= SUBS_MAC]
    bad = [b for b in bad if b not in subs]
    for rel, arch, v in subs:
        print(f"  Subtitles page only (it asks for macOS {SUBS_MAC[0]} itself): macOS {v} ({arch}): {rel}")
    if excused:
        print(f"  {len(excused)} binaries excused (checked by hand for their pinned version, see KNOWN): "
              + ", ".join(sorted({b[0].replace(os.sep, '/').split('/')[-1] for b in excused}))[:400])
    for rel, arch, v in bad:
        print(f"  NEEDS macOS {v} ({arch}): {rel}")
    if bad:
        print(f"FAILED: {len(bad)} binaries need a newer macOS than {want}. Pin an older version in tools/pins, or raise "
              f"tools/pins/requires.json on purpose (the download page and the updater say it).")
        return 1
    print("minos check OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
