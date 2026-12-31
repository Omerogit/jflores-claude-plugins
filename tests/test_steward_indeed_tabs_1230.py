# -*- coding: utf-8 -*-
# Steward 1.1.39 (pool-steward-1138-indeed-tab-flip, Samuel's finding #help-omar 12-30 ~10:45): one connected Chrome serves BOTH
# Indeed accounts through two profile windows and the tab group moves between them by itself. Every Indeed job, wherever it is
# shown (a spawned preamble, the live session's hook block, the scheduled task's queue), carries the two-account rule: read the
# account off a screenshot, finish in that one tab, reach the other account with navigate newTab: true, and that new tab is the
# ONLY carve-out from "open ONLY this page / close any tab you opened", closed at the end. A non-Indeed job never gets it.
# Offline. Run: python3 -I tests/test_steward_indeed_tabs_1230.py  (exit 0 = all pass)
# STEWARD_RUNNER_UNDER_TEST=<runner.py> runs it against today's 1.1.38 (must-fail control).
import contextlib
import importlib.util as ilu
import io
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.environ.get("STEWARD_RUNNER_UNDER_TEST") or os.path.join(ROOT, "plugins", "steward", "scripts", "runner.py")
sys.path.insert(0, os.path.dirname(RUNNER))
spec = ilu.spec_from_file_location("runner_indeed_tabs", RUNNER)
RN = ilu.module_from_spec(spec)
spec.loader.exec_module(RN)
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:400]), flush=True)
    if not cond:
        fails.append(name)


C = {"steward": "omar-samuel", "person": "omar"}
INDEED = "BROWSER JOB\nBROWSER PAGE: https://employers.indeed.com/\nRead the new replies in both accounts and tell me who wrote."
CHECK = "Check Indeed. Who answered the AC posting?"
GV = "BROWSER JOB\nBROWSER PAGE: https://voice.google.com/\nRead the last three texts."
EXACT_ONLY = ("BROWSER JOB\nBROWSER PAGE: https://voice.google.com/\nSend this to Jose.\n\n<<<EXACT TEXT\nI saw your Indeed "
              "application, can you come Monday?\nEXACT TEXT>>>")
WORDS = getattr(RN, "INDEED_TABS", "")
HAS = hasattr(RN, "indeed_job")

check("MUST-FAIL the two-account rule exists", bool(WORDS))
for part, why in (("BOTH Indeed accounts", "one Chrome serves both accounts"),
                  ("two profile windows", "the two windows"),
                  ("moves between those windows by itself", "the tab group moves on its own"),
                  ("screenshot", "read the account off a screenshot"),
                  ("account name", "the account name"),
                  ("in that one tab", "finish in that one tab"),
                  ("newTab: true", "navigate with newTab: true"),
                  ("draft survives", "an unsent draft survives the flip"),
                  ("ONLY to switch Indeed accounts", "the carve-out is bounded to switching accounts"),
                  ("never for anything else", "no other new tab"),
                  ("close it when the job ends", "the switch tab is closed")):
    check("rule says: " + why, part in WORDS, WORDS)
check("the base rule still says open ONLY this page and close any tab", "open ONLY this page" in RN.BROWSER_RULES
      and "Close any tab you opened" in RN.BROWSER_RULES, RN.BROWSER_RULES)

pre = RN.preamble(C, INDEED) if WORDS else ""
check("MUST-FAIL a spawned Indeed preamble carries the rule after the browser rules", WORDS and WORDS in pre
      and pre.index(WORDS) > pre.index("open ONLY this page"), pre[-600:])
check("a Google Voice preamble does NOT carry it", WORDS and WORDS not in RN.preamble(C, GV))
check("a plain job's preamble does NOT carry it", WORDS and WORDS not in RN.preamble(C, "List the files in Documents."))
check("Indeed only inside the EXACT TEXT block does NOT decide", HAS and not RN.indeed_job(EXACT_ONLY))
check("a capitalised 'Check Indeed.' counts", HAS and RN.indeed_job(CHECK))
check("employers.indeed.com in a page line counts", HAS and RN.indeed_job(INDEED))
check("a longer word like an indeedjobs folder does not", HAS and not RN.indeed_job("Open the indeedjobs folder"))
check("a word ending in indeed (the myindeed folder) does not", HAS and not RN.indeed_job("Open the myindeed folder"))
check("an address like ops@indeedjobs.net does not", HAS and not RN.indeed_job("Mail ops@indeedjobs.net"))

RD = tempfile.mkdtemp(prefix="thomas-it-")
try:
    RN.RD = RD
    os.environ.pop("STEWARD_RUNNER", None)
    os.environ.pop("STEWARD_RUNNER_JOB", None)
    RN.off = lambda: False

    def fill():
        RN.bq_write([])
        for mid, job in (("I1", INDEED), ("G1", GV), ("E1", EXACT_ONLY)):
            RN.bq_add(mid, 5.0, job)

    fill()
    block = RN.live_take()
    parts = block.split("---- JOB ")
    ind = [p for p in parts if p.startswith("I1")]
    other = [p for p in parts if p.startswith("G1") or p.startswith("E1")]
    check("MUST-FAIL the live session's hook block carries the rule under the Indeed job", WORDS and ind and WORDS in ind[0],
          block[:900])
    check("hook block: the Voice and exact-only jobs do not", WORDS and other and all(WORDS not in p for p in other), block)
    check("hook block: the rule appears once, for the one Indeed job", WORDS and block.count(WORDS) == 1)

    fill()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        RN.browser_queue_cmd()
    q = out.getvalue()
    qi = [p for p in q.split("---- JOB ") if p.startswith("I1")]
    check("MUST-FAIL the scheduled task's queue carries the rule under the Indeed job", WORDS and qi and WORDS in qi[0], q[:900])
    check("queue: once only", WORDS and q.count(WORDS) == 1)
finally:
    shutil.rmtree(RD, ignore_errors=True)

print("%d failed" % len(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
