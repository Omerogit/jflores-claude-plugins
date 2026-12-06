# -*- coding: utf-8 -*-
"""steward 1.1.26: the "files" skill ships inside the steward plugin (Omar 2026-10-11 ruling, restated 2026-12-05).
Until 1.1.26 the skill existed only in the build copy and never reached the marketplace, so no laptop cache (1.1.3 to
1.1.25) held skills/files. This test fails on 1.1.25 (no skills/files) and passes on 1.1.26.

It runs the shipped scripts/workfiles.py the way a laptop does, against a stub door on 127.0.0.1 with a throwaway
REFOCUS_HOME/door.json. Offline; nothing touches the real door, Drive or this machine's key.

    python tests/test_steward_files_skill.py
Not covered, and said so: the live door and the real WORK FILES folder (that read-back is run by the builder after the ship).
"""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ST = os.path.join(REPO, "plugins", "steward")
SK = os.path.join(ST, "skills", "files")
WF = os.path.join(SK, "scripts", "workfiles.py")
fails = []
SEEN = []
GETNAME = ["keep.txt"]


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:600]), flush=True)
    if not cond:
        fails.append(name)


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _go(self):
        SEEN.append((self.command, self.path, self.headers.get("Authorization")))
        if self.path.startswith("/v1/files/get"):
            d = b"NEW"
            body = json.dumps({"name": GETNAME[0], "content_b64": base64.b64encode(d).decode(),
                               "md5": hashlib.md5(d).hexdigest()}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = json.dumps({"path": "Quotes", "files": [{"name": "q1.xlsx", "folder": False, "size": 12, "id": "FILE1"},
                                                       {"name": "Old", "folder": True, "id": "DIR1"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    do_GET = do_POST = _go


def run(args, home, env_extra=None):
    env = dict(os.environ, REFOCUS_HOME=home)
    env.update(env_extra or {})
    return subprocess.run([sys.executable, "-I", WF] + args, capture_output=True, text=True, env=env, timeout=60)


if __name__ == "__main__":
    check("the files skill is in the steward plugin", os.path.isfile(os.path.join(SK, "SKILL.md")), SK)
    check("workfiles.py is in the skill's scripts", os.path.isfile(WF), WF)
    if os.path.isfile(os.path.join(SK, "SKILL.md")):
        md = open(os.path.join(SK, "SKILL.md"), encoding="utf-8").read()
        check("SKILL.md names the skill 'files'", re.search(r"^name:\s*files\s*$", md, re.M), md[:200])
        check("SKILL.md has a description", re.search(r"^description:", md, re.M), md[:200])
        check("SKILL.md says nothing is deleted", "Nothing is deleted" in md, md)
    pj = json.load(open(os.path.join(ST, ".claude-plugin", "plugin.json")))
    ver = pj["version"]
    check("version is past 1.1.25 (a version Omar's update will pick up)",
          tuple(int(x) for x in ver.split(".")) > (1, 1, 25), ver)
    tc = open(os.path.join(ST, "scripts", "thread_client.py"), encoding="utf-8").read()
    m = re.search(r'^PLUGIN_VERSION = "([0-9.]+)"', tc, re.M)
    check("thread_client's PLUGIN_VERSION is held to plugin.json", m and m.group(1) == ver, (m and m.group(1), ver))
    check("the start skill is still there", os.path.isfile(os.path.join(ST, "skills", "start", "SKILL.md")))
    check("onedrive_guard.py is still there", os.path.isfile(os.path.join(ST, "scripts", "onedrive_guard.py")))
    hk = open(os.path.join(ST, "hooks", "hooks.json"), encoding="utf-8").read()
    check("hooks.json still wires the OneDrive guard", "onedrive_guard" in hk, hk[:300])
    src = open(WF, encoding="utf-8").read() if os.path.isfile(WF) else ""
    check("workfiles.py is standard library only",
          not re.search(r"^\s*(import|from)\s+(requests|httpx|google)", src, re.M))
    check("workfiles.py has no delete command", not re.search(r"cmd == [\"'](rm|delete|del)[\"']", src))

    if os.path.isfile(WF):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d" % srv.server_address[1]
        home = tempfile.mkdtemp(prefix="wf_home_")
        r0 = run(["list"], home)
        check("no key saved: NOT CONNECTED, nothing sent", "NOT CONNECTED" in (r0.stdout + r0.stderr) and not SEEN,
              (r0.stdout, r0.stderr, SEEN))
        with open(os.path.join(home, "door.json"), "w") as f:
            json.dump({"door": base, "key": "k-test"}, f)
        r1 = run(["list", "Quotes"], home)
        check("list prints the folder and its files", r1.returncode == 0 and "WORK FILES/Quotes" in r1.stdout
              and "q1.xlsx" in r1.stdout and "Old/" in r1.stdout, (r1.returncode, r1.stdout, r1.stderr))
        check("list sends the key as a bearer to /v1/files with the path",
              SEEN and SEEN[-1][0] == "GET" and SEEN[-1][1].startswith("/v1/files?") and "path=Quotes" in SEEN[-1][1]
              and SEEN[-1][2] == "Bearer k-test", SEEN)

        # 1.1.26 r2 (Nathan's hold): putdir must never walk OneDrive; reading a cloud-only placeholder downloads it (11-22).
        td = tempfile.mkdtemp(prefix="wf_od_")
        od = os.path.join(td, "OneDrive - Test Co", "Quotes")
        os.makedirs(od)
        open(os.path.join(od, "a.txt"), "w").write("x")
        plain = os.path.join(td, "Plain")
        os.makedirs(plain)
        open(os.path.join(plain, "b.txt"), "w").write("y")
        odroot = os.path.join(td, "Cloud")
        os.makedirs(os.path.join(odroot, "Sub"))
        open(os.path.join(odroot, "Sub", "c.txt"), "w").write("z")
        homeod = os.path.join(td, "h")
        os.makedirs(os.path.join(homeod, "OneDrive"))
        open(os.path.join(homeod, "OneDrive", "d.txt"), "w").write("w")
        for label, path, env in [
                ("a folder under 'OneDrive - ...'", od, {}),
                ("the ~/OneDrive form", "~/OneDrive", {"HOME": homeod, "USERPROFILE": homeod}),
                ("a folder under %OneDrive% with an ordinary name", os.path.join(odroot, "Sub"), {"OneDrive": odroot}),
                ("a folder above the OneDrive root", td, {"OneDrive": odroot})]:
            n0 = len(SEEN)
            r2 = run(["putdir", path], home, env)
            check("putdir refuses %s and reads nothing" % label,
                  "REFUSED" in r2.stdout and r2.returncode == 2 and len(SEEN) == n0, (r2.returncode, r2.stdout, r2.stderr, SEEN[n0:]))
        n0 = len(SEEN)
        r3 = run(["putdir", plain], home)
        check("putdir still uploads an ordinary folder", "REFUSED" not in r3.stdout and len(SEEN) > n0, (r3.stdout, r3.stderr))
        check("SKILL.md no longer offers the OneDrive copy-up",
              "copies an existing OneDrive" not in md and "the OneDrive work folder into" not in md, md)
        wsrc = open(WF, encoding="utf-8").read()
        rd = open(os.path.join(REPO, "README.md"), encoding="utf-8").read()
        check("NOT CONNECTED says Monday, not Omero", "Ask Monday for a link" in wsrc and "Ask Omero for a link" not in wsrc)
        check("SKILL.md gives the reason, names no person", "Omar" not in md and "Omero" not in md, md[:300])
        check("SKILL.md has no OneDrive example or clear-OneDrive rule",
              "From OneDrive" not in md and "clear OneDrive" not in md, md)
        check("README promises the folder only once Monday has set one up", "once Monday has set one up for you" in rd)

        # r4 (Nathan's pin, Monday): the cloud-only skip, in-process, with a fake recall attribute; and the door's copy.
        import importlib.util, types
        sp = importlib.util.spec_from_file_location("wf_mod", WF)
        wf = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(wf)
        real_stat = os.stat
        def fake(bit):
            def _stat(p, *a, **k):
                r = real_stat(p, *a, **k)
                return types.SimpleNamespace(st_file_attributes=bit, st_mode=r.st_mode, st_size=r.st_size)
            return _stat
        try:
            res = {}
            for bit in (0x400000, 0x40000, 0x1000, 0x20):
                os.stat = fake(bit)
                res[bit] = wf.cloud_only(os.path.join(plain, "b.txt"))
        finally:
            os.stat = real_stat
        check("cloud_only is true for recall-on-access, recall-on-open and offline, false for an ordinary file",
              res == {0x400000: True, 0x40000: True, 0x1000: True, 0x20: False}, res)
        sd = tempfile.mkdtemp(prefix="wf_sp_")
        for n in ("local.txt", "cloudy.txt"):
            open(os.path.join(sd, n), "w").write("q")
        saved, wf.put = wf.put, lambda path, dest="", replace=False: (SEEN.append(("PUT", path, None)) or True)
        wf.cloud_only = lambda p: p.endswith("cloudy.txt")
        n0 = len(SEEN)
        try:
            wf.main(["putdir", sd])
        finally:
            wf.put = saved
        puts = [x[1] for x in SEEN[n0:] if x[0] == "PUT"]
        check("putdir reads and uploads the local file and skips the cloud-only one unread",
              [os.path.basename(p) for p in puts] == ["local.txt"], puts)
        pd = tempfile.mkdtemp(prefix="wf_pr_")
        os.makedirs(os.path.join(pd, "OneDrive Old"))
        open(os.path.join(pd, "OneDrive Old", "x.txt"), "w").write("x")
        open(os.path.join(pd, "ok.txt"), "w").write("o")
        wf.cloud_only = lambda p: False
        wf.put = lambda path, dest="", replace=False: (SEEN.append(("PUT", path, None)) or True)
        n0 = len(SEEN)
        try:
            wf.main(["putdir", pd])
        finally:
            wf.put = saved
        puts = [os.path.basename(x[1]) for x in SEEN[n0:] if x[0] == "PUT"]
        check("putdir prunes an OneDrive* subfolder inside an ordinary folder", puts == ["ok.txt"], puts)
        door = os.path.join(REPO, "..", "brain_door", "tools", "workfiles.py")
        if os.path.isfile(door):
            check("the door's workfiles.py is byte-identical to the plugin's",
                  open(door, "rb").read() == open(WF, "rb").read())
        else:
            print("SKIP door copy check (no brain_door beside the repo)")
        # 1.1.27 (Shallum's hold): get never replaces a local file unasked and never writes outside the folder.
        gd = tempfile.mkdtemp(prefix="wf_get_")
        def rung(args, cwd):
            env = dict(os.environ, REFOCUS_HOME=home)
            return subprocess.run([sys.executable, "-I", WF] + args, capture_output=True, text=True, env=env, cwd=cwd, timeout=60)
        open(os.path.join(gd, "keep.txt"), "w").write("MINE")
        g1 = rung(["get", "ID1"], gd)
        check("get refuses to overwrite an existing local file", "REFUSED" in g1.stdout and g1.returncode == 1
              and open(os.path.join(gd, "keep.txt")).read() == "MINE", (g1.returncode, g1.stdout, g1.stderr))
        g2 = rung(["get", "ID1", "--replace"], gd)
        check("get --replace overwrites on request", g2.returncode == 0 and open(os.path.join(gd, "keep.txt")).read() == "NEW",
              (g2.returncode, g2.stdout, g2.stderr))
        sub = os.path.join(gd, "sub")
        os.makedirs(sub)
        GETNAME[0] = "../x.txt"
        g3 = rung(["get", "ID2"], sub)
        check("get keeps a '../' server name inside the current folder",
              not os.path.exists(os.path.join(gd, "x.txt")) and os.path.exists(os.path.join(sub, "x.txt")),
              (g3.stdout, g3.stderr, os.listdir(gd), os.listdir(sub)))
        GETNAME[0] = "..\\y.txt"
        g4 = rung(["get", "ID3"], sub)
        check("get keeps a backslash '..' name inside the current folder",
              not os.path.exists(os.path.join(gd, "y.txt")) and os.path.exists(os.path.join(sub, "y.txt")),
              (g4.stdout, g4.stderr, os.listdir(gd), os.listdir(sub)))
        srv.shutdown()
    print("ALL PASS" if not fails else "FAILED: %s" % fails)
    sys.exit(1 if fails else 0)
