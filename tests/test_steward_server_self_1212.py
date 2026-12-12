# -*- coding: utf-8 -*-
# Steward 1.1.31 (2026-12-12, build samuel-laptop-mail-one-answer): one steward, one answer. Omar asked Samuel on his
# laptop "did you get my email?" and the laptop said it can't check email, while Samuel on Telegram (the seat with the
# samuel@ mailbox) said yes. This proves the laptop body is told, at every waking and on that very prompt, to ask its
# server self instead of refusing, and that `steward.py ask` brings back the server seat's own mail read, labelled.
# Offline: the Brain door is stubbed; the thread door is a local HTTP server on 127.0.0.1 standing in for
# steward_door.py's /ask and /thread (same request and reply shapes as the live door).
# Run: python tests/test_steward_server_self_1212.py   (exit 0 = all pass). STEWARD_TEST_BASE=<dir> runs it against
# another checkout (the must-fail control on 1.1.30).
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer as HTTPServer   # threaded: a slow read never queues the next check

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get("STEWARD_TEST_BASE") or os.path.join(HERE, "..")
HOOK_DIR = os.path.join(BASE, "plugins", "steward", "scripts")
STEWARD_PY = os.path.join(BASE, "plugins", "steward", "skills", "start", "scripts", "steward.py")
FAILS = []
REFUSALS = ("can't check", "cannot check", "can't open", "cannot open", "no access", "don't have access")


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:600]))
    if not cond:
        FAILS.append(name)


SEAT_ANSWER = ("Yes. Omar's email \"Indeed posting for the HVAC helper\" reached samuel@ at 9:58 this morning; "
               "I read it in my mailbox. He asks for the posting to go up Monday.")
ASKED = []
MODE = {"get": "ok", "post": "ok"}   # get: ok | drop (close without a reply) | slow (6 s, no answer) | empty (no answer,
# at once); post: ok | drop (nothing posted, no reply) | unverified (posted, then the live door's 200 ok:false + mid) |
# posted-drop (posted, then no reply)
PROMISES = ("has that hand", "holds hands", "answers it on telegram right now", "is looking", "it's looking",
            "server side is looking", "holds it")


class FakeThreadDoor(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        if self.headers.get("Authorization") != "Bearer tok":
            return self._send(401, {"error": "no"})
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path.startswith("/ask"):
            if MODE["post"] == "drop":
                self.close_connection = True
                return
            if MODE["post"] == "unverified":     # the live Door.ask: ROOM.say posted it, ROOM.message read-back failed
                ASKED.append(body.get("text"))
                return self._send(200, {"id": body.get("id"), "ok": False, "mid": 501})
            if MODE["post"] == "posted-drop":
                ASKED.append(body.get("text"))
                self.close_connection = True
                return
            ASKED.append(body.get("text"))
            return self._send(200, {"id": body.get("id"), "ok": True, "mid": 501})
        self._send(404, {"error": "?"})

    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer tok":
            return self._send(401, {"error": "no"})
        if self.path.startswith("/thread"):
            if MODE["get"] == "drop":
                self.close_connection = True
                return
            if MODE["get"] == "empty":
                return self._send(200, {"lines": []})
            if MODE["get"] == "slow":
                time.sleep(6)
                return self._send(200, {"lines": []})
            lines = [{"id": 500, "kind": "bench", "body": "(On the laptop) earlier", "reply_to": None}]
            if ASKED:
                lines.append({"id": 502, "kind": "say", "reply_to": 501, "body": SEAT_ANSWER})
            return self._send(200, {"lines": lines})
        self._send(404, {"error": "?"})


def load(home, linked):
    os.environ["STEWARD_HOME"] = home
    os.environ.pop("STEWARD_RUNNER_JOB", None)
    for m in ("hook", "steward", "thread_client", "mirror", "server_hands"):
        sys.modules.pop(m, None)
    sys.path.insert(0, HOOK_DIR)
    hook = importlib.import_module("hook")
    S = hook.S
    S.conf = lambda: {"door": "https://door.invalid", "key": "x"}
    S.house_machine = lambda: False
    S.has_wake_block = lambda: True
    hook.yields_to_org_copy = lambda: False
    hook.M.on = lambda w: False
    hook.TC.on_prompt = lambda ev: ""
    hook.laptop_runner = lambda ev: None
    hook.TC.conf = (lambda: {"base": "http://x", "token": "tok", "person": "omar", "steward": "omar-samuel"}) \
        if linked else (lambda: None)
    hook.sitdown = lambda w: None

    def door(method, path, body=None, timeout=60):
        if path == "/v1/whoami":
            return {"kind": "steward", "agent": "SAMUEL", "person": "omar"}
        if path == "/v1/formation":
            return {"parts": [], "accounting": {"declared": 0, "read": 0}}
        if path == "/v1/steward":
            return {"state": "landed", "person": "omar"}
        raise AssertionError("unexpected door call " + path)
    S.door = door
    return hook


def fire(hook, ev):
    ev = dict(ev, session_id="s1", transcript_path="")
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(ev).encode("utf-8")))
    out, real = io.StringIO(), sys.stdout
    sys.stdout = out
    try:
        hook.main()
    finally:
        sys.stdout, sys.stdin = real, sys.__stdin__
    return out.getvalue()


