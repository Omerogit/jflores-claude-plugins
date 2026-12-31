# -*- coding: utf-8 -*-
# Steward 1.1.41 (pool-steward-reply-watch-triple-fire, #help-omar 12-31): the laptop's indeed-ac-reply-watch runs on cron
# "*/30 8-16 * * 1-5" and the laptop scheduler fires late, so on 12-31 three full sweeps ran inside an hour (8:00, 8:47, 9:04;
# the 9:04 one opened a minute after 8:47 closed). `runner.py slot-gate <task>` answers GO, or SKIP while a run is still open or
# closed under 20 minutes ago; `slot-close <task>` ends a run. Offline. Run: python3 tests/test_steward_slot_gate_1231.py
# STEWARD_RUNNER_UNDER_TEST=<runner.py> runs it against today's runner (the must-fail control) or a mutant.
import datetime
import importlib.util as ilu
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.environ.get("STEWARD_RUNNER_UNDER_TEST") or os.path.join(ROOT, "plugins", "steward", "scripts", "runner.py")
sys.path.insert(0, os.path.dirname(RUNNER))
spec = ilu.spec_from_file_location("runner_under_test", RUNNER)
RN = ilu.module_from_spec(spec)
spec.loader.exec_module(RN)
fails = []
TASK = "indeed-ac-reply-watch"


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:400]), flush=True)
    if not cond:
        fails.append(name)


def at(h, m):
    return datetime.datetime(2026, 12, 31, h, m).timestamp()


def fresh():
    RN.RD = tempfile.mkdtemp()
    RN.LOG = os.path.join(RN.RD, "runner.log")


def gate(t, task=TASK, **kw):
    return RN.slot_gate(task, now=t, **kw)


