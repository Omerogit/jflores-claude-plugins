# -*- coding: utf-8 -*-
# Steward 1.1.45 (#help-omar 12-31). Samuel's read of the laptop: three browser jobs claimed by an open session at 17:16 on
# 12-30 sat claimed about 15 hours, and e7fd1564663d came back at 08:14 with an EMPTY answer and rc 0, which read as done.
#  1. browser-done with an empty answer is refused (EMPTY, exit 5) and the job stays in the queue, marked.
#  2. a claim held over 2 hours is released back to the queue, the room hears it once, and the next taker is told to check
#     first whether it already ran (never blind: a send done twice is worse than a late one).
#  3. a finished job with an empty out reports EMPTY, never "done".
#  4. Nathan's pin: a malformed installed_plugins.json never crashes newest_plugin.
#  5. Samuel's find: install() copies from the newest steward plugin on the machine, not only the one the hook loaded.
# Offline. Run: python3 tests/test_steward_claim_release_1231.py
# STEWARD_RUNNER_UNDER_TEST=<runner.py> runs it against another runner (must-fail control: the 1.1.43 runner).
import importlib.util as ilu
import io
import json
import os
import shutil
import sys
import tempfile
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.environ.get("STEWARD_RUNNER_UNDER_TEST") or os.path.join(ROOT, "plugins", "steward", "scripts", "runner.py")
TMP = tempfile.mkdtemp(prefix="steward-claim-")
os.environ["STEWARD_HOME"] = os.path.join(TMP, "home", ".claude", "steward")
for k in ("STEWARD_RUNNER", "STEWARD_RUNNER_JOB", "STEWARD_RUNNER_REFRESHED"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.dirname(RUNNER))
spec = ilu.spec_from_file_location("runner_under_test", RUNNER)
RN = ilu.module_from_spec(spec)
spec.loader.exec_module(RN)
fails = []
POSTED = []
C = {"steward": "omar-samuel", "person": "omar"}
JOB = "(A job for the laptop, from omar-samuel)\n\nBROWSER JOB\nOpen Dialpad web and read the export settings."


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:400]), flush=True)
    if not cond:
        fails.append(name)


def fresh():
    RN.RD = tempfile.mkdtemp(dir=TMP)
    RN.JOBS = os.path.join(RN.RD, "jobs")
    RN.STATE = os.path.join(RN.RD, "state.json")
    RN.LOG = os.path.join(RN.RD, "runner.log")
    os.makedirs(RN.JOBS)
    RN.TC.conf = lambda: C
    del POSTED[:]
    RN.TC.post = lambda c, lines: (200, {"posted": [{"ok": True} for _ in lines]}) if POSTED.extend(lines) is None else (200, {})


def queue(mid="e7fd1564663d", queued=1000.0, claimed=None, **extra):
    it = {"mid": mid, "ts": queued, "job": JOB, "queued": queued, "need": "browser"}
    if claimed:
        it.update(claimed=claimed, claimed_by="session")
    it.update(extra)
    RN.bq_write(RN.bq_read() + [it])


def quiet(f, *a):
    buf = io.StringIO()
    with redirect_stdout(buf):
        r = f(*a)
    return r, buf.getvalue()


# 1. empty answer
fresh(); queue(claimed=1010.0)
rc, out = quiet(RN.browser_done_cmd, "e7fd1564663d", "   \n")
check("MUST-FAIL an empty browser-done answer exits non-zero", rc not in (0, None), (rc, out))
check("MUST-FAIL it says EMPTY", out.startswith("EMPTY"), out)
items = RN.bq_read()
check("MUST-FAIL the job is still in the queue, marked empty_at", len(items) == 1 and items[0].get("empty_at"), items)
check("no done file was written (nothing reads as done)", not [n for n in os.listdir(RN.JOBS) if n.endswith(".done.json")])
rc, out = quiet(RN.browser_done_cmd, "e7fd1564663d", "", True)
check("an --error answer with no words is still taken (the job did not run, and it says so)", rc == 0, (rc, out))
fresh(); queue(claimed=1010.0)
rc, out = quiet(RN.browser_done_cmd, "e7fd1564663d", "Read the export page: text content is off.")
check("a real answer is taken as before", rc == 0 and not RN.bq_read(), (rc, out, RN.bq_read()))