# 1. waking: a landed steward's every waking carries the rule, with the exact ask command
home = tempfile.mkdtemp(prefix="srvself-")
hook = load(home, linked=True)
w = fire(hook, {"hook_event_name": "SessionStart", "source": "startup"})
check("waking: carries ONE STEWARD, ONE ANSWER", "ONE STEWARD, ONE ANSWER" in w, w)
check("waking: names the ask command with steward.py", " ask \"" in w and "steward.py" in w, w)
check("waking: forbids saying you can't", "do not say you can't" in w, w)
check("waking: promises no hand (H1: the list is hints)", not any(x in w.lower() for x in PROMISES) and "differs from steward to steward" in w, w)
check("waking: keeps sent / awaiting / read-failed / not-sent apart", all(x in w for x in ("NO ANSWER YET: the question was sent and is awaiting its reply", "SENT, ANSWER READ FAILED", "NOT LINKED: the question was NOT sent")), w)
check("waking: answer names where it was read", "I checked on my server side" in w, w)
check("waking: names a mailbox as something the server MAY have", "may have hands" in w and "mailbox" in w, w)
check("waking: linked laptop is not told it is unlinked", "THIS LAPTOP IS NOT LINKED" not in w, w)

# 2. Omar's exact kind of turn: the prompt carries the nudge to ask the server self
o = fire(hook, {"hook_event_name": "UserPromptSubmit", "prompt": "Samuel did you get my email?"})
check("email prompt: nudge to ask the server self", "server self" in o and " ask \"" in o, o)
check("email prompt: names email", "email" in o.lower(), o)
o_es = fire(hook, {"hook_event_name": "UserPromptSubmit", "prompt": "Samuel recibiste mi correo?"})
check("Spanish email prompt: nudged too", "server self" in o_es and " ask \"" in o_es, o_es)
o_none = fire(hook, {"hook_event_name": "UserPromptSubmit", "prompt": "rename this folder to 2026 taxes please"})
check("a prompt with no server-hand word: no nudge", "server self" not in o_none, o_none)
# The words lean wide on purpose (Nathan's pin 2, r1): "in that case" or "schedule" also nudge. A false match costs one
# context line; a missed one costs a wrong "I can't". So this test does not claim the nudge fires only on server hands.
o_cal = fire(hook, {"hook_event_name": "UserPromptSubmit", "prompt": "what do I have tomorrow on my calendar"})
check("calendar prompt: nudged (every server hand, not only mail)", "calendar" in o_cal and "server self" in o_cal, o_cal)

# 3. a job from the seat itself never asks the seat back: neither the prompt nudge nor the waking rule (Nathan's pin 1,
# r1: the waking path's guard survived a mutant because only the nudge was tested)
os.environ["STEWARD_RUNNER_JOB"] = "777"
o_job = fire(hook, {"hook_event_name": "UserPromptSubmit", "prompt": "did you get my email?"})
check("runner job: no nudge (no loop back to the seat)", "server self" not in o_job, o_job)
hook_j = load(tempfile.mkdtemp(prefix="srvself-"), linked=True)
os.environ["STEWARD_RUNNER_JOB"] = "777"       # load() clears it, so set it again after
w_job = fire(hook_j, {"hook_event_name": "SessionStart", "source": "startup"})
check("runner job: a waking carries no ONE STEWARD rule", "ONE STEWARD" not in w_job and "server self" not in w_job, w_job)
os.environ.pop("STEWARD_RUNNER_JOB", None)
w_ok = fire(hook_j, {"hook_event_name": "SessionStart", "source": "startup"})
check("the same waking outside a job does carry it (the check above is not vacuous)", "ONE STEWARD" in w_ok, w_ok)

