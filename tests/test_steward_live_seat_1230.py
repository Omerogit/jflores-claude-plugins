# -*- coding: utf-8 -*-
# Steward 1.1.38 (pool-steward-browser-jobs-to-live-seat-1230): a laptop job that needs the browser OR the calendar is never
# started in a spawned `claude -p` (no Claude-in-Chrome, no calendar connector there: 5 dead jobs 12-29, 2 on 12-30, a
# calendar write refused 13:06 12-29). It waits in the runner's queue; the person's own open Claude Code session takes it at
# its next turn through the hook. With no session open the room is told plainly that it is WAITING and nothing ran.
# Offline. Run: python3 tests/test_steward_live_seat_1230.py  (exit 0 = all pass)
# STEWARD_RUNNER_UNDER_TEST=<runner.py> / STEWARD_HOOK_UNDER_TEST=<hook.py> run it against today's 1.1.37 (must-fail control).
import importlib.util as ilu
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "plugins", "steward", "scripts")
RUNNER = os.environ.get("STEWARD_RUNNER_UNDER_TEST") or os.path.join(SCRIPTS, "runner.py")
HOOK = os.environ.get("STEWARD_HOOK_UNDER_TEST") or os.path.join(SCRIPTS, "hook.py")
sys.path.insert(0, os.path.dirname(RUNNER))
spec = ilu.spec_from_file_location("runner_live_seat", RUNNER)
RN = ilu.module_from_spec(spec)
spec.loader.exec_module(RN)
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:500]), flush=True)
    if not cond:
        fails.append(name)


HEAD = "(A job for the laptop, from omar-samuel)\n\n"
BJOB = "BROWSER JOB\nBROWSER PAGE: https://employers.indeed.com/\nRead the new replies and tell me who wrote."
CJOB = "Put Fernando Rodriguez's interview on Omar's calendar for Mon 1-04 at 11:00, with his phone in the notes."
CJOB2 = "Move the 8:30 team interview on the Calendar to Monday."
EXACT_CAL = "Text Jose this.\n\n<<<EXACT TEXT\nI put it on my calendar, see you Monday.\nEXACT TEXT>>>"
PLAIN = "List the files in Documents."
C = {"steward": "omar-samuel", "person": "omar"}
TABLE = {1: (0, "explorer.exe", 1.0), 50: (1, "claude.exe", 50.0)}
POSTED = []


def fresh(session_up):
    RN.RD = tempfile.mkdtemp(prefix="thomas-ls-")
    RN.JOBS = os.path.join(RN.RD, "jobs")
    RN.STATE = os.path.join(RN.RD, "state.json")
    RN.STOPFILE, RN.LOCK = os.path.join(RN.RD, "STOP"), os.path.join(RN.RD, "tick.lock")
    RN.LOG, RN.PIDS = os.path.join(RN.RD, "runner.log"), os.path.join(RN.RD, "pids")
    os.environ.pop("STEWARD_RUNNER", None)
    os.environ.pop("STEWARD_RUNNER_JOB", None)
    os.makedirs(RN.JOBS)
    os.makedirs(RN.PIDS)
    if session_up:          # what register_session writes for the person's open session (pid 50, created 50.0)
        json.dump({"kind": "session", "pid": 50, "created": 50.0, "at": 1.0}, open(os.path.join(RN.PIDS, "session-abc.json"), "w"))
    RN.TC.conf = lambda: C
    RN.find_claude = lambda: "/bin/true"
    RN.procs = lambda: TABLE
    del POSTED[:]
    RN.TC.post = lambda c, lines: (200, {"posted": [{"ok": True} for _ in lines]}) if POSTED.extend(lines) is None else (200, {})
    spawned = []
    RN.spawn = lambda *a: spawned.append(a)
    return spawned


def line(i, ts, job):
    return {"id": i, "ts": ts, "author_id": "omar-samuel", "kind": "bench", "via_door": False, "body": HEAD + job,
            "chars": len(HEAD + job)}


def texts():
    return [l.get("text", "") for l in POSTED]


