# -*- coding: utf-8 -*-
"""steward 1.1.29: the parity skill (Omero 2026-12-10, laptop-to-server parity). Offline: a throwaway home and a stub
thread_client; nothing touches the real door or this machine.

    python tests/test_steward_parity_skill.py
Not covered, and said so: the live door post and the seat carrying the ASK MONDAY line (read back by the builder after the push).
"""
import io
import json
import os
import sys
import tempfile
import types
from contextlib import redirect_stdout

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ST = os.path.join(REPO, "plugins", "steward")
sys.path.insert(0, os.path.join(ST, "skills", "parity", "scripts"))
import parity as P  # noqa: E402

fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:600]), flush=True)
    if not cond:
        fails.append(name)


def run(argv, tc=None, home=None):
    sys.modules.pop("thread_client", None)
    if tc is not None:
        sys.modules["thread_client"] = tc
    old = os.path.expanduser
    if home:
        os.path.expanduser = lambda p: home if p == "~" else old(p)
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            rc = P.main(argv)
    finally:
        os.path.expanduser = old
        sys.modules.pop("thread_client", None)
    return rc, out.getvalue()


home = tempfile.mkdtemp()
with open(os.path.join(home, ".claude.json"), "w") as f:
    json.dump({"mcpServers": {"gmail-reader": {"command": "x", "env": {"TOKEN": "SECRET-VALUE-123"}}},
               "projects": {"C:/w": {"mcpServers": {"Indeed": {"url": "https://x?key=SECRET2"}}}}}, f)
os.makedirs(os.path.join(home, "OneDrive"))

found, sugg = P.scan(home=home, env={})
check("scan finds connector names", "connector gmail-reader" in found and "connector Indeed" in found, found)
check("scan suggests ids", set(sugg) >= {"gmail", "indeed", "onedrive"}, sugg)
check("scan never carries a value", "SECRET" not in json.dumps(found), found)

rc, out = run(["report", "gmail", "nope"], home=home)
check("unknown id refused", rc == 3 and "REFUSED" in out and "nope" in out, out)
rc, out = run(["report"], home=home)
check("no ids refused", rc == 3 and "REFUSED" in out, out)

off = types.SimpleNamespace(conf=lambda: None)
rc, out = run(["report", "Indeed", "gmail", "gmail"], tc=off, home=home)
check("thread off prints the ASK MONDAY line", rc == 0 and out.strip().startswith("ASK MONDAY: PARITY uses: gmail indeed |"), out)
check("printed line has no value", "SECRET" not in out, out)

posts = []
on = types.SimpleNamespace(conf=lambda: {"base": "x"}, tag=lambda sid: "(On the laptop, 10:00, session %s) " % sid,
                           post=lambda c, items: (posts.extend(items) or (200, {"posted": [{"ok": True}]})))
rc, out = run(["report", "banks"], tc=on, home=home)
check("thread on posts once as the steward", rc == 0 and out.startswith("SENT") and len(posts) == 1
      and posts[0]["who"] == "steward", (out, posts))
body = posts[0]["text"] if posts else ""
check("posted body starts with the laptop tag (seat's laptop_asks)", body.startswith("(On the laptop, "), body)
check("ASK MONDAY opens its own line (seat's ASK_RE is line-anchored)", "\nASK MONDAY: PARITY uses: banks |" in body, body)

bad = types.SimpleNamespace(conf=lambda: {"base": "x"}, tag=lambda sid: "(t) ", post=lambda c, items: (502, {}))
rc, out = run(["report", "hcp"], tc=bad, home=home)
check("a failed post falls back to the printed line", "ASK MONDAY: PARITY uses: hcp" in out, out)

server = "/home/monday/office/steward_parity.py"
if os.path.exists(server):           # the house's copy: the ids must match its CATALOG (skipped off the server)
    sys.path.insert(0, os.path.dirname(server))
    import steward_parity as SP
    check("ids match the server CATALOG", {c["id"] for c in SP.CATALOG} == P.KNOWN,
          sorted({c["id"] for c in SP.CATALOG} ^ P.KNOWN))
with open(os.path.join(ST, ".claude-plugin", "plugin.json")) as f:
    v = json.load(f)["version"]
sys.path.insert(0, os.path.join(ST, "scripts"))
import thread_client as TCreal  # noqa: E402
check("plugin.json and thread_client name the same version (1.1.29 or later)", v == TCreal.PLUGIN_VERSION and tuple(map(int, v.split("."))) >= (1, 1, 29), (v, TCreal.PLUGIN_VERSION))   # 1.1.30: no longer pinned to one number, so a version bump does not turn it red
with open(os.path.join(ST, "skills", "start", "SKILL.md")) as f:
    check("start skill runs parity once the steward lands", "/steward:parity" in f.read())

home2 = tempfile.mkdtemp()
with open(os.path.join(home2, ".claude.json"), "w") as f:
    json.dump(["not", "an", "object"], f)
try:
    f2, s2 = P.scan(home=home2, env={})
    check("a .claude.json that is a list reads as no connectors", f2 == [] and s2 == [], (f2, s2))
except Exception as e:  # noqa: BLE001
    check("a .claude.json that is a list reads as no connectors", False, repr(e))
for path, name in ((os.path.join(REPO, "README.md"), "README"),
                   (os.path.join(ST, "skills", "parity", "SKILL.md"), "parity SKILL"),
                   (os.path.join(ST, "skills", "start", "SKILL.md"), "start SKILL")):
    with open(path, encoding="utf-8") as f:
        t = f.read()
    check(name + " makes no claim of equal reach", "works the same from Telegram" not in t and "same reach" not in t
          and "the server should do too" not in t, name)
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