# 4. an unlinked laptop is told what to say instead of a bare "I can't"
home2 = tempfile.mkdtemp(prefix="srvself-")
hook2 = load(home2, linked=False)
w2 = fire(hook2, {"hook_event_name": "SessionStart", "source": "startup"})
check("unlinked waking: says NOT LINKED, not sent, and Telegram", "NOT LINKED" in w2 and "was not sent" in w2 and "Telegram" in w2, w2)
check("unlinked waking: promises no hand and claims no check", not any(x in w2.lower() for x in PROMISES), w2)
o2 = fire(hook2, {"hook_event_name": "UserPromptSubmit", "prompt": "did you get my email?"})
check("unlinked prompt: nudged with 'not sent', 'haven't checked' and Telegram", "haven't checked that yet" in o2 and "was not sent" in o2 and "Telegram" in o2, o2)
check("unlinked prompt: promises no hand, claims no check", not any(x in o2.lower() for x in PROMISES) and "checked on" not in o2, o2)
# Bez's H1 acceptance: a hand the server may well not have (12-12: Haru's seat had no calendar or work-mail credentials)
o2c = fire(hook2, {"hook_event_name": "UserPromptSubmit", "prompt": "what's on my work calendar tomorrow?"})
check("unlinked, calendar (a hand the server may lack): no promise it exists, no claim it was checked",
      "the calendar" in o2c and not any(x in o2c.lower() for x in PROMISES) and "checked on" not in o2c
      and "haven't checked" in o2c, o2c)
o_lc = fire(hook, {"hook_event_name": "UserPromptSubmit", "prompt": "what's on my work calendar tomorrow?"})
check("linked, calendar: asks, and leaves whether the server has it to the server", "for it to say" in o_lc and
      " ask \"" in o_lc and not any(x in o_lc.lower() for x in PROMISES), o_lc)

# 5. the ask itself: steward.py ask returns the seat's own mail read, labelled as from the server self
srv = HTTPServer(("127.0.0.1", 0), FakeThreadDoor)
srv.handle_error = lambda *a: None   # the stub answering a read the CLI already cut short (BrokenPipe) is expected
threading.Thread(target=srv.serve_forever, daemon=True).start()
home3 = tempfile.mkdtemp(prefix="srvself-")
with open(os.path.join(home3, "thread.json"), "w") as f:
    json.dump({"base": "http://127.0.0.1:%d" % srv.server_port, "token": "tok", "person": "omar",
               "steward": "omar-samuel", "person_name": "Omar"}, f)
env = dict(os.environ, STEWARD_HOME=home3, STEWARD_IGNORE_HOUSE="1")   # tests only, as every steward test
env.pop("STEWARD_RUNNER_JOB", None)
q = "Did Omar's email reach you today? He asked me on the laptop."
r = subprocess.run([sys.executable, STEWARD_PY, "ask", q, "--wait", "10"], env=env, capture_output=True, text=True,
                   timeout=60)
check("ask: the question reached the seat word for word", ASKED == [q], ASKED)
check("ask: exit 0", r.returncode == 0, (r.returncode, r.stdout, r.stderr))
check("ask: ANSWER is the seat's mail read", ("ANSWER" in r.stdout and "reached samuel@ at 9:58" in r.stdout), r.stdout)
check("ask: labelled as from the server self", "from your server self" in r.stdout, r.stdout)
check("ask: no refusal anywhere", not any(x in r.stdout.lower() for x in REFUSALS), r.stdout)
r2 = subprocess.run([sys.executable, STEWARD_PY, "ask-read", "501", "--wait", "5"], env=env, capture_output=True,
                    text=True, timeout=60)
check("ask-read <mid>: reads the same answer later", r2.returncode == 0 and "reached samuel@" in r2.stdout,
      (r2.returncode, r2.stdout, r2.stderr))
check("ask: says sent and awaiting, not 'looking'", "sent; awaiting" in r.stdout and "looking" not in r.stdout.lower(), r.stdout)