def main():
    has = hasattr(RN, "live_seat_job") and hasattr(RN, "live_take")

    # 1. the tick: a calendar job is not spawned (today's 1.1.37 spawns it: the must-fail); browser too; plain still spawns
    spawned = fresh(session_up=True)
    RN.read_new = lambda c, st, now: ([line("L1", 5.0, CJOB), line("L2", 6.0, BJOB), line("L3", 7.0, PLAIN)], 8.0)
    RN.tick(100.0)
    q = RN.bq_read()
    check("MUST-FAIL tick: a calendar job is never spawned blind; it waits in the queue",
          ("run", "L1") not in spawned and "L1" in [x["mid"] for x in q], (spawned, q))
    check("tick: the browser job waits too, and the plain job still spawns", [x["mid"] for x in q] == ["L1", "L2"]
          and spawned == [("run", "L3")], (spawned, q))
    check("tick: each queued job records what it needs", [x.get("need") for x in q] == ["calendar", "browser"], q)
    handed = [t for t in texts() if "queued for the Claude Code session open on the laptop" in t]
    check("MUST-FAIL tick, session open: the room is told each job is queued for the open session, once each",
          len(handed) == 2 and any("calendar job" in t for t in handed) and any("browser job" in t for t in handed), texts())

    # 2. no session open: the room is told plainly it is WAITING and nothing ran, never a silent queue
    fresh(session_up=False)
    RN.read_new = lambda c, st, now: ([line("W1", 5.0, CJOB2)], 8.0)
    RN.tick(100.0)
    w = [t for t in texts() if "WAITING" in t]
    check("MUST-FAIL tick, no session: the room hears WAITING, no session open, nothing ran",
          len(w) == 1 and "no Claude Code session is open" in w[0] and "nothing ran" in w[0], texts())
    fresh(session_up=True)  # a record is there, but pid 50 is now another process (created later): that session closed
    check("no session: a closed session's record (pid reused) does not count as open",
          has and RN.live_session_up({1: (0, "explorer.exe", 1.0), 50: (1, "claude.exe", 999.0)}) is False
          and RN.live_session_up(TABLE) is True)

    # 3. the open session takes them: shown once, claimed, with the answer command; the answer reaches the room
    fresh(session_up=True)
    RN.bq_add("L1", 5.0, HEAD + CJOB)
    RN.bq_add("L2", 6.0, HEAD + BJOB)
    block = RN.live_take() if has else ""
    check("MUST-FAIL live_take: both jobs are put in front of the session with their ids and words",
          "JOB L1" in block and "JOB L2" in block and "Fernando Rodriguez" in block and "employers.indeed.com" in block, block)
    check("live_take: the job head line is not repeated to the session", "(A job for the laptop" not in block, block)
    check("live_take: it says how to answer, by this runner's full path", has and RN.done_command() in block
          and os.path.join(RN.HERE, "runner.py") in block, block)
    check("live_take: a job is shown once (claimed), never twice", has and RN.live_take() == ""
          and all(i.get("claimed") for i in RN.bq_read()), RN.bq_read())
    del POSTED[:]
    rc = RN.browser_done_cmd("L1", "On the calendar Mon 1-04 11:00, phone in the notes.")
    check("the session's answer is posted to the room and leaves the queue", rc == 0
          and any("Mon 1-04 11:00" in t for t in texts()) and [i["mid"] for i in RN.bq_read()] == ["L2"], (rc, texts()))

    # 4. never inside a runner job, never when the runner is off
    fresh(session_up=True)
    RN.bq_add("R1", 5.0, HEAD + BJOB)
    os.environ["STEWARD_RUNNER_JOB"] = "x1"
    check("a spawned runner job never takes the queue", has and RN.live_take() == "")
    os.environ.pop("STEWARD_RUNNER_JOB")
    os.environ["STEWARD_RUNNER"] = "off"
    check("STEWARD_RUNNER=off: nothing is taken", has and RN.live_take() == "")
    os.environ.pop("STEWARD_RUNNER")
    check("...and the job is still there for the next session", has and "JOB R1" in RN.live_take())

    # 5. tagging: the calendar word decides only in the instruction part
    check("tagging: calendar / Calendar / calendars route", has and all(RN.live_seat_job(j) == "calendar" for j in
          (CJOB, CJOB2, "Read both calendars for tomorrow.")))
    check("tagging: 'calendar' inside the EXACT TEXT block is the message, not the errand", has and RN.live_seat_job(EXACT_CAL) == "")
    check("tagging: a plain job needs nothing", has and RN.live_seat_job(PLAIN) == "")
    check("tagging: not a calendar job for a word that only contains it", has and RN.live_seat_job("Open calendaring.txt") == "")
    check("tagging: browser wins when both", has and RN.live_seat_job(BJOB + "\nthen add it to the calendar") == "browser")

    # 6. a calendar job that reached a spawned session anyway is answered at once, never started
    fresh(session_up=False)
    started = []

    class P:
        def __init__(self, a, **k):
            started.append(a)
            self.pid, self.returncode = os.getpid(), 0

        def communicate(self, inp=None, timeout=None):
            return b"ok", b""
    RN.POPEN = P
    RN.record = lambda *a, **k: None
    json.dump({"mid": "S1", "ts": 1.0, "job": HEAD + CJOB}, open(os.path.join(RN.JOBS, "S1.job.json"), "w"))
    RN.run("S1")
    d = json.load(open(os.path.join(RN.JOBS, "S1.done.json")))
    check("MUST-FAIL run: a calendar job in a spawned session starts nothing and says it waits", not started
          and "WAITING" in (d.get("out") or "") and [i["mid"] for i in RN.bq_read()] == ["S1"], (started, d))

    # 7. the hook: the person's next prompt (and a waking) carries the queued jobs; a runner job's hook does not
    sh = tempfile.mkdtemp(prefix="thomas-ls-home-")
    try:
        rd = os.path.join(sh, "runner")
        os.makedirs(rd)
        with open(os.path.join(rd, "browser-queue.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"mid": "H1", "ts": 5.0, "job": HEAD + CJOB, "queued": 5.0, "need": "calendar"}) + "\n")
        env = dict(os.environ, STEWARD_HOME=sh, STEWARD_IGNORE_HOUSE="1", STEWARD_ONE_COPY_OFF="1", STEWARD_RUNNER_JOB="j9")
        ev = {"hook_event_name": "UserPromptSubmit", "session_id": "abc", "prompt": "hi", "transcript_path": ""}
        r = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps(ev).encode(), capture_output=True, env=env, timeout=60)
        check("hook in a runner job: the queue is left alone", "JOB H1" not in r.stdout.decode("utf-8", "replace"), r.stdout[-300:])
        env.pop("STEWARD_RUNNER_JOB")
        r = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps(ev).encode(), capture_output=True, env=env, timeout=60)
        out = r.stdout.decode("utf-8", "replace")
        check("MUST-FAIL hook, UserPromptSubmit: the open session is handed the queued calendar job",
              r.returncode == 0 and "LAPTOP JOBS FROM YOUR SEAT" in out and "JOB H1" in out and "Fernando" in out, (r.returncode, out[-600:], r.stderr[-300:]))
        r = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps(ev).encode(), capture_output=True, env=env, timeout=60)
        check("hook: the next prompt does not repeat it", "JOB H1" not in r.stdout.decode("utf-8", "replace"))
        with open(os.path.join(rd, "browser-queue.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"mid": "H2", "ts": 6.0, "job": HEAD + BJOB, "queued": 6.0, "need": "browser"}) + "\n")
        ev2 = {"hook_event_name": "SessionStart", "session_id": "def", "source": "startup", "transcript_path": ""}
        r = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps(ev2).encode(), capture_output=True,
                           env=dict(env, STEWARD_RUNNER="off"), timeout=60)
        check("hook, STEWARD_RUNNER=off: nothing is handed", "JOB H2" not in r.stdout.decode("utf-8", "replace"))
        r = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps(ev2).encode(), capture_output=True, env=env, timeout=60)
        check("hook, SessionStart: a session that opens takes what waited", "JOB H2" in r.stdout.decode("utf-8", "replace"),
              (r.stdout[-400:], r.stderr[-300:]))
    finally:
        shutil.rmtree(sh, ignore_errors=True)

    print("%d failure(s)" % len(fails) if fails else "ALL PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    rc = main()
    sys.exit(rc)