# 2. claim held too long
have = hasattr(RN, "CLAIM_MAX_S")
check("MUST-FAIL the runner has a claim time limit", have)
if have:
    fresh(); queue(claimed=1010.0, empty_at=5000.0); queue(mid="young", claimed=1010.0 + 3000)
    now = 1010.0 + RN.CLAIM_MAX_S + 60
    RN.bq_expire(C, now)
    items = {i["mid"]: i for i in RN.bq_read()}
    old = items.get("e7fd1564663d", {})
    check("MUST-FAIL a claim held over 2 hours is released (unclaimed, back in the queue)",
          old and not old.get("claimed") and old.get("was_claimed") == 1010.0, old)
    check("a claim under 2 hours is left claimed", items.get("young", {}).get("claimed"), items.get("young"))
    texts = [p["text"] for p in POSTED]
    check("MUST-FAIL the room hears the release once, with the EMPTY reason", len(texts) == 1 and "not answered in 2 hours" in texts[0]
          and "EMPTY" in texts[0], texts)
    RN.bq_expire(C, now + 60)
    check("a second tick tells the room nothing more", len(POSTED) == 1, [p["text"] for p in POSTED])
    os.environ.pop("STEWARD_RUNNER_JOB", None)
    take = RN.live_take()
    check("MUST-FAIL the next session gets it back, told to CHECK FIRST whether it already ran",
          "JOB e7fd1564663d" in take and "NEVER ANSWERED" in take and "do NOT do it again" in take, take[:600])
    check("the young claim is not shown again", "JOB young" not in take, take[:600])
    check("the re-take claims it again (never shown twice)", RN.bq_read()[0].get("claimed"), RN.bq_read())
    fresh(); queue(claimed=1010.0)
    RN.bq_expire(C, 1010.0 + RN.CLAIM_MAX_S + 60)
    _, out = quiet(RN.browser_queue_cmd)
    check("the scheduled browser task sees the released job as new, with the check-first line",
          "1 new job" in out and "NEVER ANSWERED" in out, out[:600])
    fresh(); queue(queued=1000.0)
    RN.bq_expire(C, 1000.0 + RN.CLAIM_MAX_S + 60)
    check("a job never claimed is not 'released' and the room hears nothing", not POSTED and not RN.bq_read()[0].get("was_claimed"))
    fresh(); queue(queued=1000.0, claimed=1010.0)
    RN.bq_expire(C, 1000.0 + RN.QUEUE_MAX_AGE_S + 60)
    check("past the 36-hour age it is answered did-NOT-run as before, not released",
          not RN.bq_read() and [n for n in os.listdir(RN.JOBS) if n.endswith(".done.json")])

# 3. report: empty out
fresh()
json.dump({"mid": "x1", "job_ts": 1000.0, "rc": 0, "secs": 53908, "out": "", "cid": "runner-x1"},
          open(os.path.join(RN.JOBS, "x1.done.json"), "w"))
RN.report(C, {})
t = POSTED[0]["text"] if POSTED else ""
check("MUST-FAIL a finished job with an empty answer is reported EMPTY, not done", "EMPTY" in t and "done in" not in t, t)

# 4. malformed installed_plugins.json
if hasattr(RN, "newest_plugin"):
    cd = os.path.join(TMP, "bad", ".claude")
    os.makedirs(os.path.join(cd, "plugins"))
    for body in ({"plugins": {"steward@jflores": 5}}, {"plugins": ["x"]}, {"plugins": {"steward@jflores": [5, None]}}, ["x"]):
        json.dump(body, open(os.path.join(cd, "plugins", "installed_plugins.json"), "w"))
        try:
            r = RN.newest_plugin(cd)
            ok = r == ("", "")
        except Exception as e:
            ok, r = False, "%s: %s" % (type(e).__name__, e)
        check("MUST-FAIL malformed installed_plugins.json %s: skipped, no crash" % json.dumps(body), ok, r)

# 5. install() takes the newest plugin on the machine
cdir = os.path.dirname(os.environ["STEWARD_HOME"])
def plug(root, v, mark):
    os.makedirs(os.path.join(root, ".claude-plugin")); os.makedirs(os.path.join(root, "scripts"))
    json.dump({"version": v}, open(os.path.join(root, ".claude-plugin", "plugin.json"), "w"))
    open(os.path.join(root, "scripts", "runner.py"), "w").write("# %s\n" % mark)
    open(os.path.join(root, "scripts", "thread_client.py"), "w").write("# tc %s\n" % mark)
    return os.path.join(root, "scripts")
cache = plug(os.path.join(cdir, "plugins", "cache", "jflores", "steward", "1.1.42"), "1.1.42", "CACHE")
plug(os.path.join(cdir, "plugins", "marketplaces", "jflores", "plugins", "steward"), "1.1.43", "CLONE")
fresh()
RN.TC.conf = lambda: None
open(os.path.join(RN.RD, "runner.version"), "w").write("1.1.41")
r = RN.install(cache)
got = open(os.path.join(RN.RD, "runner.py")).read() if os.path.exists(os.path.join(RN.RD, "runner.py")) else ""
check("MUST-FAIL the hook loaded from the 1.1.42 cache, the clone has 1.1.43: install copies the clone's", "CLONE" in got, (r, got))
check("runner.version reads 1.1.43", RN.live_version() == "1.1.43", RN.live_version())

shutil.rmtree(TMP, ignore_errors=True)
print("%d failed" % len(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
