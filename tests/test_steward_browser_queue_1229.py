# -*- coding: utf-8 -*-
# Steward 1.1.34 (pool-steward-browser-work-to-scheduled): a browser job is never started in a spawned claude -p session;
# it is queued for the scheduled browser task, which reads it first and posts the result to the room it came from.
# Offline. Run: python3 tests/test_steward_browser_queue_1229.py  (exit 0 = all pass)
# STEWARD_RUNNER_UNDER_TEST=<runner.py> runs it against today's runner (the must-fail control) or a mutant.
import importlib.util as ilu
import io
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.environ.get("STEWARD_RUNNER_UNDER_TEST") or os.path.join(ROOT, "plugins", "steward", "scripts", "runner.py")
sys.path.insert(0, os.path.dirname(RUNNER))
spec = ilu.spec_from_file_location("runner_under_test", RUNNER)
RN = ilu.module_from_spec(spec)
spec.loader.exec_module(RN)
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:400]), flush=True)
    if not cond:
        fails.append(name)


HEAD = "(A job for the laptop, from omar-samuel)\n\n"
BJOB = "BROWSER JOB\nBROWSER PAGE: https://employers.indeed.com/\nRead the new replies and tell me who wrote."
HOSTJOB = "Open https://voice.google.com/u/0/messages and read the last three texts."
PLAIN = "List the files in Documents."
C = {"steward": "omar-samuel", "person": "omar"}
TABLE_UP = {1: (0, "chrome.exe", 1.0), 2: (1, "cmd.exe", 2.0), 3: (2, "claude.exe", 3.0)}


class FakePopen:
    started = False

    def __init__(self, args, **kw):
        FakePopen.started, self.pid, self.returncode = True, os.getpid(), 0

    def communicate(self, inp=None, timeout=None):
        return b"ok", b""


POSTED = []


def fresh():
    RN.RD = tempfile.mkdtemp()
    RN.JOBS = os.path.join(RN.RD, "jobs")
    RN.STATE = os.path.join(RN.RD, "state.json")
    RN.STOPFILE, RN.LOCK = os.path.join(RN.RD, "STOP"), os.path.join(RN.RD, "tick.lock")
    RN.LOG, RN.PIDS = os.path.join(RN.RD, "runner.log"), os.path.join(RN.RD, "pids")
    os.environ.pop("STEWARD_RUNNER", None)
    os.makedirs(RN.JOBS)
    RN.TC.conf = lambda: C
    RN.find_claude = lambda: "/bin/true"
    RN.procs = lambda: TABLE_UP
    RN.record = lambda *a, **k: None
    RN.POPEN = FakePopen
    FakePopen.started = False
    del POSTED[:]
    RN.TC.post = lambda c, lines: (200, {"posted": [{"ok": True} for _ in lines]}) if POSTED.extend(lines) is None else (200, {})


def run_job(job, mid="m1"):
    fresh()
    json.dump({"mid": mid, "ts": 1.0, "job": job}, open(os.path.join(RN.JOBS, "%s.job.json" % mid), "w"))
    RN.run(mid)
    done = os.path.join(RN.JOBS, "%s.done.json" % mid)
    return json.load(open(done)) if os.path.exists(done) else {}


