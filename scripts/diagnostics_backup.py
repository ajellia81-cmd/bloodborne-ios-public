#!/usr/bin/env python3
"""Validate a game-data-free runtime diagnostics ZIP and store it in the private archive.

  synthetic OUT.zip                    write a fake ZIP for the end-to-end test
  validate ZIP --sha256 HEX --meta F   fail closed unless the ZIP holds only allowed files
  store ZIP --meta F --dest DIR        push it to the private repository and read it back
"""
import argparse, base64, hashlib, io, json, os, plistlib, re, subprocess, sys, tempfile, zipfile
import urllib.request

TARGET = "ajellia81-cmd/bloodborne-diagnostics-private"
IPA = "Bloodborne-iOS-experimental-unsigned.ipa"
BUNDLE_ID = "com.ajellia81.bloodborne.ios"
MB = 1 << 20
MAX_ZIP, MAX_ENTRY, MAX_TOTAL = 60 * MB, 64 * MB, 128 * MB
TOP = {IPA, "deps-build.log", "core-build.log", "gpu-build.log", "gpu-full-build.log",
       "package-build.log", "display-profile-test.txt", "initializer-map.txt",
       "native-binary.txt", "native-link-map.txt", "native-linkage.txt",
       "native-platform.txt", "runtime-sha.txt"}
APP = "Payload/BloodborneIOS.app/"
APP_FILES = re.compile(r"(BloodborneIOS|Info\.plist|AppIcon[0-9.x@]+\.png|Fonts/NotoSansKR\.ttf"
                       r"|patches/Bloodborne\.xml|Licenses/[A-Za-z0-9._-]+)")


def fail(message):
    sys.exit(f"diagnostics backup refused: {message}")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def entries(archive, label):
    infos = archive.infolist()
    names = [i.filename for i in infos]
    if len(names) != len(set(names)):
        fail(f"duplicate names in {label}")
    if any(i.file_size > MAX_ENTRY for i in infos) or sum(i.file_size for i in infos) > MAX_TOTAL:
        fail(f"{label} is larger than allowed")
    if archive.testzip() is not None:
        fail(f"CRC mismatch in {label}")
    return names


def validate(path, expected):
    if os.path.getsize(path) > MAX_ZIP:
        fail("ZIP is larger than allowed")
    data = open(path, "rb").read()
    if sha256(data) != expected:
        fail("SHA-256 differs from the recorded artifact digest")
    outer = zipfile.ZipFile(io.BytesIO(data))
    names = entries(outer, "ZIP")
    if set(names) - TOP or IPA not in names:
        fail(f"unexpected or missing files: {sorted(set(names) - TOP)}")
    ipa = outer.read(IPA)
    app = zipfile.ZipFile(io.BytesIO(ipa))
    for name in entries(app, "IPA"):
        if name.endswith("/"):
            if not name.startswith(("Payload/",)):
                fail(f"unexpected directory {name}")
        elif not (name.startswith(APP) and APP_FILES.fullmatch(name[len(APP):])):
            fail(f"file not allowed in the IPA: {name}")
    info = plistlib.loads(app.read(APP + "Info.plist"))
    build = str(info.get("CFBundleVersion", ""))
    if info.get("CFBundleIdentifier") != BUNDLE_ID or not re.fullmatch(r"[0-9]{1,5}", build):
        fail("unexpected bundle identifier or build number")
    return {"build": build, "sha256": expected, "ipa_sha256": sha256(ipa)}


def synthetic(out):
    app = io.BytesIO()
    with zipfile.ZipFile(app, "w") as z:
        z.writestr(APP + "Info.plist", plistlib.dumps(
            {"CFBundleIdentifier": BUNDLE_ID, "CFBundleVersion": "0"}))
        z.writestr(APP + "BloodborneIOS", b"synthetic test file, not a program\n")
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(IPA, app.getvalue())
        z.writestr("runtime-sha.txt", "synthetic\n")


