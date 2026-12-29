#!/usr/bin/env python3
"""parity.py - the steward's laptop body tells Monday what the person uses this laptop for (steward 1.1.29).

Names only: Claude Code connector names, whether OneDrive / Granola folders exist. Never a value, a cookie, a history
or a file's contents. The server half is office/steward_parity.py: it reads the newest "PARITY uses:" line the steward
seat carries into ask-<handle>, and opens a build for every gap.

  parity.py scan              names found on this laptop, and the ids they suggest
  parity.py ids               every id the house knows, with a plain label
  parity.py report ID ...     send the list (posts it when the laptop thread is on; else prints the ASK MONDAY line)
"""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "..", "scripts")))

# The house's catalog ids (office/steward_parity.py CATALOG); the server ignores any id it does not know.
IDS = [
    ("hcp", "Housecall Pro"),
    ("work-files", "Company WORK FILES (Drive)"),
    ("own-mail", "The steward's own mailbox"),
    ("work-mail", "Their work mailbox (the company address)"),
    ("gmail", "Their personal Gmail"),
    ("calendar-read", "Their work calendar (reading it)"),
    ("calendar-personal", "Their personal Google calendar (reading it)"),
    ("calendar-write", "Putting appointments on their calendar"),
    ("onedrive", "OneDrive"),
    ("granola", "Granola meeting notes"),
    ("telegram-files", "Sending them photos and files"),
    ("indeed", "Indeed (hiring)"),
    ("browser-signins", "Other websites only their browser is signed in to"),
    ("google-voice", "Google Voice texts"),
    ("audio", "Voicemails and recordings turned into text"),
    ("banks", "Bank and lender sites (statements)"),
    ("ads", "Ads and marketplace listings"),
]
KNOWN = {i for i, _ in IDS}
MAX_NAMES = 20


def _home():
    return os.path.expanduser("~")


def scan(home=None, env=None):
    """(found names, suggested ids). Reads only names: never prints a value."""
    home = home or _home()
    env = os.environ if env is None else env
    found, ids = [], set()
    try:
        with open(os.path.join(home, ".claude.json"), encoding="utf-8") as f:
            cj = json.load(f)
    except (OSError, ValueError):
        cj = {}
    if not isinstance(cj, dict):          # a .claude.json that holds a list or a string reads as no connectors
        cj = {}
    names = set((cj.get("mcpServers") or {}).keys())
    for p in (cj.get("projects") or {}).values():
        if isinstance(p, dict):
            names |= set((p.get("mcpServers") or {}).keys())
    for n in sorted(names)[:MAX_NAMES]:
        found.append("connector %s" % n)
        low = n.lower()
        for key, i in (("gmail", "gmail"), ("calendar", "calendar-read"), ("granola", "granola"), ("indeed", "indeed"),
                       ("chrome", "browser-signins"), ("browser", "browser-signins"), ("onedrive", "onedrive")):
            if key in low:
                ids.add(i)
    od = env.get("OneDrive") or env.get("OneDriveCommercial") or env.get("OneDriveConsumer")
    if (od and os.path.isdir(od)) or os.path.isdir(os.path.join(home, "OneDrive")):
        found.append("OneDrive folder")
        ids.add("onedrive")
    for g in (os.path.join(env.get("APPDATA") or "", "Granola"),
              os.path.join(home, "Library", "Application Support", "Granola")):
        if g.strip(os.sep) and os.path.isdir(g):
            found.append("Granola app")
            ids.add("granola")
            break
    return found, sorted(ids)


def report_line(ids, found):
    return "ASK MONDAY: PARITY uses: %s | laptop has: %s" % (" ".join(ids), ", ".join(found) or "nothing by name")


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] not in ("scan", "ids", "report"):
        print(__doc__.strip())
        return 2
    if a[0] == "ids":
        for i, label in IDS:
            print("%-18s %s" % (i, label))
        return 0
    found, sugg = scan()
    if a[0] == "scan":
        print("Found on this laptop: %s" % ("; ".join(found) or "nothing by name"))
        print("Suggested ids: %s" % (" ".join(sugg) or "none"))
        return 0
    ids = sorted({x.strip().lower() for x in a[1:] if x.strip()})
    bad = [x for x in ids if x not in KNOWN]
    if not ids or bad:
        print("REFUSED: %s. Run python3 ~/.claude/bin/jf.py parity ids for the list." % ("unknown id(s) " + " ".join(bad) if bad else "no ids"))
        return 3
    line = report_line(ids, found)
    try:
        import thread_client as TC
        c = TC.conf()
    except Exception:  # noqa: BLE001 - no thread half on this laptop: the printed line carries it
        TC, c = None, None
    if c:
        sid = hashlib.sha1(("parity%f" % time.time()).encode()).hexdigest()[:8]
        code, out = TC.post(c, [{"id": "parity-" + sid, "who": "steward",
                                 "text": TC.tag(sid) + "The laptop's parity list, for Monday.\n" + line}])
        if code < 400 and any(p.get("ok") for p in (out.get("posted") or [])):
            print("SENT: %d id(s) to Monday: %s" % (len(ids), " ".join(ids)))
            return 0
        print("Could not post (HTTP %s). Put this line in your answer, exactly:" % code)
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
