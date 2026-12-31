"""The stable door (2026-12-29): every command the plugins tell Claude to run opens with one fixed, unversioned prefix.
    python3 tests/test_stable_door_1229.py        (standard library only; scratch dirs only; nothing is sent or bought)
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGINS = os.path.join(ROOT, "plugins")
JF = os.path.join(PLUGINS, "refocus", "scripts", "jf.py")
HELLO = os.path.join(PLUGINS, "refocus", "scripts", "hello.py")
VERBS = ("share", "hcp", "refocus", "steward", "files", "parity", "candidates")
OK_PREFIX = re.compile(r"^python3? ~/\.claude/bin/jf\.py (share|hcp|refocus|steward|files|parity|candidates)\b")
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ((" - " + detail) if (detail and not cond) else ""))
    if not cond:
        fails.append(name)


def command_ok(cmd):
    """The rule: a command a person is asked to allow starts with the fixed door and nothing variable before it."""
    cmd = cmd.strip()
    return bool(OK_PREFIX.match(cmd)) and "plugins/cache" not in cmd.split("jf.py", 1)[0]


def commands_in(text):
    """Every command-looking thing a skill or hint can hand Claude: a backticked or indented/fenced line that runs
    python/py (or an env-var prefix, or cd) or names a plugin script by path."""
    found = []
    for line in text.splitlines():
        s = line.strip()
        for m in re.finditer(r"`([^`]+)`", line):
            found.append(m.group(1).strip())
        if line.startswith("    ") or line.startswith("python") or line.startswith("PYTHONIOENCODING"):
            found.append(s)
    out = []
    for c in found:
        c = c.lstrip("$ ").strip()
        if re.match(r"^(py -3|python3?|PYTHONIOENCODING=|cd )", c) or "plugins/cache" in c or re.search(r"/scripts/\w+\.py", c):
            out.append(c)
    return out


def all_texts():
    for dp, _, fs in os.walk(PLUGINS):
        if "__pycache__" in dp:
            continue
        for f in fs:
            if f.endswith((".md", ".py", ".json", ".cmd", ".ts")):
                p = os.path.join(dp, f)
                yield p, open(p, encoding="utf-8", errors="replace").read()


# 1. THE MUST-FAIL: a command whose prefix carries a version number (or an env-var prefix, or cd) is refused
check("checker refuses a versioned path",
      not command_ok('python ".../plugins/cache/jflores/refocus/1.8.0/skills/share/scripts/share.py" send --title "x"'))
check("checker refuses an env-var prefix", not command_ok("PYTHONIOENCODING=utf-8 python3 ~/.claude/bin/jf.py share send"))
check("checker refuses cd &&", not command_ok("cd /tmp && python3 ~/.claude/bin/jf.py share send"))
check("checker refuses a bare version number in the prefix", not command_ok("python3 ~/.claude/plugins/1.9.0/jf.py share"))
check("checker accepts the door (Mac and Windows)",
      command_ok('python3 ~/.claude/bin/jf.py share send --title "any title 1.2.3"') and command_ok("python ~/.claude/bin/jf.py hcp customers Garza"))

# 2. every command in every skill, hint and hook text opens with the door
bad = []
for p, t in all_texts():
    if p.endswith("jf.py") or "__pycache__" in p:
        continue
    if "/tests/" in p.replace("\\", "/"):
        continue
    if not (p.endswith("SKILL.md") or p.endswith("hello.py") or p.endswith("steward.py") or p.endswith("hook.py")
            or p.endswith("share.py") or p.endswith("parity.py") or p.endswith("refocus.py")):
        continue
    for c in commands_in(t):
        if re.search(r"jf\.py", c):
            if not command_ok(c):
                bad.append((os.path.relpath(p, ROOT), c[:90]))
        elif p.endswith("SKILL.md") and (re.match(r"^(py -3|python3?|PYTHONIOENCODING=|cd )", c) or "plugins/cache" in c):
            if not re.search(r"^python3? -c|^python3? --version|^py -3 --version|^(py -3|python3?)$", c):
                bad.append((os.path.relpath(p, ROOT), c[:90]))
check("every command in the skills opens with the door", not bad, str(bad[:5]))

# 3. the greps the ask names: zero left
leftover = []
for p, t in all_texts():
    rp = os.path.relpath(p, ROOT).replace("\\", "/")
    if rp.startswith("tests/") or rp.endswith("plugins/refocus/scripts/jf.py"):
        continue
    for i, line in enumerate(t.splitlines(), 1):
        if "plugins/cache" in line:
            leftover.append("%s:%d plugins/cache" % (rp, i))
        if re.match(r"^\s*(`)?PYTHONIOENCODING=", line):
            leftover.append("%s:%d PYTHONIOENCODING= at command start" % (rp, i))
check("no 'plugins/cache' and no PYTHONIOENCODING= command prefix left in the plugins", not leftover, str(leftover[:5]))

# 4. each verb's script exists in the tree, in the plugin the door says
sys.path.insert(0, os.path.dirname(JF))
import jf  # noqa: E402
for v in VERBS:
    plugin, rel = jf.VERBS[v]
    check("verb %s maps to a real script" % v, os.path.isfile(os.path.join(PLUGINS, plugin, *rel)))

# 5. the door itself, on a scratch config dir with fake installed versions
tmp = tempfile.mkdtemp(prefix="jfdoor-")
try:
    cfg = os.path.join(tmp, "cfg")
    for plugin, ver in (("refocus", "1.9.5"), ("refocus", "1.10.0"), ("refocus", "1.2.0"), ("steward", "1.1.33")):
        for v, (pl, rel) in jf.VERBS.items():
            if pl != plugin:
                continue
            d = os.path.join(cfg, "plugins", "cache", "jflores", plugin, ver, *rel[:-1])
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, rel[-1]), "w") as f:
                f.write("import os,sys\nprint('VER=%s ENC=%%s UTF8=%%s ARGS=%%r' %% (os.environ.get('PYTHONIOENCODING'), os.environ.get('PYTHONUTF8'), sys.argv[1:]))\nsys.exit(int(os.environ.get('JF_RC','0')))\n" % ver)
    env = dict(os.environ, CLAUDE_CONFIG_DIR=cfg)
    env.pop("PYTHONIOENCODING", None)
    r = subprocess.run([sys.executable, JF, "share", "send", "--title", "a b: é #1", "--file", "x y"], env=env,
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    check("door picks the newest version numerically (1.10.0 over 1.9.5)", "VER=1.10.0" in out, out)
    check("door forces UTF-8 for the tool", "ENC=utf-8 UTF8=1" in out, out)
    check("door hands every argument through untouched", "['send', '--title', 'a b: é #1', '--file', 'x y']" in out, out)
    env2 = dict(env, JF_RC="7")
    check("door passes the tool's exit code through", subprocess.run([sys.executable, JF, "steward", "start"], env=env2,
                                                                     capture_output=True).returncode == 7)
    r = subprocess.run([sys.executable, JF, "steward", "start"], env=env, capture_output=True)
    check("steward verbs resolve into the steward plugin", b"VER=1.1.33" in r.stdout)
    r = subprocess.run([sys.executable, JF, "nonsense"], env=env, capture_output=True)
    check("unknown verb is refused loudly (exit 2)", r.returncode == 2 and r.stderr)
    r = subprocess.run([sys.executable, JF, "hcp", "x"], env=dict(env, CLAUDE_CONFIG_DIR=os.path.join(tmp, "empty")), capture_output=True)
    check("no plugin installed: exit 3 and a plain line, not a traceback", r.returncode == 3 and b"Traceback" not in r.stderr)

    # 6. install: writes the door, is idempotent, refreshes a stale copy, and hello.py does it on SessionStart
    home = os.path.join(tmp, "home")
    os.makedirs(home)
    e = dict(os.environ, HOME=home, USERPROFILE=home, REFOCUS_IGNORE_HOUSE_WATCH="1", REFOCUS_HOME=os.path.join(tmp, "rh"))
    e.pop("CLAUDE_CONFIG_DIR", None)
    e.pop("OFFICE_SEAT", None)
    door = os.path.join(home, ".claude", "bin", "jf.py")
    subprocess.run([sys.executable, HELLO], env=e, capture_output=True, input=b"")
    check("SessionStart (hello.py) installs the door at ~/.claude/bin/jf.py", os.path.isfile(door))
    same = os.path.isfile(door) and open(door, "rb").read() == open(JF, "rb").read()
    check("the installed door is byte-identical to the plugin's", same)
    if os.path.isfile(door):
        with open(door, "w") as f:
            f.write("# stale\n")
    r = subprocess.run([sys.executable, JF, "--install"], env=e, capture_output=True)
    check("a stale door is refreshed", open(door, "rb").read() == open(JF, "rb").read() and b"door written" in r.stdout)
    r = subprocess.run([sys.executable, JF, "--install"], env=e, capture_output=True)
    check("a second install changes nothing", b"door in place" in r.stdout)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# 7. the steward setup asks for ONE rule, in USER settings, and never anything broader
start = open(os.path.join(PLUGINS, "steward", "skills", "start", "SKILL.md"), encoding="utf-8").read()
check("steward setup names the one allow rule once", start.count("Bash(python3 ~/.claude/bin/jf.py:*)") == 1)
check("the rule goes in USER settings, not a project folder", "~/.claude/settings.json" in start and "never a project" in start)
check("setup never offers bypass-permissions", re.search(r"[Nn]ever suggest bypass-permissions", start) is not None
      and "bypassPermissions" not in start)

print("\n%d failed" % len(fails) if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
