# -*- coding: utf-8 -*-
# Steward 1.1.32 (pool-steward-runner-chrome-1214): a BROWSER JOB starts claude -p with the Chrome extension only when Chrome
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
    out = b"Indeed employer page"

    def __init__(self, args, **kw):
        FakePopen.args, self.pid, self.returncode = args, os.getpid(), 0
        FakePopen.started = True

    def communicate(self, inp=None, timeout=None):
        FakePopen.prompt = (inp or b"").decode()
        return FakePopen.out, b""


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
    allowed = a[a.index("--allowedTools") + 1].split(",") if "--allowedTools" in a else []
    check("11 every browser job launch carries --chrome, the extension's tools AND ToolSearch to load them",
          "--chrome" in a and "mcp__claude-in-chrome__*" in allowed and "ToolSearch" in allowed, a)
    check("12 the preamble tells the session to load the extension's tools first and to say so if they are missing",
          "STOPPED: no browser tools" in FakePopen.prompt and "select_browser" in FakePopen.prompt, FakePopen.prompt[-400:])
    check("13 the launch flags are written to the done record (the prompt never is)",
          "--chrome" in r.get("launch", "") and "mcp__claude-in-chrome__*" in r.get("launch", "") and PAGE not in r.get("launch", ""), r)
    r = go("BROWSER JOB\nBROWSER PAGE: %s" % PAGE, CHROME_UP)
    check("14 the bare two-line job (Samuel's 09:12 test) is refused with the reason, nothing started",
          "needs a task" in r.get("error", "") and not FakePopen.started, (r, FakePopen.started))
    r = go("(A job for the laptop, from omar-samuel)\n\nBROWSER JOB\nBROWSER PAGE: %s\n\n  \n" % PAGE, CHROME_UP)
    check("15 a job head and blank lines are not a task", "needs a task" in r.get("error", "") and not FakePopen.started, r)
    r = go("BROWSER JOB\nBROWSER PAGE: %s\nRead the applicant count." % PAGE, CHROME_UP)
    check("16 one real task line is enough: it starts", FakePopen.started and not r.get("error"), r)
    r = go("(A job for the laptop, from omar-samuel)\n\nBROWSER JOB\nBROWSER PAGE: %s\nRead it." % PAGE, CHROME_UP)
    check("17 a job head with a task starts", FakePopen.started and not r.get("error"), r)
    FakePopen.out = b"STOPPED: no browser tools. select_browser was not found."
    r = go(BJOB, CHROME_UP)
    FakePopen.out = b"Indeed employer page"
    check("18 a session that reports no browser tools is an error that names the launch line, not a quiet answer",
          r.get("error", "").startswith("did NOT finish") and "--chrome" in r.get("error", ""), r)
    r = go(PLAIN, {})
    check("19 an ordinary job still starts with the old tool list and no launch error",
          FakePopen.started and FakePopen.args[FakePopen.args.index("--allowedTools") + 1] == RN.TOOLS and not r.get("error"), r)
    r = go(BJOB, CHROME_UP)
    a = FakePopen.args or []
    allowed = a[a.index("--allowedTools") + 1].split(",") if "--allowedTools" in a else []
    check("20 the browser allow-list is exactly TOOLS + the extension's tools + ToolSearch: nothing else can be added (WebFetch, WebSearch, a second MCP...)",
          allowed == RN.TOOLS.split(",") + ["mcp__claude-in-chrome__*", "ToolSearch"] and "WebFetch" not in allowed,
          allowed)
    FakePopen.out = b"STOPPED: no browser tools. select_browser was not found."
    r = go(BJOB, CHROME_UP)
    FakePopen.out = b"Indeed employer page"
    err = r.get("error", "")
    check("21 the no-tools error says the job started, names no unproven cause, gives the next step and carries the flags",
          err.startswith("did NOT finish") and "nothing to fix on this laptop" in err and "builders" in err and "--chrome" in err
          and "not attached" not in err and r.get("no_tools") is True, err)
    rd = tempfile.mkdtemp()
    RN.JOBS = os.path.join(rd, "jobs")
    os.makedirs(RN.JOBS)
    json.dump(dict(r, job_ts=1.0), open(os.path.join(RN.JOBS, "m1.done.json"), "w"))
    posted = []
    RN.TC.post = lambda *a, **k: posted.append(a)
    for nm in ("say", "send", "reply", "post_text", "tell"):
        if hasattr(RN.TC, nm):
            setattr(RN.TC, nm, lambda *a, **k: posted.append(a))
    try:
        RN.report(C, {})
    except Exception as e:
        posted.append(("EXC", repr(e)))
    txt = json.dumps(posted, default=str)
    check("22 the report head for a no-tools job says started-but-did-not-finish, never could-not-start",
          "started but did NOT finish" in txt and "could not start" not in txt, txt[:400])
    for body in ("BROWSER JOB\nBROWSER PAGE: %s\n\u200b" % PAGE,
                 "BROWSER JOB\nBROWSER PAGE: %s\n<<<SENT AS READ BACK\nSENT AS READ BACK>>>" % PAGE):
        r = go(body, CHROME_UP)
        check("23 a body of only a zero-width space or only the read-back markers is no task", "needs a task" in r.get("error", "") and not FakePopen.started, r)
    print("\n%s" % ("ALL PASS" if not fails else "FAILED: %d" % len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