def main():
    for label, job in (("tagged", BJOB), ("host-only", HOSTJOB)):
        d = run_job(job)
        check("MUST-FAIL %s: a browser job routed to a spawned session never starts one" % label, not FakePopen.started)
        check("%s: the spawned session answers at once that it is queued" % label,
              "browser job, queued for" in (d.get("out") or "") and d.get("rc") == 0, d)
        q = RN.bq_read() if hasattr(RN, "bq_read") else []
        check("%s: it is in the queue file, verbatim" % label, len(q) == 1 and q[0]["job"] == job, q)
    d = run_job(PLAIN)
    check("a plain job still starts exactly as before", FakePopen.started and "--chrome" not in str(d))

    check("tagging: BROWSER JOB line", RN.browser_tagged(BJOB) if hasattr(RN, "browser_tagged") else False)
    check("tagging: sign-in hosts incl. subdomains", all(RN.browser_tagged("see https://%s/x" % h) for h in
          ("employers.indeed.com", "voice.google.com", "www.capitalone.com")) if hasattr(RN, "browser_tagged") else False)
    check("tagging: a lookalike host is not a browser job", not RN.browser_tagged("see https://notindeed.com.evil.test/") if hasattr(RN, "browser_tagged") else False)
    check("tagging: a plain job is not", not RN.browser_tagged(PLAIN) if hasattr(RN, "browser_tagged") else False)

    # the tick: a new seat line that is a browser job is queued, announced once, and never reaches the spawn path
    fresh()
    spawned = []
    RN.spawn = lambda *a: spawned.append(a)
    RN.read_new = lambda c, st, now: ([{"id": "L1", "ts": 5.0, "author_id": "omar-samuel", "kind": "bench", "via_door": False,
                                        "body": HEAD + BJOB, "chars": len(HEAD + BJOB)},
                                       {"id": "L2", "ts": 6.0, "author_id": "omar-samuel", "kind": "bench", "via_door": False,
                                        "body": HEAD + PLAIN, "chars": len(HEAD + PLAIN)}], 7.0)
    RN.tick(100.0) if not RN.off() else None
    q = RN.bq_read() if hasattr(RN, "bq_read") else []
    check("tick: the browser job is queued and not spawned; the plain job spawned", [x["mid"] for x in q] == ["L1"]
          and spawned == [("run", "L2")], (q, spawned))
    told = [l for l in POSTED if "queued for" in l.get("text", "")]
    check("tick: the room is told once, in the job's own room", len(told) == 1, POSTED)

    # drain: the scheduled task reads the queue first and posts the result
    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    try:
        RN.browser_queue_cmd()
    finally:
        sys.stdout = old
    check("browser-queue lists the job for the scheduled task", "JOB L1" in buf.getvalue() and "employers.indeed.com" in buf.getvalue(), buf.getvalue())
    del POSTED[:]
    rc = RN.browser_done_cmd("L1", "3 replies: Ana, Beto, Cris")
    check("browser-done posts the result to the room and empties the queue", rc == 0 and not RN.bq_read()
          and any("Ana, Beto" in l.get("text", "") for l in POSTED), (rc, POSTED))
    check("browser-done on an unknown job posts nothing", RN.browser_done_cmd("nope", "x") == 1)

    # a job nobody ran is answered, never silent
    fresh()
    RN.bq_add("L9", 1.0, BJOB)
    items = RN.bq_read()
    items[0]["queued"] = 1.0
    RN.bq_write(items)
    RN.bq_expire(C, 1.0 + RN.QUEUE_MAX_AGE_S + 5)
    d = json.load(open(os.path.join(RN.JOBS, "L9.done.json")))
    check("an expired queued job is answered did-NOT-run", "error" in d and not RN.bq_read(), d)

    # r2 (Shallum's block): a door that drops a client id it has seen must still carry BOTH the queued line and the real answer
    fresh()
    seen_ids, got = set(), []

    def dedupe_post(c, lines):
        ok = []
        for l in lines:
            if l["id"] in seen_ids:
                ok.append({"ok": False})
            else:
                seen_ids.add(l["id"])
                got.append(l["text"])
                ok.append({"ok": True})
        return 200, {"posted": ok}
    RN.TC.post = dedupe_post
    json.dump({"mid": "D1", "ts": 1.0, "job": BJOB}, open(os.path.join(RN.JOBS, "D1.job.json"), "w"))
    RN.run("D1")
    RN.report(C, {})
    RN.browser_done_cmd("D1", "REAL ANSWER: 3 replies")
    check("MUST-FAIL door that dedupes by id: the queued line AND the real answer both land",
          any("queued for" in t for t in got) and any("REAL ANSWER" in t for t in got), got)

    # a job is claimed when printed: a task that dies after a send never gets it twice
    fresh()
    RN.bq_add("K1", 1.0, BJOB)
    out = []
    for _ in range(2):
        buf = io.StringIO()
        old = sys.stdout
        sys.stdout = buf
        try:
            RN.browser_queue_cmd()
        finally:
            sys.stdout = old
        out.append(buf.getvalue())
    check("MUST-FAIL claim: the second browser-queue does not hand the same job out again",
          "employers.indeed.com" in out[0] and "employers.indeed.com" not in out[1] and "CLAIMED EARLIER" in out[1], out)

    # two writers at once never lose a job
    fresh()
    import threading
    ths = [threading.Thread(target=RN.bq_add, args=("T%d" % n, 1.0, BJOB)) for n in range(12)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    check("MUST-FAIL lock: 12 queue writers at once lose no job", len(RN.bq_read()) == 12, len(RN.bq_read()))

    for ok, txt in ((True, "check indeed.com/jobs for replies"), (True, "voice.google.com messages"), (False, "see notindeed.com"),
                    (False, "indeed.com.evil.test"), (False, "an indeed-like thing")):
        check("tagging bare host %r -> %s" % (txt, ok), RN.browser_tagged(txt) == ok)

    # r3 (Nathan): expiry, STOP, the send read-back, dedupe and the old-queue move each have a test that fails with the code gone
    EXJOB = BJOB + "\n<<<EXACT TEXT\nHi Ana, can you start Monday?\nEXACT TEXT>>>"
    fresh()
    RN.bq_add("X1", 1.0, EXJOB)
    RN.bq_add("X2", 1.0, EXJOB)
    RN.browser_done_cmd("X1", "did it\n<<<SENT AS READ BACK\nHi Ana, can you start Monday?\nSENT AS READ BACK>>>")
    RN.browser_done_cmd("X2", "did it\n<<<SENT AS READ BACK\nHi Ana, can you start Tuesday?\nSENT AS READ BACK>>>")
    texts = [l["text"] for l in POSTED]
    check("send read-back: a matching read-back is confirmed", any("EXACT TEXT MATCHES" in t for t in texts), texts)
    check("send read-back: a different read-back is NOT confirmed", any("EXACT TEXT NOT CONFIRMED" in t and "different" in t for t in texts), texts)

    fresh()
    first = RN.bq_add("Y1", 1.0, BJOB)
    second = RN.bq_add("Y1", 1.0, BJOB)
    check("dedupe: the same job queued twice is one entry", first is True and second is False and len(RN.bq_read()) == 1, RN.bq_read())

    fresh()
    RN.bq_add("E1", 1.0, BJOB)
    RN.bq_add("E2", 1.0, BJOB)
    items = RN.bq_read()
    items[0]["queued"] = 1.0
    items[1]["queued"] = 1.0 + RN.QUEUE_MAX_AGE_S
    RN.bq_write(items)
    RN.bq_expire(C, 1.0 + RN.QUEUE_MAX_AGE_S + 5)
    check("expiry: only the job past 36 h is answered and dropped", [i["mid"] for i in RN.bq_read()] == ["E2"]
          and os.path.exists(os.path.join(RN.JOBS, "E1.done.json")) and not os.path.exists(os.path.join(RN.JOBS, "E2.done.json")), RN.bq_read())

    fresh()
    RN.spawn = lambda *a: None
    RN.stop_all = lambda *a, **k: []
    RN.bq_add("S1", 3.0, BJOB)
    RN.bq_add("S2", 9.0, BJOB)
    STOPLINE = HEAD + "STOP"
    RN.read_new = lambda c, st, now: ([{"id": "ST", "ts": 6.0, "author_id": "omar-samuel", "kind": "bench", "via_door": False,
                                        "body": STOPLINE, "chars": len(STOPLINE)}], 7.0)
    RN.tick(100.0)
    check("STOP: it drops the queued browser job older than it and keeps the newer one", [i["mid"] for i in RN.bq_read()] == ["S2"], RN.bq_read())

    fresh()
    spawned2 = []
    RN.spawn = lambda *a: spawned2.append(a)
    RN.read_new = lambda c, st, now: ([], 7.0)
    json.dump({"queue": [{"mid": "OLD1", "ts": 2.0, "job": BJOB}, {"mid": "OLD2", "ts": 2.0, "job": PLAIN}]}, open(RN.STATE, "w"))
    RN.tick(100.0)
    check("old queue: a browser job already waiting in the old queue moves to the browser queue, is not spawned; the plain one is",
          [i["mid"] for i in RN.bq_read()] == ["OLD1"] and spawned2 == [("run", "OLD2")], (RN.bq_read(), spawned2))
    print("\n%d failed" % len(fails) if fails else "\nall pass")
    sys.exit(1 if fails else 0)


main()
