# -*- coding: utf-8 -*-
"""candidate_log.py - the shared candidate log, from the laptop, through the Brain door (steward 1.1.40).

Samuel sends most first messages and offers from Omar's laptop; the server seat (Samuel) and Harper offer from the
server. They cannot see each other's sends or calendar moves, so a slot offered here could be offered again there. This
tool reads the ONE shared log before an offer and writes to it after every send, offer and reply seen. The door writes
every line with actor "laptop", whatever this tool sends, and only Omar's key reaches it.

  candidate_log.py slots --day 2026-12-31                     the day's booked and offered slots (read this before you offer a time)
  candidate_log.py read [--candidate "Name"] [--since 24h]    the log (since: 30m, 2h, 1d; default 24h)
  candidate_log.py log --candidate "Name" --kind K [--slot "YYYY-MM-DD HH:MM" ...] [--minutes N] [--channel C]
                       [--summary "one line"] [--take-offered] [--again]
      K is one of: sent offered booked moved reply_seen declined cancelled
      Slots are Central wall time. The summary holds no phone number, no email and no message body.

Exit 0 written or read. 3 a clash or a resend (nothing written; the line says whose slot). 2 a refusal of the input or of the
door. This tool calls exactly three door paths (GET /v1/candidates, GET /v1/candidates/slots, POST /v1/candidates) and
refuses any other; it edits and deletes nothing. Standard library only; uses the key in ~/.claude/refocus/door.json."""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

HOME = os.path.expanduser("~")
CONF = os.path.join(os.environ.get("REFOCUS_HOME") or os.path.join(HOME, ".claude", "refocus"), "door.json")
KINDS = ("sent", "offered", "booked", "moved", "reply_seen", "declined", "cancelled")
ALLOWED = (("GET", "/v1/candidates"), ("GET", "/v1/candidates/slots"), ("POST", "/v1/candidates"))
SLOT = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SINCE = re.compile(r"^(\d+[mhd]|\d{1,2}:\d{2})$")
PHONE = re.compile(r"(?<!\d)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")


class Refused(Exception):
    pass


def conf():
    try:
        with open(CONF, encoding="utf-8-sig") as f:
            c = json.load(f)
        return c["door"].rstrip("/"), c["key"]
    except (OSError, ValueError, KeyError):
        raise Refused("NOT CONNECTED: this computer has no Brain key (%s). Ask Monday for a link." % CONF)


def call(method, path, query=None, body=None):
    """One door call. Only the three candidate paths exist; anything else is refused before the key is read."""
    if (method, path) not in ALLOWED:
        raise Refused("REFUSED: %s %s is not a candidate-log path" % (method, path))
    door, key = conf()
    url = door + path + ("?" + urllib.parse.urlencode(query) if query else "")
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                                          "User-Agent": "candidate-log/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except ValueError:
            return e.code, {"ok": False, "error": str(e.reason)}
    except (urllib.error.URLError, OSError) as e:
        raise Refused("NOT SENT: the door could not be reached (%s). Nothing was logged." % type(e).__name__)


def build_row(candidate, kind, slots, minutes, channel, summary, take_offered, again):
    """The one body this tool may send, or Refused. The door checks it again; this stops a malformed row before the key leaves."""
    if not candidate or not candidate.strip():
        raise Refused("REFUSED: --candidate is needed")
    if kind not in KINDS:
        raise Refused("REFUSED: --kind must be one of %s" % " ".join(KINDS))
    for s in slots:
        if not SLOT.match(s):
            raise Refused("REFUSED: slot %r is not 'YYYY-MM-DD HH:MM' (Central)" % s)
    if kind in ("offered", "booked", "moved") and not slots:
        raise Refused("REFUSED: %s needs at least one --slot" % kind)
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 5 <= minutes <= 480:
        raise Refused("REFUSED: --minutes is a whole number from 5 to 480")
    if summary and (PHONE.search(summary) or EMAIL.search(summary)):
        raise Refused("REFUSED: the summary holds a phone number or an email; the log never does")
    if len(summary or "") > 240:
        raise Refused("REFUSED: the summary is one line, up to 240 characters")
    row = {"candidate": candidate.strip(), "kind": kind, "slots": list(slots), "minutes": minutes,
           "channel": channel or "", "summary": summary or ""}
    if take_offered:
        row["take_offered"] = True
    if again:
        row["again"] = True
    return row


def show_rows(rows):
    for r in rows:
        print("%s  %-8s %-18s %-10s %s  %s" % (r.get("at") or r.get("ts") or "", r.get("actor", ""), r.get("candidate", ""),
                                               r.get("kind", ""), ", ".join(r.get("slots") or ([r["slot"]] if r.get("slot") else [])),
                                               r.get("summary", "")))
    print("%d row(s)" % len(rows))


def parse(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        return "help", {}
    cmd, o, i = argv[0], {"slot": []}, 1
    flags = {"--candidate": "candidate", "--kind": "kind", "--slot": "slot", "--minutes": "minutes", "--channel": "channel",
             "--summary": "summary", "--day": "day", "--since": "since"}
    while i < len(argv):
        a = argv[i]
        if a in ("--take-offered", "--again"):
            o[a[2:].replace("-", "_")] = True
            i += 1
        elif a in flags and i + 1 < len(argv):
            if a == "--slot":
                o["slot"].append(argv[i + 1])
            else:
                o[flags[a]] = argv[i + 1]
            i += 2
        else:
            raise Refused("REFUSED: unknown or unfinished option %s" % a[:30])
    return cmd, o


def main(argv):
    try:
        cmd, o = parse(argv)
        if cmd == "help":
            print(__doc__)
            return 0
        if cmd == "slots":
            if not DAY.match(o.get("day", "")):
                raise Refused("REFUSED: slots needs --day YYYY-MM-DD")
            code, r = call("GET", "/v1/candidates/slots", {"day": o["day"]})
            if code != 200:
                raise Refused("REFUSED (%s): %s" % (code, r.get("error")))
            print(json.dumps(r.get("slots"), indent=1))
            return 0
        if cmd == "read":
            since = o.get("since", "24h")
            if not SINCE.match(since):
                raise Refused("REFUSED: --since is like 30m, 2h, 1d or 14:30")
            q = {"since": since}
            if o.get("candidate"):
                q["candidate"] = o["candidate"]
            code, r = call("GET", "/v1/candidates", q)
            if code != 200:
                raise Refused("REFUSED (%s): %s" % (code, r.get("error")))
            show_rows(r.get("rows") or [])
            return 0
        if cmd == "log":
            try:
                minutes = int(o.get("minutes", 30))
            except ValueError:
                raise Refused("REFUSED: --minutes is a whole number from 5 to 480")
            row = build_row(o.get("candidate"), o.get("kind"), o["slot"], minutes, o.get("channel"), o.get("summary"),
                            o.get("take_offered"), o.get("again"))
            code, r = call("POST", "/v1/candidates", body=row)
            if code == 200 and r.get("ok"):
                print("LOGGED %d line(s)%s" % (len(r.get("logged") or []), ("; " + " | ".join(r.get("notes") or [])) if r.get("notes") else ""))
                return 0
            if code == 409:
                print("NOT LOGGED, CLASH OR RESEND: %s" % (r.get("clash") or r.get("error")))
                return 3
            raise Refused("REFUSED (%s): %s" % (code, r.get("error")))
        raise Refused("REFUSED: first word must be slots, read or log")
    except Refused as e:
        print(str(e))
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