# 5b. H2: the question is accepted, then the answer read drops. Through the real CLI.
del ASKED[:]
MODE["get"] = "drop"
rd = subprocess.run([sys.executable, STEWARD_PY, "ask", q, "--wait", "10"], env=env, capture_output=True, text=True,
                    timeout=60)
check("H2 ask: accepted POST then dropped GET -> SENT, ANSWER READ FAILED, exit 10, with the id",
      rd.returncode == 10 and "SENT, ANSWER READ FAILED" in rd.stdout and "501" in rd.stdout, (rd.returncode, rd.stdout, rd.stderr))
check("H2 ask: points to ask-read 501, never 'Nothing was changed'", "ask-read 501" in rd.stdout and
      "nothing was changed" not in (rd.stdout + rd.stderr).lower(), rd.stdout + rd.stderr)
check("H2 ask: the question was sent once", ASKED == [q], ASKED)
rr = subprocess.run([sys.executable, STEWARD_PY, "ask-read", "501", "--wait", "5"], env=env, capture_output=True,
                    text=True, timeout=60)
check("H2 ask-read: a dropped read -> SENT, ANSWER READ FAILED, exit 10, never 'Nothing was changed'",
      rr.returncode == 10 and "SENT, ANSWER READ FAILED" in rr.stdout and "nothing was changed" not in
      (rr.stdout + rr.stderr).lower(), (rr.returncode, rr.stdout, rr.stderr))
MODE["get"] = "ok"
rk = subprocess.run([sys.executable, STEWARD_PY, "ask-read", "501", "--wait", "5"], env=env, capture_output=True,
                    text=True, timeout=60)
check("H2 recovery: ask-read 501 then reads the reply, with no second ask", rk.returncode == 0 and
      "reached samuel@" in rk.stdout and ASKED == [q], (rk.returncode, rk.stdout, ASKED))

# 5c. Bez's hold on r3: the live Door.ask can POST the question and then fail its own read-back, answering 200
# ok:false WITH the mid. That is never NOT SENT: the mid is kept and the reply is read by it, with no second ask.
del ASKED[:]
MODE["post"] = "unverified"
ru = subprocess.run([sys.executable, STEWARD_PY, "ask", q, "--wait", "10"], env=env, capture_output=True, text=True,
                    timeout=60)
check("partial success (200 ok:false + mid): POSTED, NOT VERIFIED with the id, never NOT SENT",
      "POSTED, NOT VERIFIED" in ru.stdout and "501" in ru.stdout and "NOT SENT" not in ru.stdout, (ru.returncode, ru.stdout))
check("partial success: the reply is read by that id (exit 0, the seat's answer), one post only",
      ru.returncode == 0 and "reached samuel@" in ru.stdout and ASKED == [q], (ru.returncode, ru.stdout, ASKED))
del ASKED[:]
MODE["get"] = "drop"
ru2 = subprocess.run([sys.executable, STEWARD_PY, "ask", q, "--wait", "10"], env=env, capture_output=True, text=True,
                     timeout=60)
check("partial success, then the read drops: SENT, ANSWER READ FAILED with 501 and ask-read 501, one post",
      ru2.returncode == 10 and "ask-read 501" in ru2.stdout and "NOT SENT" not in ru2.stdout and ASKED == [q],
      (ru2.returncode, ru2.stdout, ASKED))
MODE["get"] = "ok"

# 5c2. the reply to the POST is lost (posted or not, unknown): no promise that asking again is safe, no --id
for pm in ("drop", "posted-drop"):
    del ASKED[:]
    MODE["post"] = pm
    rp = subprocess.run([sys.executable, STEWARD_PY, "ask", q, "--wait", "10"], env=env, capture_output=True,
                        text=True, timeout=60)
    low = rp.stdout.lower()
    check("lost POST reply (%s): NOT CONFIRMED SENT, exit 6, says not to ask again, no safe-repeat promise" % pm,
          rp.returncode == 6 and "NOT CONFIRMED SENT" in rp.stdout and "do not ask it again" in low and
          "safe" not in low and "--id" not in rp.stdout and "nothing was changed" not in low, (rp.returncode, rp.stdout))
MODE["post"] = "ok"
rx = subprocess.run([sys.executable, STEWARD_PY, "ask", q, "--id", "x"], env=env, capture_output=True, text=True,
                    timeout=30)
check("there is no --id: a repeat by the same id is not offered", rx.returncode != 0 and "unrecognized" in rx.stderr,
      (rx.returncode, rx.stderr[-200:]))