have = all(hasattr(RN, n) for n in ("slot_gate", "slot_close"))
check("MUST-FAIL the runner has slot_gate and slot_close", have)
if have:
    # 1. the 12-31 morning, replayed: 8:00 GO, 8:00 run closes 8:39; the 8:30 slot fires late at 8:47 -> SKIP (8 min after
    #    the close); 9:04 -> 25 min after the 8:39 close -> GO. Then the 12-31 shape that actually happened: a run open
    #    8:47-9:03 and a 9:04 slot -> SKIP.
    fresh()
    rc, line = gate(at(8, 0))
    check("MUST-FAIL the 8:00 slot runs", rc == 0 and line.startswith("GO"), line)
    rc, line = RN.slot_close(TASK, now=at(8, 39))
    check("its close is recorded", rc == 0 and line.startswith("CLOSED"), line)
    rc, line = gate(at(8, 47))
    check("MUST-FAIL the late 8:30 slot at 8:47, 8 min after the close, is SKIPPED", rc == 3 and line.startswith("SKIP") and "08:39" in line, line)
    rc, line = gate(at(9, 4))
    check("the 9:00 slot at 9:04, 25 min after the last close, runs", rc == 0 and line.startswith("GO"), line)
    fresh()
    gate(at(8, 47)); RN.slot_close(TASK, now=at(9, 3))
    rc, line = gate(at(9, 4))
    check("MUST-FAIL 12-31's 9:04 slot, one minute after the 8:47 run closed, is SKIPPED", rc == 3 and "09:03" in line, line)
    rc, line = gate(at(9, 22))
    check("19 minutes after the close is still SKIPPED", rc == 3, line)
    rc, line = gate(at(9, 23))
    check("at exactly 20 minutes after the close it runs", rc == 0, line)

    # 2. a run still open: a second slot never starts beside it
    fresh()
    gate(at(10, 0))
    rc, line = gate(at(10, 30))
    check("MUST-FAIL a slot while the last run is still open is SKIPPED", rc == 3 and "still running since 10:00" in line, line)
    # ...but a run that never closed is abandoned after 90 minutes
    rc, line = gate(at(11, 31))
    check("a run open over 90 min (never closed) no longer blocks", rc == 0, line)

    # 3. a SKIP changes nothing: the open time and close time stand
    fresh()
    gate(at(8, 0)); RN.slot_close(TASK, now=at(8, 30))
    before = json.load(open(RN.slots_path()))
    gate(at(8, 40))
    check("a SKIP does not move the recorded run", json.load(open(RN.slots_path()))[TASK]["closed"] == before[TASK]["closed"]
          and json.load(open(RN.slots_path()))[TASK]["opened"] == before[TASK]["opened"])

    # 4. tasks are separate
    fresh()
    gate(at(8, 0))
    rc, _ = gate(at(8, 5), task="ac-daily-outreach")
    check("another task's open run never blocks this one", rc == 0)

    # 5. names and closes
    fresh()
    for bad in ("", "../x", "Indeed", "a b", "x" * 81, "-x"):
        rc, line = gate(at(8, 0), task=bad)
        check("a bad task name %r is refused and nothing is recorded" % bad[:12], rc == 2 and not os.path.exists(RN.slots_path()), line)
    rc, line = RN.slot_close(TASK, now=at(8, 0))
    check("a close with nothing open changes nothing", rc == 3 and not os.path.exists(RN.slots_path()), line)
    gate(at(8, 0)); RN.slot_close(TASK, now=at(8, 30))
    rc, _ = RN.slot_close(TASK, now=at(8, 31))
    check("a second close does not move the first", rc == 3 and json.load(open(RN.slots_path()))[TASK]["closed"] == at(8, 30))

    # 6. the command line: GO exit 0, SKIP exit 3 with a count, --gap, and the prompt lines for the task
    home = tempfile.mkdtemp()
    env = dict(os.environ, HOME=home, USERPROFILE=home, STEWARD_RUNNER="")

    def cli(*a):
        p = subprocess.run([sys.executable, RUNNER] + list(a), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        return p.returncode, p.stdout.decode().strip()
    rc, out = cli("slot-gate", TASK)
    check("CLI: first gate prints GO and exits 0", rc == 0 and out.startswith("GO"), (rc, out))
    rc, out = cli("slot-gate", TASK)
    check("CLI: a second gate while open prints SKIP and exits 3", rc == 3 and out.startswith("SKIP"), (rc, out))
    rc, out = cli("slot-close", TASK)
    check("CLI: close exits 0", rc == 0 and out.startswith("CLOSED"), (rc, out))
    rc, out = cli("slot-gate", TASK)
    check("CLI: a gate right after the close is SKIPPED", rc == 3 and "under 20 minutes" in out, (rc, out))
    rc, out = cli("slot-gate", TASK, "--gap", "0")
    check("CLI: --gap 0 lets it run", rc == 0 and out.startswith("GO"), (rc, out))
    slots = [os.path.join(dp, f) for dp, _, fs in os.walk(home) for f in fs if f == "slots.json"]
    check("CLI: the SKIPs are counted", bool(slots) and json.load(open(slots[0]))[TASK].get("skipped") == 2, slots)
    rc, out = cli("slot-gate", "Bad Name")
    check("CLI: a bad name exits 2", rc == 2 and out.startswith("REFUSED"), (rc, out))
    rc, out = cli("slot-how", TASK)
    check("CLI: slot-how prints the two prompt lines for the task", rc == 0 and "slot-gate indeed-ac-reply-watch" in out
          and "does not print GO" in out and "slot-close indeed-ac-reply-watch" in out, out)

pj = json.load(open(os.path.join(ROOT, "plugins", "steward", ".claude-plugin", "plugin.json")))["version"]
tc = open(os.path.join(ROOT, "plugins", "steward", "scripts", "thread_client.py"), encoding="utf-8").read()
# 1.1.42: at least 1.1.41, not exactly (a pin on one number goes red at every later release)
check("MUST-FAIL steward is at least 1.1.41 and thread_client PLUGIN_VERSION says the same",
      tuple(int(x) for x in pj.split(".")) >= (1, 1, 41) and ('PLUGIN_VERSION = "%s"' % pj) in tc, pj)

print("\n%d failed" % len(fails) if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
