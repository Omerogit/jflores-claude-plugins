# -*- coding: utf-8 -*-
"""steward 1.1.42: `steward.py upload PATH [--force]`, the laptop->server file path (pool-steward-thread-upload-1230).

MUST-FAIL on 1.1.41: there is no upload verb (argparse refuses it), so check 01 and most others are red.
It runs the shipped steward.py the way a laptop does, against a stub thread door on 127.0.0.1 that answers the way
steward_door.py's POST /upload does (200 with saved/size/sha256 it computed itself, 409, 400 mismatch), with a
throwaway STEWARD_HOME/thread.json. Offline; nothing touches the real door or a real token.

    python tests/test_steward_upload_1231.py
Not covered here, and said so: the live door behind the tailnet path (the builder reads that back after the ship).
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ST_PY = os.path.join(REPO, "plugins", "steward", "skills", "start", "scripts", "steward.py")
TOKEN = "t" * 43
fails = []
SEEN = []
MODE = {"m": "real"}          # real | exists | lie | mismatch


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:600]), flush=True)
    if not cond:
        fails.append(name)


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        n = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(n)
        SEEN.append({"path": u.path, "q": q, "auth": self.headers.get("authorization"), "body": body,
                     "ua": self.headers.get("user-agent")})
        if u.path != "/upload":
            return self._send(404, {"error": "no such door"})
        if self.headers.get("authorization") != "Bearer " + TOKEN:
            return self._send(401, {"error": "no"})
        got = hashlib.sha256(body).hexdigest()
        if MODE["m"] == "exists":
            return self._send(409, {"error": "up-%s already exists on the server; nothing was saved" % q["name"]})
        if MODE["m"] == "mismatch" or got != q.get("sha256") or str(len(body)) != q.get("size"):
            return self._send(400, {"error": "mismatch: nothing was saved"})
        if MODE["m"] == "lie":
            return self._send(200, {"saved": "up-" + q["name"], "size": len(body), "sha256": "0" * 64})
        self._send(200, {"saved": "up-" + q["name"], "size": len(body), "sha256": got})


srv = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % srv.server_address[1]

tmp = tempfile.mkdtemp(prefix="steward-upload-")
home = os.path.join(tmp, "steward")
os.makedirs(home)
with open(os.path.join(home, "thread.json"), "w") as f:
    json.dump({"base": BASE, "token": TOKEN}, f)
ENV = dict(os.environ, STEWARD_HOME=home, REFOCUS_HOME=os.path.join(tmp, "refocus"), STEWARD_IGNORE_HOUSE="1")
for k in ("OFFICE_SEAT", "STEWARD_RUNNER_JOB"):
    ENV.pop(k, None)


def run(*args):
    return subprocess.run([sys.executable, ST_PY, "upload"] + list(args), capture_output=True, text=True, env=ENV,
                          timeout=60)


data = json.dumps([{"row": i} for i in range(321)]).encode()
good = os.path.join(tmp, "recruiting-board-export.json")
with open(good, "wb") as f:
    f.write(data)
sha = hashlib.sha256(data).hexdigest()

# 01 MUST-FAIL on 1.1.41: the verb exists, the bytes go, UPLOADED only on the server's matching answer
r = run(good)
s = SEEN[-1] if SEEN else {}
check("01 upload saved and verified (exit 0)", r.returncode == 0 and "UPLOADED" in r.stdout and "up-recruiting-board-export.json"
      in r.stdout and "VERIFIED" in r.stdout, (r.returncode, r.stdout, r.stderr))
check("02 the request: /upload, bare name, size, sha256, the thread token, the plugin UA, the exact bytes",
      s.get("path") == "/upload" and s.get("q") == {"name": "recruiting-board-export.json", "size": str(len(data)),
                                                   "sha256": sha}
      and s.get("auth") == "Bearer " + TOKEN and s.get("body") == data and str(s.get("ua", "")).startswith("steward-plugin/"),
      {k: (v if k != "body" else len(v)) for k, v in s.items()})

# 03 --force is sent only when asked
run(good, "--force")
check("03 --force sends force=1", SEEN and SEEN[-1]["q"].get("force") == "1", SEEN[-1]["q"] if SEEN else None)

# 04 the server already has it: exit 3, ALREADY THERE, never 'UPLOADED'
MODE["m"] = "exists"
r = run(good)
check("04 409 -> exit 3 ALREADY THERE", r.returncode == 3 and "ALREADY THERE" in r.stdout and "UPLOADED" not in r.stdout,
      (r.returncode, r.stdout))

# 05 the server refuses a mismatch: exit 4, REFUSED
MODE["m"] = "mismatch"
r = run(good)
check("05 400 mismatch -> exit 4 REFUSED", r.returncode == 4 and "REFUSED" in r.stdout and "UPLOADED" not in r.stdout,
      (r.returncode, r.stdout))

# 06 a 200 whose sha is not this copy's is never reported as uploaded
MODE["m"] = "lie"
r = run(good)
check("06 server answer with another sha -> VERIFY FAIL exit 4", r.returncode == 4 and "VERIFY FAIL" in r.stdout
      and "UPLOADED" not in r.stdout, (r.returncode, r.stdout))
MODE["m"] = "real"

# 07-09 refused on this computer, before any request leaves
before = len(SEEN)
big = os.path.join(tmp, "big.json")
with open(big, "wb") as f:
    f.write(b"x" * (5 * 1024 * 1024 + 1))
r = run(big)
check("07 over 5 MB refused locally, exit 2", r.returncode == 2 and "NOT SENT" in r.stdout, (r.returncode, r.stdout))
bad = os.path.join(tmp, "bad name.json")
with open(bad, "wb") as f:
    f.write(b"x")
r = run(bad)
check("08 a name with a space refused locally, exit 2", r.returncode == 2 and "NOT SENT" in r.stdout, (r.returncode, r.stdout))
r = run(os.path.join(tmp, "missing.json"))
check("09 a missing file refused locally, exit 2", r.returncode == 2 and "NOT SENT" in r.stdout, (r.returncode, r.stdout))
check("10 none of 07-09 reached the door", len(SEEN) == before, len(SEEN) - before)

# 11 unreachable door: exit 5, NOT SENT
with open(os.path.join(home, "thread.json"), "w") as f:
    json.dump({"base": "http://127.0.0.1:9", "token": TOKEN}, f)
r = run(good)
check("11 unreachable door -> exit 5 NOT SENT", r.returncode == 5 and "NOT SENT" in r.stdout, (r.returncode, r.stdout))

srv.shutdown()
print("\n%d FAILED" % len(fails) if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
