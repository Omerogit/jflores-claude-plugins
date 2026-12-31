# -*- coding: utf-8 -*-
# Steward 1.1.40 / refocus 1.8.2 (pool-laptop-candidate-log-door, #help-omar 12-29/12-30): Omar's laptop sends most first messages and
# offers but could not write the shared candidate log, so each one was relayed by hand and a slot could be offered twice. This ships
# the laptop half: `jf.py candidates slots|read|log` -> skills/candidate-log/scripts/candidate_log.py, which calls exactly three door
# paths (GET /v1/candidates, GET /v1/candidates/slots, POST /v1/candidates), refuses any malformed row BEFORE a request leaves, and
# a standing rule on every recruiting job in the three places the Indeed rule is shown.
# Offline: a stub door on 127.0.0.1 and a throwaway REFOCUS_HOME. Not covered, and said so: the live door and the real log (the
# builder's read-back after the ship). Run: python3 -B -I tests/test_steward_candidate_log_1231.py   (exit 0 = all pass)
# Must-fail control: run it against a repo without the stage (1.1.39): every check that needs the client fails.
import contextlib
import importlib.util as ilu
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ST = os.path.join(ROOT, "plugins", "steward")
CL = os.path.join(ST, "skills", "candidate-log", "scripts", "candidate_log.py")
JF = os.path.join(ROOT, "plugins", "refocus", "scripts", "jf.py")
RUNNER = os.path.join(ST, "scripts", "runner.py")
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:400]), flush=True)
    if not cond:
        fails.append(name)


SEEN = []
ANSWER = {"code": 200, "body": {"ok": True, "logged": ["x"], "notes": []}}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _do(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n).decode()) if n else None
        SEEN.append((self.command, self.path, self.headers.get("Authorization"), body))
        raw = json.dumps(ANSWER["body"]).encode()
        self.send_response(ANSWER["code"])
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    do_GET = do_POST = _do


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
HOME = tempfile.mkdtemp(prefix="cand-log-")


def door_json(url):
    with open(os.path.join(HOME, "door.json"), "w") as f:
        json.dump({"door": url, "key": "KEY-123"}, f)


