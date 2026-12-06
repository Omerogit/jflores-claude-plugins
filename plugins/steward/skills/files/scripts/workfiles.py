#!/usr/bin/env python3
"""Work files in the company Drive, through the J Flores Brain door (Omar 2026-10-11: work files go to company
storage, not a personal OneDrive). Standard library only. Uses the key the refocus/steward setup already saved in
~/.claude/refocus/door.json; the door lets that key reach this person's own WORK FILES folder and nothing else.

  workfiles.py list [FOLDER/SUB]              what is there (folders end in /)
  workfiles.py put FILE [FOLDER/SUB] [--replace]   upload one file (up to 20 MB)
  workfiles.py putdir DIR [FOLDER/SUB]        upload every file under DIR, keeping its folders; skips ones already there;
                                              refuses a DIR inside or above OneDrive, skips cloud-only files
  workfiles.py get ID [OUT]                   download one file by its id

Nothing here deletes anything, in Drive or on this computer."""
import base64
import hashlib
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

HOME = os.path.expanduser("~")
CONF = os.path.join(os.environ.get("REFOCUS_HOME") or os.path.join(HOME, ".claude", "refocus"), "door.json")
MAX = 20 * 1024 * 1024


def _norm(p):
    return os.path.abspath(os.path.expandvars(os.path.expanduser(p))).replace("\\", "/").rstrip("/").lower()


def onedrive_refusal(base, env=None):
    """Why putdir must not walk BASE, or None. OneDrive keeps files as cloud-only placeholders and READING one downloads
    it (the 2026-11-22 hydration), so a folder inside OneDrive, or above a OneDrive root, is never walked."""
    env = os.environ if env is None else env
    b = _norm(base)
    roots = {_norm(v) for k, v in env.items() if k.lower().startswith("onedrive") and v}
    if any(seg.startswith("onedrive") for seg in b.split("/")):
        return "%s is inside OneDrive" % base
    if any(b == r or b.startswith(r + "/") for r in roots):
        return "%s is inside a OneDrive folder" % base
    if any(r.startswith(b + "/") for r in roots) or b in ("", "/") or b == _norm("~"):
        return "%s is above a OneDrive folder, so the walk would go into it" % base
    return None


def cloud_only(path):
    """True for a Windows file that lives only in the cloud (recall-on-access / recall-on-open / offline attributes)."""
    try:
        return bool(getattr(os.stat(path), "st_file_attributes", 0) & (0x400000 | 0x40000 | 0x1000))
    except OSError:
        return False


def conf():
    try:
        with open(CONF, encoding="utf-8-sig") as f:
            c = json.load(f)
        return c["door"].rstrip("/"), c["key"]
    except (OSError, ValueError, KeyError):
        sys.exit("NOT CONNECTED: this computer has no Brain key (%s). Ask Monday for a link." % CONF)


def call(method, path, body=None):
    door, key = conf()
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(door + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                                          "User-Agent": "workfiles/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("error")
        except ValueError:
            msg = e.reason
        raise SystemExit("REFUSED (%s): %s" % (e.code, msg))


def put(local, path="", replace=False):
    size = os.path.getsize(local)
    if size > MAX:
        print("SKIP %s: %d MB is over the 20 MB a file can be here" % (local, size >> 20))
        return False
    with open(local, "rb") as f:
        data = f.read()
    mime = mimetypes.guess_type(local)[0] or "application/octet-stream"
    r = call("POST", "/v1/files/put", {"path": path, "name": os.path.basename(local), "mime": mime,
                                       "content_b64": base64.b64encode(data).decode(), "replace": replace})
    ok = r.get("verified") and r.get("md5") == hashlib.md5(data).hexdigest()
    print("%s %s -> %s (%d bytes, id %s)" % ("SAVED" if ok else "NOT VERIFIED", local, r.get("path"), size, r.get("id")))
    return ok


def main(a):
    if not a or a[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd = a[0]
    if cmd == "list":
        r = call("GET", "/v1/files?" + urllib.parse.urlencode({"path": a[1] if len(a) > 1 else ""}))
        print("WORK FILES/%s" % r["path"])
        for f in r["files"]:
            print("  %s%s  %s  %s" % (f["name"], "/" if f["folder"] else "", f.get("size") or "", f["id"]))
        return 0
    if cmd == "put" and len(a) >= 2:
        rest = [x for x in a[2:] if x != "--replace"]
        return 0 if put(a[1], rest[0] if rest else "", "--replace" in a) else 1
    if cmd == "putdir" and len(a) >= 2:
        base, dest, bad = a[1], (a[2] if len(a) > 2 else ""), 0
        why = onedrive_refusal(base)
        if why:
            print("REFUSED: %s. Nothing was read. Ask for the files you need by name, one at a time (put FILE)." % why)
            return 2
        for d, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if not x.lower().startswith("onedrive")]
            rel = os.path.relpath(d, base).replace("\\", "/")
            for n in sorted(files):
                if cloud_only(os.path.join(d, n)):
                    print("SKIP %s: it lives only in the cloud, not read" % os.path.join(d, n))
                    bad += 1
                    continue
                p = "/".join(x for x in (dest, "" if rel == "." else rel) if x)
                try:
                    bad += 0 if put(os.path.join(d, n), p) else 1
                except SystemExit as e:
                    print("SKIP %s: %s" % (os.path.join(d, n), e))
                    bad += 1
        print("done; %d not saved (listed above)" % bad)
        return 1 if bad else 0
    if cmd == "get" and len(a) >= 2:
        r = call("GET", "/v1/files/get?" + urllib.parse.urlencode({"id": a[1]}))
        data = base64.b64decode(r["content_b64"])
        out = a[2] if len(a) > 2 and not a[2].startswith("--") else os.path.basename(str(r["name"]).replace("\\", "/")) or "download"
        if os.path.exists(out) and "--replace" not in a:
            print("REFUSED %s already exists here; nothing was written. Pass another OUT name or --replace." % out)
            return 1
        with open(out, "wb") as f:
            f.write(data)
        print("GOT %s (%d bytes, md5 %s)" % (out, len(data), "ok" if hashlib.md5(data).hexdigest() == r["md5"] else "MISMATCH"))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
