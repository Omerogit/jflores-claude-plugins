# Each mutant removes one piece of the 1.1.34 browser-queue code; the suite must FAIL on it (a test that still passes proves nothing).
# Run: python3 tests/mutants_steward_browser_queue_1229.py  (exit 0 = every mutant is caught)
import os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.path.join(ROOT, "plugins", "steward", "scripts", "runner.py")
SUITE = os.path.join(ROOT, "tests", "test_steward_browser_queue_1229.py")
src = open(RUNNER).read()
M = [
 ("expiry removed", [('if now - float(i.get("queued") or now) > QUEUE_MAX_AGE_S:', 'if False:')]),
 ("STOP no longer drops queued browser jobs", [('dropped += [q for q in bq if q["ts"] < s["ts"]]', 'pass'), ('if len(bq) != len([q for q in bq if q["ts"] >= s["ts"]]):', 'if False:')]),
 ("browser-done skips the exact-text read-back", [('if exact is not None:\n            res["exact"], res["sent"] = exact_verdict(exact, answer or "")', 'if False:\n            res["exact"], res["sent"] = exact_verdict(exact, answer or "")')]),
 ("dedupe removed", [('if any(i.get("mid") == mid for i in items):\n            return False', 'if False:\n            return False')]),
 ("old-queue move removed", [('for q in held_browser:', 'for q in []:')]),
 ("browser-done shares the queued line's client id", [('res = {"mid": mid, "cid": "runner-bqdone-%s" % mid,', 'res = {"mid": mid,')]),
 ("claim on print removed", [('i["claimed"] = time.time()', 'pass')]),
 ("lock removed", [('                os.close(os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY))\n                return self', '                return self')]),
 ("a spawned session is not stopped from running a browser job", [('if browser_tagged(j.get("job")):             #', 'if False:             #')]),
 ("the tick spawns a new browser job", [('if not is_stop(text) and browser_tagged(text):', 'if False:'), ('for q in held_browser:', 'for q in []:')]),
 ("bare hosts not caught", [('return bool(BARE_HOST.search(job or ""))', 'return False')]),
]
bad = 0
for name, subs in M:
    t = src
    for a, b in subs:
        if a not in t:
            print("MUTANT NOT APPLIED (pattern gone): " + name); bad += 1; break
        t = t.replace(a, b, 1)
    else:
        with tempfile.TemporaryDirectory() as d:
            m = os.path.join(d, "runner.py")
            open(m, "w").write(t)
            for f in os.listdir(os.path.dirname(RUNNER)):
                if f.endswith(".py") and f != "runner.py":
                    os.symlink(os.path.join(os.path.dirname(RUNNER), f), os.path.join(d, f))
            r = subprocess.run([sys.executable, SUITE], env=dict(os.environ, STEWARD_RUNNER_UNDER_TEST=m), capture_output=True, text=True, timeout=120)
        caught = r.returncode != 0
        first = next((l for l in (r.stdout + r.stderr).splitlines() if l.startswith("FAIL") or "Error" in l), "")[:90]
        print(("CAUGHT   " if caught else "SURVIVED ") + name + ("  <- " + first if caught else ""))
        bad += 0 if caught else 1
sys.exit(1 if bad else 0)
