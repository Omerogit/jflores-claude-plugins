# -*- coding: utf-8 -*-
# Steward 1.1.43 (pool-steward-reply-watch-triple-fire, #help-omar 12-31). Samuel found two holes on Omar's laptop:
#  1. the live runner (~/.claude/steward/runner/runner.py) sat at 1.1.38 while the plugin read 1.1.40 - only the SessionStart
#     hook ever refreshed it, and a scheduled task calls the live copy directly. Now slot-gate refreshes from the newest
#     installed plugin and re-runs on the new code, or answers STALE (exit 4) and never GO.
#  2. on the 1.1.38 runner `slot-gate` printed nothing and exited 0. Now an unknown verb or missing argument is UNKNOWN
#     (exit 2) and a crash is CRASH (exit 1), both printed.
# Offline. Run: python3 tests/test_steward_runner_fresh_1231.py
# STEWARD_RUNNER_UNDER_TEST=<runner.py> runs it against another runner (the must-fail control is the 1.1.42 runner).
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
TMP = tempfile.mkdtemp(prefix="steward-fresh-")
os.environ["STEWARD_HOME"] = os.path.join(TMP, "unit", ".claude", "steward")
os.environ.pop("STEWARD_RUNNER_REFRESHED", None)
os.environ.pop("STEWARD_RUNNER", None)
sys.path.insert(0, os.path.dirname(RUNNER))
spec = ilu.spec_from_file_location("runner_under_test", RUNNER)
RN = ilu.module_from_spec(spec)
spec.loader.exec_module(RN)
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:400]), flush=True)
    if not cond:
        fails.append(name)


def cli(runner, *args, home=None, extra=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("STEWARD_")}
    env["STEWARD_HOME"] = home or os.path.join(TMP, "cli", ".claude", "steward")
    env.update(extra or {})
    r = subprocess.run([sys.executable, "-I", runner] + list(args), capture_output=True, text=True, env=env, timeout=60)
    return r.returncode, r.stdout.strip()


def fake_plugin(root, version, runner_src=None, thread=True):
    """A steward plugin folder at root with plugin.json at version; scripts/runner.py is runner_src or a stub printing NEW."""
    os.makedirs(os.path.join(root, ".claude-plugin"), exist_ok=True)
    os.makedirs(os.path.join(root, "scripts"), exist_ok=True)
    with open(os.path.join(root, ".claude-plugin", "plugin.json"), "w") as f:
        json.dump({"name": "steward", "version": version}, f)
    if runner_src:
        shutil.copy(runner_src, os.path.join(root, "scripts", "runner.py"))
    else:
        with open(os.path.join(root, "scripts", "runner.py"), "w") as f:
            f.write("import sys\nprint('NEW ' + ' '.join(sys.argv[1:]))\nsys.exit(7)\n")
    if thread:
        shutil.copy(os.path.join(os.path.dirname(RUNNER), "thread_client.py"), os.path.join(root, "scripts", "thread_client.py"))
    return os.path.join(root, "scripts")


# 1. Never silent-green: an unknown verb, a missing argument, a crash.
rc, out = cli(RUNNER, "no-such-verb")
check("MUST-FAIL an unknown verb exits non-zero", rc != 0, (rc, out))
check("MUST-FAIL an unknown verb says UNKNOWN", out.startswith("UNKNOWN"), out)
rc, out = cli(RUNNER, "slot-gate")
check("MUST-FAIL slot-gate with no task exits 2 and says UNKNOWN", rc == 2 and out.startswith("UNKNOWN"), (rc, out))
rc, out = cli(RUNNER)
check("no verb at all exits 2", rc == 2 and out.startswith("UNKNOWN"), (rc, out))
blocker = os.path.join(TMP, "a-file")
open(blocker, "w").close()
rc, out = cli(RUNNER, "slot-gate", "indeed-ac-reply-watch", home=os.path.join(blocker, "steward"))
check("MUST-FAIL a crash (state dir under a file) exits 1 and says CRASH", rc == 1 and out.startswith("CRASH"), (rc, out))
check("a crash never says GO", "GO" not in out.split(":")[0], out)

