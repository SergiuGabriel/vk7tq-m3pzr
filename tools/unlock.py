"""Build machine only: gets the app source key from afterwedd.com and unpacks src.bin.

The public build repo holds the app source ENCRYPTED (src.bin, AES-256-GCM). A GitHub Actions run of that repo asks
GitHub for its signed OIDC token (needs `permissions: id-token: write`), sends it to the server, and the server answers
with the key only when the token says: this repository, branch main / ui-test, a push or a manual run. Nobody else can
mint such a token, so a fork, a pull request or a person reading the repo gets nothing. No secret is stored anywhere here.
"""
import base64
import io
import json
import os
import sys
import tarfile
import time
import urllib.request

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SERVERS = ("https://api.afterwedd.com/api/v1/build-key",   # 2026-12-20: the host's bot check is off on api.
           "https://afterwedd.com/api/v1/build-key")
AUDIENCE = "afterwedd-build"


def _get(req, tries=8, what=""):
    for k in range(tries):
        body = b""
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read()
                return json.loads(body)
        except Exception as e:                       # a slow / busy host: try again (the Windows runner once got an
            print(f"unlock: {what} try {k + 1}: {e} {body[:200]!r}", flush=True)     # empty answer 4 times in 30 s)
            if k == tries - 1:
                print(f"unlock: {what} last answer: {body[:1500]!r}", flush=True)
                raise SystemExit(f"unlock: {what}: {e}")
            time.sleep(min(30, 5 * (k + 1)))


def main(blob="src.bin", dest="."):
    url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL")
    if not url:
        raise SystemExit("unlock: no GitHub OIDC token here (permissions: id-token: write is needed)")
    tok = _get(urllib.request.Request(url + "&audience=" + AUDIENCE, headers={
        "Authorization": "bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]}), what="github token")["value"]
    ans = None
    for i, srv in enumerate(SERVERS):
        try:
            ans = _get(urllib.request.Request(srv, data=json.dumps({"token": tok}).encode(), headers={
                "Content-Type": "application/json", "User-Agent": "afterwedd-build/1"}),
                tries=4 if i < len(SERVERS) - 1 else 8, what=srv.split("/")[2] + " key")
            break
        except SystemExit:
            if i == len(SERVERS) - 1:
                raise
    key = base64.b64decode(ans["key"])
    data = open(blob, "rb").read()
    if data[:4] != b"AWS1":
        raise SystemExit("unlock: src.bin is not a source bundle")
    plain = AESGCM(key).decrypt(data[4:16], data[16:], data[:4])
    with tarfile.open(fileobj=io.BytesIO(plain)) as t:
        t.extractall(dest, members=[m for m in t.getmembers() if m.name != "mac_sign.p12" or sys.platform == "darwin"], filter="data")
        n = len(t.getnames())
    print(f"unlock: {n} source files")


if __name__ == "__main__":
    main(*sys.argv[1:])
