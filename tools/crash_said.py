"""On a build machine, after a check that fell: what macOS wrote down about it (~/Library/Logs/DiagnosticReports/*.ips): the reason and the calls
of the thread that fell, with the names of the libraries. Plain source, no secret; nothing on Windows."""
import glob
import json
import os
import sys
import time


def tell(f):
    head, body = open(f, encoding="utf-8", errors="replace").read().split("\n", 1)
    b = json.loads(body)
    print("==", os.path.basename(f), json.loads(head).get("timestamp"), b.get("exception"), b.get("termination", {}).get("indicator"), b.get("asi"), flush=True)
    im = b.get("usedImages") or []
    for i, t in enumerate(b.get("threads") or []):
        fell = i == b.get("faultingThread") or t.get("triggered")
        if not fell and i:                                      # the thread that fell and the window's own
            continue
        print(f"-- thread {i}", t.get("name") or t.get("queue") or "", "FELL" if fell else "", flush=True)
        for q in (t.get("frames") or [])[:60 if fell else 25]:
            m = im[q["imageIndex"]] if q.get("imageIndex", -1) < len(im) else {}
            print(f"   {m.get('name') or '?':32s} {(q.get('symbol') or hex(q.get('imageOffset', 0)))[:150]} + {q.get('symbolLocation', 0)}")


if __name__ == "__main__" and sys.platform == "darwin":
    time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 20)        # (the report comes some seconds after the fall)
    L = sorted(glob.glob(os.path.expanduser("~/Library/Logs/DiagnosticReports/*.ips")), key=os.path.getmtime)
    print(len(L), "crash reports", flush=True)
    for f_ in L[-4:]:
        try:
            tell(f_)
        except Exception as e:
            print("==", f_, "cannot be read:", e)
