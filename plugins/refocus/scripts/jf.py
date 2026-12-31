# -*- coding: utf-8 -*-
"""jf.py - the one stable door to the J Flores plugin tools on this computer.

Why it exists (Samuel, 2026-12-29, on Omar's laptop): a person's "Allow this command?" answer is saved as the literal
opening text of the command. Our skills used to open with a path that carries the plugin VERSION and often an env-var
prefix, and then a per-send title, so no saved answer could ever match twice. This file lives at ONE fixed path,
~/.claude/bin/jf.py, and every skill and scheduled task starts with exactly that, so one allow rule covers it for good:

    python3 ~/.claude/bin/jf.py <verb> <arguments...>          (Mac;  on Windows: python ~/.claude/bin/jf.py ...)

Verbs: share, hcp, refocus (refocus plugin) and steward, files, parity, candidates (steward plugin). The door finds the newest
installed plugin version itself, forces UTF-8 both ways, and hands every argument through untouched.

    jf.py --install    copy this file to ~/.claude/bin/jf.py if that copy differs (the plugin's SessionStart does it)
    jf.py --where VERB print the script a verb would run, and run nothing
"""
import os
import re
import subprocess
import sys

VERBS = {
    "share": ("refocus", ("skills", "share", "scripts", "share.py")),
    "hcp": ("refocus", ("skills", "housecall-pro", "scripts", "hcp.py")),
    "refocus": ("refocus", ("skills", "refocus-cut", "scripts", "refocus.py")),
    "steward": ("steward", ("skills", "start", "scripts", "steward.py")),
    "files": ("steward", ("skills", "files", "scripts", "workfiles.py")),
    "parity": ("steward", ("skills", "parity", "scripts", "parity.py")),
    "candidates": ("steward", ("skills", "candidate-log", "scripts", "candidate_log.py")),   # 1.1.40: the shared candidate log
}


def _config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def door_path():
    return os.path.join(_config_dir(), "bin", "jf.py")


def _vkey(name):
    return tuple(int(n) for n in re.findall(r"\d+", name)) or (0,)


def resolve(verb, cache=None):
    """The script for this verb in the newest installed plugin version that has it, or None."""
    plugin, rel = VERBS[verb]
    base = os.path.join(cache or os.path.join(_config_dir(), "plugins", "cache", "jflores"), plugin)
    try:
        names = sorted(os.listdir(base), key=_vkey, reverse=True)
    except OSError:
        return None
    for n in names:
        p = os.path.join(base, n, *rel)
        if os.path.isfile(p):
            return p
    return None


def install():
    me = os.path.abspath(__file__)
    dst = door_path()
    try:
        with open(me, "rb") as f:
            new = f.read()
        try:
            with open(dst, "rb") as f:
                if f.read() == new:
                    return "door in place"
        except OSError:
            pass
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".tmp"
        with open(tmp, "wb") as f:
            f.write(new)
        os.replace(tmp, dst)
        return "door written"
    except OSError as e:
        return "door NOT written (%s)" % type(e).__name__


def main(argv):
    if argv and argv[0] == "--install":
        print(install())
        return 0
    if len(argv) == 2 and argv[0] == "--where" and argv[1] in VERBS:
        p = resolve(argv[1])
        print(p or "")
        return 0 if p else 3
    if not argv or argv[0] not in VERBS:
        sys.stderr.write("jf.py: first word must be one of: %s\n" % ", ".join(sorted(VERBS)))
        return 2
    script = resolve(argv[0])
    if not script:
        sys.stderr.write("jf.py: no installed %s plugin has the '%s' tool. Update the plugin and restart Claude Code.\n"
                         % (VERBS[argv[0]][0], argv[0]))
        return 3
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    return subprocess.call([sys.executable, script] + argv[1:], env=env)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