have = all(hasattr(RN, n) for n in ("newest_plugin", "ensure_fresh"))
check("MUST-FAIL the runner has newest_plugin and ensure_fresh", have)
if have:
    # 2. newest_plugin reads installed_plugins.json, the cache and the marketplace, and takes the highest version.
    cd = os.path.join(TMP, "np", ".claude")
    fake_plugin(os.path.join(cd, "plugins", "cache", "jflores", "steward", "1.1.40"), "1.1.40")
    fake_plugin(os.path.join(cd, "plugins", "marketplaces", "jflores", "plugins", "steward"), "1.1.41")
    elsewhere = fake_plugin(os.path.join(TMP, "np", "elsewhere"), "1.1.9")
    os.makedirs(os.path.join(cd, "plugins", "cache", "jflores", "steward", "1.1.99"))  # no scripts: never chosen
    with open(os.path.join(cd, "plugins", "installed_plugins.json"), "w") as f:
        json.dump({"version": 2, "plugins": {"steward@jflores": [{"installPath": os.path.dirname(elsewhere)}],
                                             "other@x": [{"installPath": "/nope"}]}}, f)
    v, sd = RN.newest_plugin(cd)
    check("newest_plugin takes 1.1.41 (marketplace) over 1.1.40 (cache) and 1.1.9 (installed), skips a folder with no runner",
          v == "1.1.41" and sd.endswith(os.path.join("marketplaces", "jflores", "plugins", "steward", "scripts")), (v, sd))
    check("1.1.10 sorts above 1.1.9 (numbers, not text)", RN.vtuple("1.1.10") > RN.vtuple("1.1.9"))
    v, sd = RN.newest_plugin(os.path.join(TMP, "nothing-here"))
    check("no plugins at all: ('', '')", (v, sd) == ("", ""), (v, sd))

    # 3. ensure_fresh on the live copy.
    def live(lv):
        RN.RD = tempfile.mkdtemp(dir=TMP)
        RN.STATE = os.path.join(RN.RD, "state.json")
        RN.LOG = os.path.join(RN.RD, "runner.log")
        if lv:
            with open(os.path.join(RN.RD, "runner.version"), "w") as f:
                f.write(lv)
        return RN.RD

    cd = os.path.join(TMP, "ef", ".claude")
    src = fake_plugin(os.path.join(cd, "plugins", "cache", "jflores", "steward", "1.1.50"), "1.1.50")
    rd = live("1.1.38")
    check("not the live copy (running from the plugin folder): no check", RN.ensure_fresh(["r", "slot-gate", "t"], cd, here=SCRIPTS) is None)
    r = RN.ensure_fresh(["r", "slot-how", "t"], cd, here=rd)
    check("MUST-FAIL stale live 1.1.38 under plugin 1.1.50: refreshed and the SAME command re-run on the new code",
          r == (7, None), r)
    check("the live runner.py is now the plugin's bytes", open(os.path.join(rd, "runner.py"), "rb").read() ==
          open(os.path.join(src, "runner.py"), "rb").read())
    check("runner.version now reads 1.1.50", RN.live_version() == "1.1.50", RN.live_version())
    os.environ.pop("STEWARD_RUNNER_REFRESHED", None)
    check("now up to date: no check", RN.ensure_fresh(["r", "slot-gate", "t"], cd, here=rd) is None)
    rd = live("")
    r = RN.ensure_fresh(["r", "slot-how", "t"], cd, here=rd)
    os.environ.pop("STEWARD_RUNNER_REFRESHED", None)
    check("a live runner with no version record (1.1.34 and older) is refreshed too", r == (7, None), r)
    rd = live("1.1.60")
    check("a live runner NEWER than every plugin is kept and answers", RN.ensure_fresh(["r", "slot-gate", "t"], cd, here=rd) is None)

    cd2 = os.path.join(TMP, "ef2", ".claude")
    fake_plugin(os.path.join(cd2, "plugins", "cache", "jflores", "steward", "1.1.50"), "1.1.50", thread=False)
    rd = live("1.1.38")
    r = RN.ensure_fresh(["r", "slot-gate", "t"], cd2, here=rd)
    check("MUST-FAIL the copy fails (plugin lacks thread_client.py): STALE, exit 4, never GO",
          r and r[0] == 4 and r[1].startswith("STALE") and "1.1.38" in r[1], r)
    rd = live("1.1.38")
    os.environ["STEWARD_RUNNER_REFRESHED"] = "1"
    r = RN.ensure_fresh(["r", "slot-gate", "t"], cd, here=rd)
    os.environ.pop("STEWARD_RUNNER_REFRESHED", None)
    check("already refreshed once and still stale: STALE exit 4, no second copy, no loop",
          r and r[0] == 4 and r[1].startswith("STALE") and not os.path.exists(os.path.join(rd, "runner.py")), r)

    # 4. The laptop's 12-31 shape, end to end: the live copy one version behind, the plugin installed in the app's cache.
    #    slot-gate refreshes and says GO on the new code; the gate's own state is the live one.
    home = os.path.join(TMP, "e2e", ".claude")
    sd = os.path.join(home, "steward")
    pl = fake_plugin(os.path.join(home, "plugins", "cache", "jflores", "steward", "9.9.9"), "9.9.9", runner_src=RUNNER)
    os.makedirs(os.path.join(sd, "runner"))
    old = os.path.join(sd, "runner", "runner.py")
    with open(old, "w") as f:
        f.write(open(RUNNER, encoding="utf-8").read().replace("def ensure_fresh(", "OLD_MARK = 1\n\n\ndef ensure_fresh(", 1))
    shutil.copy(os.path.join(SCRIPTS, "thread_client.py"), os.path.join(sd, "runner", "thread_client.py"))
    with open(os.path.join(sd, "runner", "runner.version"), "w") as f:
        f.write("1.1.38")
    rc, out = cli(old, "slot-gate", "indeed-ac-reply-watch", home=sd)
    check("MUST-FAIL end to end: the stale live runner refreshes and says GO", rc == 0 and out.startswith("GO"), (rc, out))
    check("the live runner.py is the plugin's now", "OLD_MARK" not in open(old, encoding="utf-8").read())
    check("the live runner.version reads 9.9.9", open(os.path.join(sd, "runner", "runner.version")).read().strip() == "9.9.9")
    rc, out = cli(old, "slot-gate", "indeed-ac-reply-watch", home=sd)
    check("the next slot on the refreshed runner is the ordinary SKIP (still open), exit 3", rc == 3 and out.startswith("SKIP"), (rc, out))
    rc, out = cli(old, "slot-close", "indeed-ac-reply-watch", home=sd)
    check("and slot-close closes it", rc == 0 and out.startswith("CLOSED"), (rc, out))

shutil.rmtree(TMP, ignore_errors=True)
print("%d failed" % len(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
