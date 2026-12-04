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

SERVER = "https://afterwedd.com/api/v1/build-key"
AUDIENCE = "afterwedd-build"


def _get(req, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except Exception as e:                       # a slow / busy host: try again a few times
            if k == tries - 1:
                raise SystemExit(f"unlock: {e}")
            time.sleep(5 * (k + 1))


def main(blob="src.bin", dest="."):
    url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL")
    if not url:
        raise SystemExit("unlock: no GitHub OIDC token here (permissions: id-token: write is needed)")
    tok = _get(urllib.request.Request(url + "&audience=" + AUDIENCE, headers={
        "Authorization": "bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]}))["value"]
    ans = _get(urllib.request.Request(SERVER, data=json.dumps({"token": tok}).encode(), headers={
        "Content-Type": "application/json", "User-Agent": "afterwedd-build/1"}))
    key = base64.b64decode(ans["key"])
    data = open(blob, "rb").read()
    if data[:4] != b"AWS1":
        raise SystemExit("unlock: src.bin is not a source bundle")
    plain = AESGCM(key).decrypt(data[4:16], data[16:], data[:4])
    with tarfile.open(fileobj=io.BytesIO(plain)) as t:
        t.extractall(dest, filter="data")
        n = len(t.getnames())
    print(f"unlock: {n} source files")


if __name__ == "__main__":
    main(*sys.argv[1:])