def run(*args):
    env = dict(os.environ, REFOCUS_HOME=HOME, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    del SEEN[:]
    p = subprocess.run([sys.executable, "-B", CL] + list(args), env=env, capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout + p.stderr


try:
    check("the shipped client exists", os.path.isfile(CL), CL)
    if os.path.isfile(CL):
        door_json("http://127.0.0.1:%d" % srv.server_address[1])
        ANSWER.update(code=200, body={"ok": True, "day": "2026-12-31", "slots": [{"candidate": "Nate Flores", "kind": "booked", "slot": "2026-12-31 14:30"}]})
        rc, out = run("slots", "--day", "2026-12-31")
        check("slots: one GET /v1/candidates/slots?day=, with the key, exit 0", rc == 0 and SEEN == [("GET", "/v1/candidates/slots?day=2026-12-31", "Bearer KEY-123", None)] and "Nate Flores" in out, (rc, out, SEEN))
        ANSWER.update(code=200, body={"ok": True, "rows": [{"at": "12-30 14:02", "actor": "harper", "candidate": "Nate Flores", "kind": "offered", "slots": ["2026-12-31 14:30"], "summary": "offered two times"}]})
        rc, out = run("read", "--candidate", "Nate Flores", "--since", "2h")
        check("read: GET /v1/candidates with candidate and since, shows the row", rc == 0 and len(SEEN) == 1 and SEEN[0][1].startswith("/v1/candidates?") and "since=2h" in SEEN[0][1] and "candidate=Nate+Flores" in SEEN[0][1] and "1 row(s)" in out, (rc, out, SEEN))
        rc, out = run("read")
        check("read with no options asks for 24h", rc == 0 and "since=24h" in SEEN[0][1], SEEN)
        ANSWER.update(code=200, body={"ok": True, "logged": ["l1", "l2"], "notes": ["also offered to Eloy"]})
        rc, out = run("log", "--candidate", "Nate Flores", "--kind", "offered", "--slot", "2026-12-31 14:30", "--slot", "2026-12-31 15:00",
                      "--minutes", "30", "--channel", "text", "--summary", "offered Wed 2:30 or 3")
        body = SEEN[0][3] if SEEN else None
        check("log: one POST /v1/candidates with the existing schema, exit 0, says LOGGED", rc == 0 and len(SEEN) == 1 and SEEN[0][:3] == ("POST", "/v1/candidates", "Bearer KEY-123")
              and body == {"candidate": "Nate Flores", "kind": "offered", "slots": ["2026-12-31 14:30", "2026-12-31 15:00"], "minutes": 30, "channel": "text", "summary": "offered Wed 2:30 or 3"}
              and "LOGGED 2 line(s)" in out, (rc, out, SEEN))
        check("log never sends an actor: the door decides it", body is not None and "actor" not in body, body)
        ANSWER.update(code=409, body={"ok": False, "clash": "overlaps Nate's booked 2026-12-31 14:30"})
        rc, out = run("log", "--candidate", "Eloy", "--kind", "offered", "--slot", "2026-12-31 14:30")
        check("a clash (409): exit 3, nothing claimed logged", rc == 3 and "NOT LOGGED" in out and "LOGGED 1" not in out, (rc, out))
        ANSWER.update(code=200, body={"ok": True, "logged": ["l"], "notes": []})
        rc, out = run("log", "--candidate", "Eloy", "--kind", "reply_seen", "--summary", "said yes to Wed", "--take-offered", "--again")
        check("take-offered and again ride only when asked", rc == 0 and SEEN[0][3].get("take_offered") is True and SEEN[0][3].get("again") is True and SEEN[0][3]["slots"] == [], (rc, SEEN))
        rc, out = run("log", "--candidate", "Eloy", "--kind", "sent", "--summary", "first message")
        check("without them they are not sent", rc == 0 and "take_offered" not in SEEN[0][3] and "again" not in SEEN[0][3], SEEN)
        ANSWER.update(code=400, body={"ok": False, "error": "no such kind"})
        rc, out = run("log", "--candidate", "Eloy", "--kind", "sent")
        check("a door refusal (400): exit 2 with the door's words", rc == 2 and "REFUSED (400)" in out and "no such kind" in out, (rc, out))
        ANSWER.update(code=403, body={"ok": False, "error": "the candidate log is Omar's hiring; this key doesn't reach it"})
        rc, out = run("read")
        check("another person's key (403): exit 2, refused in words", rc == 2 and "REFUSED (403)" in out, (rc, out))
        ANSWER.update(code=200, body={"ok": True, "logged": [], "notes": []})
        for name, args in (("an unknown kind", ("--candidate", "A", "--kind", "chatted")),
                           ("no candidate", ("--kind", "sent")),
                           ("a blank candidate", ("--candidate", "  ", "--kind", "sent")),
                           ("a malformed slot", ("--candidate", "A", "--kind", "offered", "--slot", "tomorrow 2pm")),
                           ("a UTC-looking slot", ("--candidate", "A", "--kind", "offered", "--slot", "2026-12-31T14:30:00Z")),
                           ("an offer with no slot", ("--candidate", "A", "--kind", "offered")),
                           ("minutes below range", ("--candidate", "A", "--kind", "sent", "--minutes", "3")),
                           ("minutes not a number", ("--candidate", "A", "--kind", "sent", "--minutes", "half")),
                           ("a phone number in the summary", ("--candidate", "A", "--kind", "sent", "--summary", "texted 956-555-0142")),
                           ("an email in the summary", ("--candidate", "A", "--kind", "sent", "--summary", "mailed jose@example.com")),
                           ("a summary over 240 characters", ("--candidate", "A", "--kind", "sent", "--summary", "x" * 241)),
                           ("an unknown option", ("--candidate", "A", "--kind", "sent", "--delete", "1"))):
            rc, out = run("log", *args)
            check("malformed row refused before any request: " + name, rc == 2 and SEEN == [] and "REFUSED" in out, (rc, out, SEEN))
        for name, args in (("an unknown verb", ("delete",)), ("slots without a day", ("slots",)), ("slots with a bad day", ("slots", "--day", "12/31")),
                           ("read with a bad since", ("read", "--since", "yesterday"))):
            rc, out = run(*args)
            check("refused before any request: " + name, rc == 2 and SEEN == [] and "REFUSED" in out, (rc, out, SEEN))
        # only three paths
        env = dict(os.environ, REFOCUS_HOME=HOME)
        probe = ("import importlib.util as u,sys\nsys.dont_write_bytecode=True\ns=u.spec_from_file_location('c',%r);m=u.module_from_spec(s);s.loader.exec_module(m)\n"
                 "ok=0\nfor mp in (('GET','/v1/files/list'),('POST','/v1/files/put'),('DELETE','/v1/candidates'),('PUT','/v1/candidates'),('GET','/v1/candidates/../files/list'),('POST','/v1/candidates/slots'),('GET','/')):\n"
                 "    try:\n        m.call(*mp)\n    except m.Refused as e:\n        ok+=('not a candidate-log path' in str(e))\nprint(ok)\n" % CL)
        del SEEN[:]
        p = subprocess.run([sys.executable, "-B", "-c", probe], env=env, capture_output=True, text=True, timeout=60)
        check("any path but the three is refused in the client, with no request sent", p.stdout.strip() == "7" and SEEN == [], (p.stdout, p.stderr[-300:], SEEN))
        # no key, no door
        os.remove(os.path.join(HOME, "door.json"))
        rc, out = run("read")
        check("no door.json: NOT CONNECTED, exit 2, no request", rc == 2 and "NOT CONNECTED" in out and SEEN == [], (rc, out))
        door_json("http://127.0.0.1:9")
        rc, out = run("log", "--candidate", "A", "--kind", "sent")
        check("door unreachable: NOT SENT, nothing logged, exit 2", rc == 2 and "NOT SENT" in out and "Nothing was logged" in out, (rc, out))
finally:
    srv.shutdown()
    shutil.rmtree(HOME, ignore_errors=True)

# ---- the one stable door and the versions
jf_ok = os.path.isfile(JF)
if jf_ok:
    s = ilu.spec_from_file_location("jf_cand", JF)
    jf = ilu.module_from_spec(s)
    s.loader.exec_module(jf)
    check("jf.py names the candidates verb on the steward plugin's candidate-log script",
          jf.VERBS.get("candidates") == ("steward", ("skills", "candidate-log", "scripts", "candidate_log.py")), jf.VERBS)
    cache = tempfile.mkdtemp(prefix="jfcache-")
    try:
        if "candidates" not in jf.VERBS:
            raise KeyError("no candidates verb")
        for v, has in (("1.1.39", False), ("1.1.40", True)):
            d = os.path.join(cache, "steward", v, "skills", "candidate-log" if has else "files", "scripts")
            os.makedirs(d)
            open(os.path.join(d, "candidate_log.py" if has else "workfiles.py"), "w").write("#")
        got = jf.resolve("candidates", cache)
        check("jf.py finds the verb in the newest plugin version that has it", bool(got) and "1.1.40" in got, got)
        os.remove(os.path.join(cache, "steward", "1.1.40", "skills", "candidate-log", "scripts", "candidate_log.py"))
        check("jf.py says nothing found when only an old plugin is installed", jf.resolve("candidates", cache) is None)
    except KeyError:
        check("jf.py can resolve the candidates verb", False)
    finally:
        shutil.rmtree(cache, ignore_errors=True)
else:
    check("jf.py exists", False)
sj = json.load(open(os.path.join(ST, ".claude-plugin", "plugin.json")))["version"]
rj = json.load(open(os.path.join(ROOT, "plugins", "refocus", ".claude-plugin", "plugin.json")))["version"]
tc = open(os.path.join(ST, "scripts", "thread_client.py"), encoding="utf-8").read()
check("steward plugin.json is 1.1.40 or later and thread_client PLUGIN_VERSION says the same",  # 1.1.41: no longer pinned to one release
      tuple(int(x) for x in sj.split(".")) >= (1, 1, 40) and ('PLUGIN_VERSION = "%s"' % sj) in tc, (sj,))
check("refocus plugin.json is 1.8.2 (the door file jf.py changed)", rj == "1.8.2", rj)
check("the skill file exists and names the one fixed door", os.path.isfile(os.path.join(ST, "skills", "candidate-log", "SKILL.md"))
      and "jf.py candidates log" in open(os.path.join(ST, "skills", "candidate-log", "SKILL.md"), encoding="utf-8").read())

# ---- the standing rule on recruiting jobs, in the three places the Indeed rule is shown
sys.path.insert(0, os.path.dirname(RUNNER))
spec = ilu.spec_from_file_location("runner_candlog", RUNNER)
RN = ilu.module_from_spec(spec)
spec.loader.exec_module(RN)
WORDS = getattr(RN, "CANDIDATE_LOG", "")
check("MUST-FAIL the candidate-log rule exists and names read-before and log-after in the same run", bool(WORDS) and "jf.py candidates slots" in WORDS and "jf.py candidates log" in WORDS and "SAME run" in WORDS and "NOT logged" in WORDS, WORDS)
C = {"steward": "omar-samuel", "person": "omar"}
OFFER = "Offer Nate Flores Wednesday 2:30 for the phone screen and text him."
APPL = "Read the new applicants on Indeed and tell me who wrote."
BROW = "BROWSER JOB\nBROWSER PAGE: https://employers.indeed.com/\nReply to the candidate who asked about hours."
PLAIN = "List the files in Documents."
EXACT_ONLY = ("BROWSER JOB\nBROWSER PAGE: https://voice.google.com/\nSend this to Jose.\n\n<<<EXACT TEXT\nThanks for your application, "
              "can the interview be Monday?\nEXACT TEXT>>>")
if WORDS:
    for name, job in (("an offer job", OFFER), ("an applicants job", APPL), ("a browser job about a candidate", BROW)):
        check("preamble carries the rule: " + name, WORDS in RN.preamble(C, job), RN.preamble(C, job)[-300:])
    check("a plain job's preamble does not", WORDS not in RN.preamble(C, PLAIN))
    check("words only inside the EXACT TEXT block do not decide", not RN.recruiting_job(EXACT_ONLY) and WORDS not in RN.preamble(C, EXACT_ONLY))
    check("a longer word (candidates_old folder, interviewer-mail) does not match", not RN.recruiting_job("Open the candidates_old folder") and not RN.recruiting_job("Mail interviewer-mail@x.net"))
    check("an Indeed job gets BOTH rules, the account rule first", RN.INDEED_TABS in RN.preamble(C, BROW) and RN.preamble(C, BROW).index(RN.INDEED_TABS) < RN.preamble(C, BROW).index(WORDS))
    RD = tempfile.mkdtemp(prefix="cl-rn-")
    try:
        RN.RD = RD
        os.environ.pop("STEWARD_RUNNER", None)
        os.environ.pop("STEWARD_RUNNER_JOB", None)
        RN.off = lambda: False

        def fill():
            RN.bq_write([])
            for mid, job in (("R1", BROW), ("P1", PLAIN)):
                RN.bq_add(mid, 5.0, job)
        fill()
        block = RN.live_take()
        parts = block.split("---- JOB ")
        r1 = [p for p in parts if p.startswith("R1")]
        p1 = [p for p in parts if p.startswith("P1")]
        check("hook block: the recruiting job carries the rule once, the plain job does not", r1 and WORDS in r1[0] and p1 and WORDS not in p1[0] and block.count(WORDS) == 1, block[:700])
        fill()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            RN.browser_queue_cmd()
        q = out.getvalue()
        qr = [p for p in q.split("---- JOB ") if p.startswith("R1")]
        check("scheduled queue: the recruiting job carries the rule once", qr and WORDS in qr[0] and q.count(WORDS) == 1, q[:700])
    finally:
        shutil.rmtree(RD, ignore_errors=True)
else:
    check("preamble carries the rule (no rule in this runner)", False)

print("%d failed" % len(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