def check_target(token):
    request = urllib.request.Request(f"https://api.github.com/repos/{TARGET}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        repo = json.load(response)
    if (repo.get("full_name") != TARGET or repo.get("private") is not True
            or repo.get("fork") is not False):
        fail("the target is not the expected private repository")


def store(path, meta, dest):
    token = os.environ.get("BB_DIAGNOSTICS_WRITE_TOKEN", "")
    if not token:
        fail("BB_DIAGNOSTICS_WRITE_TOKEN is not set")
    check_target(token)
    header = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    print(f"::add-mask::{header}", flush=True)
    # The credential travels in the environment only: not in URLs, arguments or .git/config.
    env = dict(os.environ, GIT_CONFIG_COUNT="1",
               GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
               GIT_CONFIG_VALUE_0=f"AUTHORIZATION: basic {header}", GIT_TERMINAL_PROMPT="0")

    def git(cwd, *args):
        subprocess.run(["git", *args], cwd=cwd, env=env, check=True)

    data = open(path, "rb").read()
    if sha256(data) != meta["sha256"]:
        fail("the ZIP changed after validation")
    name = "ios-metal-runtime-diagnostics.zip"
    url = f"https://github.com/{TARGET}.git"
    with tempfile.TemporaryDirectory() as work:
        git(work, "clone", "-q", "--depth", "1", url, "repo")
        repo = os.path.join(work, "repo")
        folder = os.path.join(repo, dest)
        existing = os.path.join(folder, name)
        if os.path.exists(existing):
            if sha256(open(existing, "rb").read()) != meta["sha256"]:
                fail(f"{dest} already holds a different file; nothing overwritten")
            print(f"{dest} already stored")
        else:
            os.makedirs(folder, exist_ok=True)
            open(existing, "wb").write(data)
            open(os.path.join(folder, "SHA256SUMS"), "w").write(f"{meta['sha256']}  {name}\n")
            open(os.path.join(folder, "SOURCE.txt"), "w").write("".join(
                f"{key}: {value}\n" for key, value in meta.items()))
            git(repo, "add", "--", dest)
            git(repo, "-c", "user.name=github-actions[bot]",
                "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                "commit", "-q", "-m", f"Store runtime diagnostics in {dest} [skip ci]")
            git(repo, "push", "-q", "origin", "HEAD")
        git(work, "clone", "-q", "--depth", "1", url, "check")
        stored = open(os.path.join(work, "check", dest, name), "rb").read()
        if sha256(stored) != meta["sha256"]:
            fail("read-back SHA-256 mismatch")
    print(f"stored and read back {dest}: sha256 {meta['sha256']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("synthetic", "validate", "store"))
    parser.add_argument("zip")
    parser.add_argument("--sha256")
    parser.add_argument("--meta")
    parser.add_argument("--dest")
    parser.add_argument("--run-id", default="")
    parser.add_argument("--head-sha", default="")
    parser.add_argument("--intended-build", default="")
    args = parser.parse_args()
    if args.command == "synthetic":
        synthetic(args.zip)
    elif args.command == "validate":
        meta = validate(args.zip, args.sha256)
        meta.update(run_id=args.run_id, head_sha=args.head_sha)
        json.dump(meta, open(args.meta, "w"))
        print(f"validated build {meta['build']}")
    else:
        meta = json.load(open(args.meta))
        dest = args.dest or f"base/build{meta['build']}"
        if not re.fullmatch(r"base/build[0-9]{1,5}|base/run[0-9]+-[0-9a-f]{7}|test/synthetic-[0-9]+", dest):
            fail("destination not allowed")
        if args.intended_build and args.intended_build != meta["build"]:
            if not re.fullmatch(r"[0-9]{1,5}", args.intended_build):
                fail("intended build is not a number")
            meta.update(intended_build=args.intended_build,
                        build_number_mismatch=f"source is Build {args.intended_build}, "
                                              f"the app says {meta['build']} (number not raised)")
        store(args.zip, meta, dest)


if __name__ == "__main__":
    main()
