# -*- coding: utf-8 -*-
# Steward 1.1.30 (pool-laptop-job-browser): a BROWSER JOB starts claude -p with the Chrome extension only when Chrome
# is open and the extension is connected; otherwise it answers "did NOT run: no browser" up front. Offline: a fake Popen,
# a fake process table. Run: python3 tests/test_steward_runner_browser_1211.py  (exit 0 = all pass)
# STEWARD_RUNNER_UNDER_TEST=<runner.py> runs it against a mutant or against today's runner (the must-fail control).
import importlib.util as ilu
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


PAGE = "https://employers.indeed.com/"
BJOB = "BROWSER JOB\nBROWSER PAGE: %s\nOpen the page and tell me its title." % PAGE
PLAIN = "List the files in Documents."
C = {"steward": "omar-samuel", "person": "omar"}
CHROME_UP = {1: (0, "chrome.exe", 1.0), 2: (1, "cmd.exe", 2.0), 3: (2, "claude.exe", 3.0)}     # chrome -> cmd -> claude (the native host)
CHROME_NO_EXT = {1: (0, "chrome.exe", 1.0)}
EXT_NO_CHROME = {3: (0, "claude.exe", 3.0)}                                                      # a claude with no chrome above it
CHROME_HELPERS = {1: (0, "chrome.exe", 1.0), 2: (1, "chrome.exe", 2.0), 4: (1, "crashpad_handler.exe", 2.0)}      # Chrome's own renderers and helpers are not the extension
SESSION_ONLY = {1: (0, "explorer.exe", 1.0), 3: (1, "claude.exe", 3.0)}                          # the person's own session, not a native host


class FakePopen:
    args = None

    def __init__(self, args, **kw):
        FakePopen.args, self.pid, self.returncode = args, os.getpid(), 0
        FakePopen.started = True

    def communicate(self, inp=None, timeout=None):
        FakePopen.prompt = (inp or b"").decode()
        return b"Indeed employer page", b""


def go(job, table, mid="m1"):
    RN.RD = tempfile.mkdtemp()
    RN.JOBS = os.path.join(RN.RD, "jobs")
    os.makedirs(RN.JOBS)
    RN.TC.conf = lambda: C
    RN.find_claude = lambda: "/bin/true"
    RN.procs = lambda: table
    RN.record = lambda *a, **k: None
    RN.POPEN = FakePopen
    FakePopen.args, FakePopen.started = None, False
    json.dump({"mid": mid, "ts": 1.0, "job": job}, open(os.path.join(RN.JOBS, "%s.job.json" % mid), "w"))
    RN.run(mid)
    return json.load(open(os.path.join(RN.JOBS, "%s.done.json" % mid)))


def main():
    r = go(BJOB, CHROME_UP)
    a = FakePopen.args or []
    check("01 a browser job with Chrome and the extension up starts with --chrome and the extension's tools",
          "--chrome" in a and "mcp__claude-in-chrome__*" in a[a.index("--allowedTools") + 1], a)
    check("02 it ran and its answer is kept", r.get("rc") == 0 and "Indeed" in r.get("out", ""), r)
    check("03 the preamble names the one page and forbids other addresses",
          PAGE in FakePopen.prompt and "ONLY this page" in FakePopen.prompt and "BROWSER job" in FakePopen.prompt, FakePopen.prompt[-300:])
    check("04 formation reads first: the preamble still opens with the steward's own rules",
          FakePopen.prompt.startswith("You are "), FakePopen.prompt[:60])
    for label, table in (("Chrome open, extension not connected", CHROME_NO_EXT), ("no Chrome at all", {}),
                         ("a claude with no Chrome above it", EXT_NO_CHROME), ("the person's own session only", SESSION_ONLY), ("Chrome and its own helper processes only", CHROME_HELPERS)):
        r = go(BJOB, table)
        check("05 %s: did NOT run: no browser, up front, nothing started" % label,
              r.get("error", "").startswith("did NOT run: no browser") and not FakePopen.started, (r, FakePopen.started))
    r = go("BROWSER JOB\nOpen indeed.", CHROME_UP)
    check("06 a browser job with no page is refused, nothing started", "exactly one page" in r.get("error", "") and not FakePopen.started, r)
    for label, body in (("two pages", "BROWSER JOB\nBROWSER PAGE: https://a.com/\nBROWSER PAGE: https://b.com/\nx"),
                        ("http", "BROWSER JOB\nBROWSER PAGE: http://a.com/\nx"),
                        ("a page with a space and words", "BROWSER JOB\nBROWSER PAGE: https://a.com/ and also b\nx"),
                        ("javascript", "BROWSER JOB\nBROWSER PAGE: javascript:alert(1)\nx"),
                        ("user@host", "BROWSER JOB\nBROWSER PAGE: https://a.com@evil.com/\nx")):
        r = go(body, CHROME_UP)
        check("07 near miss refused (%s)" % label, "exactly one page" in r.get("error", "") and not FakePopen.started, r)
    for label, body in (("inline", "please BROWSER JOB then " + PLAIN), ("indented", "  BROWSER JOB\n" + PLAIN),
                        ("lowercase", "browser job\n" + PLAIN)):
        r = go(body, {})
        check("08 not a browser job (%s): starts as before, no --chrome, no browser tools" % label,
              FakePopen.started and "--chrome" not in FakePopen.args and "mcp__claude-in-chrome__*" not in " ".join(FakePopen.args), FakePopen.args)
    r = go(PLAIN, {})
    check("09 an ordinary job never needs Chrome and gets the old tool list unchanged",
          FakePopen.started and FakePopen.args[FakePopen.args.index("--allowedTools") + 1] == RN.TOOLS, FakePopen.args)
    check("10 the whole job flow with a block: EXACT TEXT still parsed beside a browser job",
          RN.parse_exact(BJOB + "\n<<<EXACT TEXT\nhi\nEXACT TEXT>>>")[0] == "hi")
    print("\n%s" % ("ALL PASS" if not fails else "FAILED: %d" % len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