# 5d. the clock: every read and sleep is cut to what is left of the total wait (Bez's probe: two slow reads ran r1's
# 100 s wait to 121 s). Here each read takes 6 s, longer than the whole --wait 3: the read itself must be cut at 3 s
# (r1's loop gave every read 60 s and slept a fixed 3 s after it, so it ran to about 9 s).
MODE["get"] = "slow"
t0 = time.monotonic()
rs = subprocess.run([sys.executable, STEWARD_PY, "ask-read", "501", "--wait", "3"], env=env, capture_output=True,
                    text=True, timeout=60)
el = time.monotonic() - t0
check("budget: a read slower than the whole wait is cut to the wait (ends by 3 s + 1.5 s python start; r1's loop ~9 s)", el <= 4.5,
      (round(el, 2), rs.returncode, rs.stdout))
print("  (budget timings: --wait 3 took %.2f s)" % el)
check("budget: cut short by the budget = NO ANSWER YET (exit 8; still awaiting), never read-failed or nothing-changed",
      rs.returncode == 8 and "NO ANSWER YET" in rs.stdout and "nothing was changed" not in (rs.stdout + rs.stderr).lower(),
      (rs.returncode, rs.stdout))
t0 = time.monotonic()
rs2 = subprocess.run([sys.executable, STEWARD_PY, "ask-read", "501", "--wait", "6"], env=env, capture_output=True,
                     text=True, timeout=60)
el2 = time.monotonic() - t0
check("budget: no sleep runs past the wait (--wait 6, one read cut at 6 s: ends by 6 s + 1.5 s; r1's loop ~9 s)", el2 <= 7.5 and
      rs2.returncode == 8, (round(el2, 2), rs2.returncode, rs2.stdout))
# Nathan's surviving mutant on r3 (the sleep was not cut to what is left): a reply-less read that comes back at once,
# with --wait 1, must end by about 1 s; a fixed 3 s sleep would run it past 3 s.
MODE["get"] = "empty"
t0 = time.monotonic()
re_ = subprocess.run([sys.executable, STEWARD_PY, "ask-read", "501", "--wait", "1"], env=env, capture_output=True,
                     text=True, timeout=60)
el3 = time.monotonic() - t0
check("budget: the sleep after a fast empty read is cut to what is left (--wait 1 ends by 2.2 s; a fixed 3 s sleep: 3+)",
      el3 <= 2.2 and re_.returncode == 8, (round(el3, 2), re_.returncode, re_.stdout, re_.stderr[-200:]))
MODE["get"] = "ok"
srv.shutdown()

# 6. an unlinked ask says NOT LINKED (exit 9), never a bare refusal
home4 = tempfile.mkdtemp(prefix="srvself-")
r3 = subprocess.run([sys.executable, STEWARD_PY, "ask", "did you get my email", "--wait", "1"],
                    env=dict(env, STEWARD_HOME=home4), capture_output=True, text=True, timeout=30)
check("unlinked ask: NOT LINKED, not sent, nothing read, exit 9, Telegram, no promise", r3.returncode == 9 and
      "NOT LINKED" in r3.stdout and "NOT sent and nothing was read" in r3.stdout and "Telegram" in r3.stdout and
      not any(x in r3.stdout.lower() for x in PROMISES), (r3.returncode, r3.stdout, r3.stderr))

# 7. the default wait stays under Claude Code's own 120 s cut on a Bash call
src = open(STEWARD_PY, encoding="utf-8").read()
check("ask default wait is 100 s and the whole command is capped at 110 s (under the 120 s Bash cut)",
      'ak.add_argument("--wait", type=int, default=100)' in src and "TOTAL_CAP = 110" in src and
      "min(int(a.wait), TOTAL_CAP)" in src)

# 8. versions held together
pj = json.load(open(os.path.join(BASE, "plugins", "steward", ".claude-plugin", "plugin.json"), encoding="utf-8"))
tc = open(os.path.join(HOOK_DIR, "thread_client.py"), encoding="utf-8").read()
check("plugin.json and thread_client both 1.1.31", pj["version"] == "1.1.31" and 'PLUGIN_VERSION = "1.1.31"' in tc,
      pj["version"])

print("\n%d FAIL" % len(FAILS) if FAILS else "\nALL PASS")
sys.exit(1 if FAILS else 0)
