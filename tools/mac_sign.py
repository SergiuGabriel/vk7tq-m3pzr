"""Signs the finished Mac app with Afterwedd's own certificate, the same one for every version.

macOS remembers what a person allowed an app (Documents, Downloads, disks, the microphone...) together with the app's identity. An app signed
"ad hoc" has no other identity than the hash of its file, so after every update it was somebody new and asked for everything again (Sergiu,
29 Dec 2026: "how can it allow by itself?"). With one certificate the identity stays:  identifier "com.moneymakingmachine.app" and certificate
leaf = H"<LEAF>". Nobody has to know or trust the certificate for that. Measured on GitHub's Mac, a permission that was allowed once and an updated
app: ad hoc = asked again, with a certificate = not asked. (It is not Apple's: the first opening of a downloaded app is as before.)

The key comes with the encrypted source (mac_sign.p12) and is deleted here. Without it the build stops: one version signed otherwise would make
every Mac ask again.      python tools/mac_sign.py dist/Afterwedd.app"""
import os
import re
import subprocess
import sys
import tempfile

LEAF = "1B54A67F97691B03D24771033FB8D0A72FC60568"                 # SHA-1 of the certificate (public: it is written in every signed app)
P12, WORD = "mac_sign.p12", "afterwedd"


def run(*a, quiet=False):
    r = subprocess.run(a, capture_output=True, text=True)
    if r.returncode and not quiet:
        raise SystemExit(f"mac_sign: {a[0]} {a[1]}: {r.stderr.strip()[-800:]}")
    return r.stdout + r.stderr


def main(app):
    if not os.path.isfile(P12):
        raise SystemExit("mac_sign: mac_sign.p12 did not come with the source")
    word = os.urandom(16).hex()
    chain = os.path.join(tempfile.mkdtemp(prefix="aw_sign_"), "sign.keychain-db")
    before = re.findall(r'"([^"]+)"', run("security", "list-keychains", "-d", "user"))
    try:
        run("security", "create-keychain", "-p", word, chain)
        run("security", "set-keychain-settings", "-lut", "7200", chain)
        run("security", "unlock-keychain", "-p", word, chain)
        run("security", "import", P12, "-k", chain, "-P", WORD, "-T", "/usr/bin/codesign")
        run("security", "set-key-partition-list", "-S", "apple-tool:,apple:,codesign:", "-s", "-k", word, chain)
        run("security", "list-keychains", "-d", "user", "-s", chain, *before)
        run("codesign", "--force", "--deep", "--timestamp=none", "-s", LEAF, "--keychain", chain, app)
    finally:
        run("security", "list-keychains", "-d", "user", "-s", *before, quiet=True)
        run("security", "delete-keychain", chain, quiet=True)
        os.remove(P12)
    run("codesign", "--verify", "--deep", "--strict", app)                     # (the certificate is unknown to this computer by now, like on a person's)
    said = run("codesign", "-d", "-r-", app)
    want = f'identifier "com.moneymakingmachine.app" and certificate leaf = H"{LEAF.lower()}"'
    if want not in said:
        raise SystemExit(f"mac_sign: the identity is another one: {said.strip()[-400:]}")
    print("mac_sign: signed,", want)


if __name__ == "__main__":
    main(sys.argv[1])
