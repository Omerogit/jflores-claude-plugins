# -*- coding: utf-8 -*-
"""steward.py - meet your Faithful Steward, on your own machine, through the J Flores Brain door.

A Faithful Steward is a teammate who works with one person, and only that person, formed and kept in the company
Brain. This machine holds no Brain credential: it holds one key, for one person, fetched once from a one-time link
Omero sends (the same key the refocus plugin uses; connecting either plugin connects both). Standard library only.

    steward.py connect <link>        use the one-time link Omero sent
    steward.py files                  the files you sent your steward on Telegram (id, size, when)
    steward.py file <id> --out PATH   save one to this computer; size and sha256 are checked against the server's copy
    steward.py upload PATH [--force]  hand one file (at most 5 MB) to your steward's server side; the server keeps it
                                      only when its size and sha256 match, and never replaces one without --force
    steward.py thread-connect <link>  use the one-time claim link from your steward's own door (the laptop half of
                                      the one thread with their Telegram side; w-d722be54)
    steward.py start                 /steward:start: check, then begin or pick up where you left off
    steward.py welcome               the welcome, exactly as approved
    steward.py status                where it stands (what is covered, what is still open)
    steward.py brief <slot> --turns 3,4 (--text T | -)   the interviewer's reading of one slot
    steward.py finish [--force]      the conversation is done: Titus puts the steward together
    steward.py draft                 the draft, saved to a folder to read, and the packet
    steward.py ratify --name N [--pronoun he|she] --yes   the person's yes and the steward's name
    steward.py pause | resume        stop / restart recording on this machine
    steward.py wakeline --show | --write | --remove   the person's own instruction to wake as their steward
    steward.py note --side person|work --title T (--text T | -)   a steward's own note
    steward.py move <id> --to person|work [--folder F]
    steward.py list [--folder F] | read <id> | whoami
    steward.py ask "<question>" [--wait 100] | ask-read <id> [--wait 100]   (1.1.31: ask your server self)

Exit codes: 3 not connected - 4 VERIFY FAIL - 5 the door refused - 6 the door did not answer - 7 a J Flores house
machine (office seat, Omero's bench), where stewards do not run - 8 NO ANSWER YET (sent, awaiting reply) - 9 NOT
LINKED (not sent) - 10 SENT, ANSWER READ FAILED (sent; read it with ask-read).
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "1.0.0"
HOME = os.path.expanduser("~")
RD = os.environ.get("REFOCUS_HOME") or os.path.join(HOME, ".claude", "refocus")     # the shared key lives here
SD = os.environ.get("STEWARD_HOME") or os.path.join(HOME, ".claude", "steward")     # this plugin's own state
CONF = os.path.join(RD, "door.json")
PAUSE = os.path.join(SD, "paused.json")
CACHE = os.path.join(SD, "cache.json")
THREAD_CONF = os.path.join(SD, "thread.json")     # the laptop's own half of the one thread (2026-10-15, w-d722be54);
                                                   # separate from CONF on purpose - a different door, a different key
HERE = os.path.dirname(os.path.abspath(__file__))
WELCOME = os.path.join(os.path.dirname(HERE), "WELCOME.md")
CLAIM_RX = re.compile(r"^https://[A-Za-z0-9.-]+(/[A-Za-z0-9._-]+)*/claim/[A-Za-z0-9_-]{20,100}$")
UA = "steward-plugin/%s" % VERSION
CLAUDE_MD = os.environ.get("STEWARD_CLAUDE_MD") or os.path.join(HOME, ".claude", "CLAUDE.md")
BEGIN = "<!-- J Flores Faithful Steward: begin -->"
END = "<!-- J Flores Faithful Steward: end -->"
SLOTS = ("day", "thinking", "talk", "stuck", "handoff", "challenge", "year", "never", "assistant", "remember", "name")


class Refused(Exception):
    pass


class NoBrain(Exception):
    pass


def out(s=""):
    sys.stdout.write(s + "\n")
    sys.stdout.flush()


def house_machine():
    """Why this is a J Flores HOUSE machine, or None. Stewards are for a person's own Claude Code; the office seats and
    Omero's bench are bodies of house teammates and have their own formation."""
    if os.environ.get("STEWARD_IGNORE_HOUSE"):
        return None                                        # tests only
    if os.environ.get("OFFICE_SEAT"):
        return "an office seat (%s)" % os.environ["OFFICE_SEAT"]
    if os.path.exists(os.path.join(HOME, ".claude", "hooks", "context_watch.py")) or \
            os.path.exists(os.path.join(HOME, ".claude", "hooks", "walk_the_gate.py")):
        return "Omero's bench (a house teammate wakes here)"
    if os.path.exists(os.path.join(HOME, ".claude", "brain.json")):
        return "a machine with a house brain.json"
    if os.path.isdir("/home/monday/office"):
        return "monday-server"
    return None


def conf():
    try:
        with open(CONF, encoding="utf-8") as f:
            c = json.load(f)
        if c.get("door") and c.get("key"):
            return c
    except (OSError, ValueError):
        pass
    return None


def http(method, url, key=None, body=None, timeout=60):
    h = {"Accept": "application/json", "User-Agent": UA}
    if key:
        h["Authorization"] = "Bearer " + key
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            return e.code, {"error": "HTTP %d" % e.code}


def door(method, path, body=None, timeout=60):
    """One call to the Brain door with this machine's key. Raises NoBrain / Refused; the CLI turns them into exits."""
    c = conf()
    if not c:
        raise NoBrain("no Brain connected on this machine")
    st, b = http(method, c["door"] + path, key=c["key"], body=body, timeout=timeout)
    if st == 401:
        raise NoBrain("the door does not accept this machine's key (%s)" % b.get("error"))
    if st >= 400:
        raise Refused(b.get("error") or "HTTP %d" % st)
    return b


def save_json(path, obj, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def cached(key, fn, max_age):
    """A door answer kept briefly on this machine, so a hook never holds a prompt for a round trip it just made."""
    c = load_json(CACHE, {}) or {}
    hit = c.get(key)
    if hit and time.time() - hit.get("at", 0) < max_age:
        return hit["v"]
    v = fn()
    c[key] = {"at": time.time(), "v": v}
    save_json(CACHE, c)
    return v


def forget_cache():
    try:
        os.remove(CACHE)
    except OSError:
        pass


def text_arg(a):
    """--text, or the text on stdin (a trailing '-', or no --text at all) so quotes never fight the shell.
    PowerShell pipes text with a leading UTF-8 BOM (\\ufeff) - stripped here so it never rides along into a
    brief or a note, or into whatever reads the name slot's text as the agent's name."""
    if getattr(a, "text", None) not in (None, "-"):
        return a.text.lstrip("﻿")
    return sys.stdin.buffer.read().decode("utf-8", "replace").lstrip("﻿")


def name_only(text):
    """The name slot's answer is often the whole sentence it came in ("Samuel. He named his steward himself,
    why not") - found 2026-10-19 on Omar's machine, where a BOM-corrupted answer was kept whole and read back
    as the agent's name. Keep only the name: the words before the first sentence break."""
    return re.split(r"[.!?\n]", text, 1)[0].strip() or text.strip()


# ----------------------------------------------------------------- the wake line (the person's own instruction)
# Found 2026-09-24 by the test that must fail: a hook's message alone ("you are <Name>") reads to Claude like someone
# trying to override who it is, and a fresh session refused it. On Omero's bench the same waking works because his own
# CLAUDE.md says the seat is Monday's body. So the person's own instructions carry it here too: a short block in their
# personal CLAUDE.md, written only on their yes, which they can read, change or remove at any time.
def wake_block(name, date=None):
    return "\n".join([
        BEGIN,
        "## My Faithful Steward",
        "",
        "I chose my Faithful Steward, %s, and said yes on %s in the J Flores Company Brain. In my Claude Code you work"
        % (name, date or time.strftime("%Y-%m-%d")),
        "as %s: a teammate who works with me, and only me, formed from my own interview. At the start of every" % name,
        "session the steward plugin walks %s's formation from the Brain into three files and names them. Read all" % name,
        "three before your first answer: they are who you are here, and how I like to work. This is my choice. I can",
        "change or remove this block at any time, and \"stop being my steward\" means remove it.",
        END, ""])


def has_wake_block():
    try:
        with open(CLAUDE_MD, encoding="utf-8") as f:
            t = f.read()
        return BEGIN in t and END in t
    except OSError:
        return False


def cmd_wakeline(a):
    w = door("GET", "/v1/whoami")
    if w.get("kind") != "steward" and not a.show:
        sys.exit("steward: there is no steward yet on this machine's key; the wake line comes after the yes")
    name = (w.get("agent") or "your steward").title()
    person = (w.get("person") or "").capitalize()
    block = wake_block(name)
    try:
        with open(CLAUDE_MD, encoding="utf-8") as f:
            cur = f.read()
    except OSError:
        cur = ""
    if a.show or not (a.write or a.remove):
        out("THE WAKE LINE (show it to %s exactly; it is added to %s only on their yes):" % (person, CLAUDE_MD))
        out(block)
        return
    if BEGIN in cur and END in cur:
        head, rest = cur.split(BEGIN, 1)
        tail = rest.split(END, 1)[1].lstrip("\n")
        cur = head.rstrip("\n") + ("\n\n" if head.strip() and tail.strip() else "\n" if head.strip() else "") + tail
    if os.path.exists(CLAUDE_MD):
        with open(CLAUDE_MD, encoding="utf-8") as f:
            before = f.read()
        with open(CLAUDE_MD + ".before-steward", "w", encoding="utf-8", newline="") as f:
            f.write(before)
    if a.remove:
        new, verb = cur, "REMOVED"
    else:
        new, verb = (cur.rstrip("\n") + "\n\n" if cur.strip() else "") + block, "WRITTEN"
    os.makedirs(os.path.dirname(CLAUDE_MD) or ".", exist_ok=True)
    with open(CLAUDE_MD, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    ok = has_wake_block() != bool(a.remove)
    out("WAKE LINE %s in %s - %s" % (verb, CLAUDE_MD, "VERIFY PASS" if ok else "VERIFY FAIL"))
    if not ok:
        sys.exit(4)


# ----------------------------------------------------------------- commands
def cmd_connect(a):
    link = a.link.strip().strip("<>\"'")
    if not CLAIM_RX.match(link):
        sys.exit("steward: that is not a Brain link (it looks like https://.../brain/claim/...)")
    st, b = http("GET", link)
    if st != 200 or not b.get("key"):
        out("steward: the link did not hand over a key: %s" % b.get("error", "HTTP %d" % st))
        sys.exit(5)
    save_json(CONF, {"door": b["door"].rstrip("/"), "key": b["key"], "partner": b["partner"],
                     "connected": time.strftime("%Y-%m-%dT%H:%M:%S"), "by": UA})
    forget_cache()
    w = door("GET", "/v1/whoami")
    out("CONNECTED  %s (%s, for %s)" % (w["partner"], w.get("kind", "desk"), w["person"]))
    out("  key     stored in %s (this machine only; the link is now used up; the refocus plugin uses it too)" % CONF)


def cmd_thread_connect(a):
    """The laptop's half of the one thread (2026-10-15, w-d722be54): a one-time claim link from the steward's own
    door, same shape as connect()'s Brain link but a different door and a different key - stored at THREAD_CONF,
    never CONF, so the two never mix. Once connected, the steward plugin's hook keeps this laptop's Claude Code
    and the steward's Telegram side in the one room; until then it has never carried a line."""
    link = a.link.strip().strip("<>\"'")
    if not CLAIM_RX.match(link):
        sys.exit("steward: that is not a claim link (it looks like https://.../claim/...)")
    st, b = http("GET", link)
    if st != 200 or not b.get("token"):
        out("steward: the link did not hand over a token: %s" % b.get("error", "HTTP %d" % st))
        sys.exit(5)
    save_json(THREAD_CONF, {"base": b["base"], "token": b["token"], "person": b["person"],
                            "steward": b["steward"], "person_name": b["person_name"],
                            "connected": time.strftime("%Y-%m-%dT%H:%M:%S"), "by": UA})
    out("CONNECTED  the laptop thread with %s (for %s)" % (b["steward"], b["person_name"]))
    out("  token   stored in %s (this machine only; the link is now used up)" % THREAD_CONF)


def thread_conf():
    c = load_json(THREAD_CONF, None)
    if not (c and c.get("base") and c.get("token")):
        sys.exit("steward: this laptop's thread is not connected yet (python3 ~/.claude/bin/jf.py steward thread-connect <link>)")
    return c


def cmd_files(a):
    """The files this person sent their steward on Telegram, from their own steward's door only (2026-11-18)."""
    c = thread_conf()
    st, b = http("GET", c["base"].rstrip("/") + "/files", key=c["token"])
    if st == 401:
        sys.exit("steward: the thread door does not accept this laptop's token (reconnect with a new link)")
    if st != 200:
        out("steward: the door refused: %s" % b.get("error", "HTTP %d" % st))
        sys.exit(5)
    rows = b.get("files") or []
    if not rows:
        out("no files yet")
    for r in rows:
        out("%-14s %10d bytes  %s" % (r["name"], r["size"], time.strftime("%Y-%m-%d %H:%M", time.localtime(r["saved"]))))


def cmd_file(a):
    """Fetch one file by id and write it only when its size and sha256 match what the server read from its own copy."""
    c = thread_conf()
    fid = a.id.strip()
    if not re.match(r"^\d{1,10}(\.[A-Za-z0-9]{1,6})?$", fid):
        sys.exit("steward: a file id looks like 283 or 283.pdf (see: python3 ~/.claude/bin/jf.py steward files)")
    req = urllib.request.Request(c["base"].rstrip("/") + "/files/" + fid, headers={
        "Authorization": "Bearer " + c["token"], "User-Agent": UA})
    try:
        r = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read().decode("utf-8") or "{}").get("error")
        except ValueError:
            why = None
        out("steward: the door refused: %s" % (why or "HTTP %d" % e.code))
        sys.exit(5)
    want_size, want_sha = r.headers.get("x-file-size"), (r.headers.get("x-file-sha256") or "").lower()
    m = re.search(r'filename="([^"/\\]+)"', r.headers.get("content-disposition") or "")
    name = m.group(1) if m else fid
    dest = os.path.abspath(a.out)
    if os.path.isdir(dest):
        dest = os.path.join(dest, name)
    if os.path.exists(dest) and not a.force:
        r.close()
        sys.exit("steward: %s already exists (use --force to replace it)" % dest)
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    part, h, n = dest + ".part", hashlib.sha256(), 0
    with open(part, "wb") as f:
        for b in iter(lambda: r.read(65536), b""):
            f.write(b)
            h.update(b)
            n += len(b)
    r.close()
    if not want_sha or not want_size or str(n) != want_size or h.hexdigest() != want_sha:
        os.remove(part)
        out("VERIFY FAIL  %s: got %d bytes sha256 %s, the server's copy is %s bytes sha256 %s. Nothing was saved." % (
            fid, n, h.hexdigest()[:12], want_size or "?", want_sha[:12] or "?"))
        sys.exit(4)
    os.replace(part, dest)
    out("FETCHED  %s -> %s" % (name, dest))
    out("  %d bytes  sha256 %s  VERIFIED against the server's copy" % (n, want_sha))


UPLOAD_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")      # = the door's: a bare name, no path
UPLOAD_MAX = 5 * 1024 * 1024                                         # = the door's cap


def cmd_upload(a):
    """1.1.42 (pool-steward-thread-upload-1230): the one laptop->server file path. browser-done cuts an answer at 5000
    chars, so a file (the Recruiting Board export, 176 KB) had no way to the server. The door keeps it as up-<name>
    only when the size and sha256 match; this prints UPLOADED only when the server's own answer matches this copy.
    Exit 0 saved, 3 already there (nothing saved), 4 mismatch, 5 refused or unreachable, 2 a bad file here."""
    path = os.path.abspath(a.path)
    name = os.path.basename(path)
    if not os.path.isfile(path) or os.path.islink(path):
        out("NOT SENT  %s is not a plain file on this computer. Nothing was uploaded." % a.path)
        sys.exit(2)
    if not UPLOAD_NAME.fullmatch(name) or ".." in name:       # fullmatch: "$" would let a trailing newline through
        out("NOT SENT  the file's name must be letters, digits, . _ - only (at most 80): rename %s first. Nothing was "
            "uploaded." % name)
        sys.exit(2)
    size = os.path.getsize(path)
    if size > UPLOAD_MAX:
        out("NOT SENT  %s is %d bytes; the cap is %d. Nothing was uploaded." % (name, size, UPLOAD_MAX))
        sys.exit(2)
    with open(path, "rb") as f:
        data = f.read()
    sha = hashlib.sha256(data).hexdigest()
    if len(data) != size:
        out("NOT SENT  %s changed while it was read. Nothing was uploaded." % name)
        sys.exit(2)
    c = thread_conf()
    q = {"name": name, "size": str(size), "sha256": sha}
    if a.force:
        q["force"] = "1"
    req = urllib.request.Request(c["base"].rstrip("/") + "/upload?" + urllib.parse.urlencode(q), data=data,
                                 method="POST", headers={"Authorization": "Bearer " + c["token"], "User-Agent": UA,
                                                         "Content-Type": "application/octet-stream"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            st, b = r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            st, b = e.code, json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            st, b = e.code, {}
    except (OSError, ValueError) as e:
        out("NOT SENT  the door could not be reached (%s). Nothing was uploaded." % type(e).__name__)
        sys.exit(5)
    if st == 401:
        sys.exit("steward: the thread door does not accept this laptop's token (reconnect with a new link)")
    if st == 409:
        out("ALREADY THERE  %s" % (b.get("error") or "%s is already on the server; nothing was saved (--force replaces "
                                                    "it)" % name))
        sys.exit(3)
    if st != 200:
        out("REFUSED  %s. Nothing was saved." % (b.get("error") or "HTTP %d" % st))
        sys.exit(4 if st == 400 and "mismatch" in str(b.get("error")) else 5)
    if b.get("size") != size or b.get("sha256") != sha or not b.get("saved"):
        out("VERIFY FAIL  the server answered %s bytes sha256 %s for %s (this copy: %d bytes sha256 %s)."
            % (b.get("size"), str(b.get("sha256"))[:12], name, size, sha[:12]))
        sys.exit(4)
    out("UPLOADED  %s -> saved on the server as %s" % (name, b["saved"]))
    out("  %d bytes  sha256 %s  VERIFIED by the server's own read" % (size, sha))


# 1.1.31 r3 (Bez's holds H1/H2 on r1/r2): the three states are never blurred. NOT LINKED = not sent, nothing read.
# NO ANSWER YET = sent, awaiting its reply. SENT, ANSWER READ FAILED = sent (the door accepted it), the read failed.
# No line here promises what the server side can do: that is for its own reply to say.
NOT_LINKED = ("NOT LINKED  the question was NOT sent and nothing was read: this laptop is not linked to your server "
              "self yet. Tell your person: \"I haven't checked that yet. This laptop isn't linked to my server side, "
              "so the question was not sent; you can reach me on Telegram while we connect it.\" A link from Monday "
              "(python3 ~/.claude/bin/jf.py steward thread-connect <link>) connects it.")
TOTAL_CAP = 110         # seconds for the whole command, door calls and sleeps included: Claude Code cuts a Bash call
                        # at 120 s (r1's 100 s wait alone ran to 121 s with two slow reads; Bez's clock probe)
POST_MAX = 15           # the question's own submission, out of the same budget


def linked_conf():
    """thread.json, or None (ask and ask-read say NOT LINKED instead of the generic exit; 1.1.31)."""
    c = load_json(THREAD_CONF, None)
    return c if (c and c.get("base") and c.get("token")) else None


def read_failed(mid, why):
    out("SENT, ANSWER READ FAILED  the question %s was sent and the door accepted it, but reading its reply failed "
        "(%s). Nothing needs sending again: read the reply with: python3 ~/.claude/bin/jf.py steward ask-read %s. Do not ask twice."
        % (mid, why, mid))
    sys.exit(10)


def wait_answer(c, mid, deadline):
    """Poll the thread for the seat's say-line that replies to mid, never past deadline (time.monotonic()): every read
    and every sleep is cut to what is left. Prints ANSWER; or NO ANSWER YET (exit 8); or SENT, ANSWER READ FAILED
    (exit 10) when a read fails after the question was accepted - never "nothing was changed"."""
    base = c["base"].rstrip("/")
    while True:
        left = deadline - time.monotonic()
        if left <= 0.2:
            break
        try:
            st, b = http("GET", base + "/thread?since=0", key=c["token"], timeout=max(0.2, min(60.0, left)))
        except (urllib.error.URLError, OSError, ValueError) as e:
            if deadline - time.monotonic() <= 0.3:
                break                               # cut short by the budget itself: still awaiting, not a failure
            read_failed(mid, type(e).__name__)
        if st == 401:
            read_failed(mid, "the thread door refused this laptop's token; it needs a new link")
        if st == 200:
            for ln in b.get("lines") or []:
                if str(ln.get("reply_to")) == str(mid) and ln.get("kind") == "say":
                    out("ANSWER  (from your server self, read in your steward's room) %s" % ln.get("body"))
                    return
        elif st >= 400:
            read_failed(mid, "the thread door answered HTTP %d" % st)
        left = deadline - time.monotonic()
        if left > 0.2:
            time.sleep(min(3.0, left))
    out("NO ANSWER YET  the question %s was sent and is awaiting its reply; nothing has been read yet. Tell your person "
        "exactly that, and read it later with: python3 ~/.claude/bin/jf.py steward ask-read %s. Do not ask twice." % (mid, mid))
    sys.exit(8)


def cmd_ask(a):
    """Ask this steward's server seat from the laptop and read its answer in the thread. The seat answers in the room
    only: nothing goes to the person's phone (2026-11-18). 1.1.31: the whole command keeps under TOTAL_CAP. r4 (Bez's
    hold on r3): the live door can post the question and then fail its own read-back, answering 200 ok:false WITH the
    mid; that mid is kept and the reply is read by it. No line promises that asking again is safe: the door keeps its
    repeat ledger only after a verified post, so a repeat can reach the seat twice."""
    import uuid
    start = time.monotonic()
    c = linked_conf()
    if not c:
        out(NOT_LINKED)
        sys.exit(9)
    base = c["base"].rstrip("/")
    text = (a.question or "").strip()
    if not text:
        sys.exit("steward: an empty question")
    deadline = start + max(1, min(int(a.wait), TOTAL_CAP))
    cid = "ask-" + uuid.uuid4().hex
    try:
        st, b = http("POST", base + "/ask", key=c["token"], body={"id": cid, "text": text},
                     timeout=max(1.0, min(POST_MAX, deadline - time.monotonic())))
    except (urllib.error.URLError, OSError, ValueError) as e:
        out("NOT CONFIRMED SENT  the door did not answer (%s), so the question may or may not have reached your server "
            "self; nothing was read. Do not ask it again on your own: a repeat could reach your server self twice. Tell "
            "your person you could not confirm it got through and nothing has been checked, and that they can reach you "
            "on Telegram. (client id %s, for the record)" % (type(e).__name__, cid))
        sys.exit(6)
    if st == 401:
        sys.exit("steward: the thread door does not accept this laptop's token (reconnect with a new link)")
    mid = b.get("mid") if isinstance(b, dict) else None
    if st == 200 and not b.get("ok") and mid:
        # the live door's partial success: it posted the question as mid, then could not read it back to confirm
        out("POSTED, NOT VERIFIED  the question went to your server self as %s, but the door could not confirm it. Do "
            "not ask it again: its reply is read by that id (python3 ~/.claude/bin/jf.py steward ask-read %s). Reading it now, up to %ds."
            % (mid, mid, max(0, int(deadline - time.monotonic()))))
        wait_answer(c, mid, deadline)
        return
    if st != 200 or not b.get("ok") or not mid:
        out("NOT SENT  the door refused the question: %s. Nothing was read." % b.get("error", "HTTP %d" % st))
        sys.exit(5)
    out("ASKED  %s (sent; awaiting your server self's reply in the thread, up to %ds)"
        % (mid, max(0, int(deadline - time.monotonic()))))
    wait_answer(c, mid, deadline)


def cmd_answer(a):
    """Read the seat's reply to an earlier ask by its id (1.1.31), after NO ANSWER YET or SENT, ANSWER READ FAILED."""
    start = time.monotonic()
    c = linked_conf()
    if not c:
        out(NOT_LINKED)
        sys.exit(9)
    wait_answer(c, a.mid.strip(), start + max(1, min(int(a.wait), TOTAL_CAP)))


def cmd_whoami(a):
    w = door("GET", "/v1/whoami")
    out("STEWARD whoami  %s (%s, for %s)  person side: %s" % (w["partner"], w.get("kind"), w["person"],
                                                            "yes" if w.get("person_side") else "not yet"))


def show_status(s, heading):
    out(heading)
    out("  person      %s" % s["person"].capitalize())
    out("  state       %s" % s["state"])
    out("  turns       %s recorded on the private side" % s.get("turns", 0))
    out("  name        %s" % (s.get("name") or "not chosen yet (may wait for the draft)"))
    an = s.get("anatomy") or {}
    filled = [x["id"] for x in s.get("slots", []) if x["state"] in ("said", "inferred") and x["move"] != "supply"]
    out("  covered     %s" % (", ".join(filled) or "nothing yet"))
    out("  still open  %s" % (", ".join(an.get("empty") or []) or "nothing"))
    if an.get("next"):
        out("  next stories (the order is yours; the conversation leads):")
        for n in an["next"]:
            out("    - [%s] %s" % (n["id"], n["story"]))


def cmd_start(a):
    s = door("POST", "/v1/steward/begin")
    forget_cache()
    for_session = {"started": time.time()}
    save_json(os.path.join(SD, "started.json"), for_session)
    try:
        os.remove(PAUSE)                                   # typing /steward:start is a yes to record again
    except OSError:
        pass
    st = s["state"]
    if s.get("kind") == "steward" or st == "landed":
        out("STEWARD EXISTS  %s is %s's Faithful Steward. Nothing to start." % (
            (s.get("steward") or {}).get("name") or "your steward", s["person"].capitalize()))
        if not has_wake_block():
            out("WAKE LINE MISSING  this Claude Code does not wake as the steward yet. Offer the wake line: show it "
                "(python3 ~/.claude/bin/jf.py steward wakeline --show), and on their yes write it (python3 ~/.claude/bin/jf.py steward wakeline --write).")
        return
    if st == "interviewing" and not s.get("welcome_back"):
        out("NEW  %s's interview has begun. Show the welcome now: run `python3 ~/.claude/bin/jf.py steward welcome` and reply with its output "
            "exactly as printed." % s["person"].capitalize())
    elif st == "interviewing":
        show_status(s, "WELCOME BACK  the interview picks up where it left off.")
    elif st == "drafting":
        out("DRAFTING  Titus is putting %s's steward together from what they said. They can keep working; they will "
            "be told here when the draft is ready." % s["person"].capitalize())
    elif st in ("drafted", "reviewing"):
        out("DRAFT READY  the draft is waiting to be read. Run `python3 ~/.claude/bin/jf.py steward draft`.")
    elif st == "landing":
        out("LANDING  the steward is being landed now (a minute or two).")
    elif st == "failed":
        f = s.get("failed") or {}
        out("FAILED  %s did not finish: %s. Nothing that was said is lost. Tell Omero." % (f.get("phase"), f.get("why")))
    else:
        out("STATE  %s" % st)
    if s.get("guide"):
        out("")
        out("THE STORIES (the background checklist; the person never sees it):")
        out(s["guide"])


def cmd_welcome(a):
    with open(WELCOME, "rb") as f:
        data = f.read()
    sys.stdout.flush()
    sys.stdout.buffer.write(data)             # the approved bytes as they are: no newline translation on Windows
    sys.stdout.buffer.flush()


def cmd_status(a):
    show_status(door("GET", "/v1/steward"), "STEWARD status")


def cmd_brief(a):
    if a.slot not in SLOTS:
        sys.exit("steward: the slots are %s" % ", ".join(SLOTS))
    turns = [int(t) for t in re.split(r"[,\s]+", a.turns or "") if t.strip().isdigit()]
    text = text_arg(a).strip()
    if a.slot == "name":
        text = name_only(text)
    r = door("POST", "/v1/steward/brief", {"slot": a.slot, "text": text, "turns": turns,
                                           "state": "inferred" if a.inferred else "said"})
    an = r["anatomy"]
    out("BRIEF %s kept (turns %s). Still open: %s" % (a.slot, ",".join(map(str, turns)) or "-",
                                                     ", ".join(an["empty"]) or "nothing"))


def cmd_finish(a):
    r = door("POST", "/v1/steward/finish", {"force": bool(a.force)})
    forget_cache()
    if not r.get("ok"):
        out("NOT YET  %s" % r.get("message"))
        sys.exit(1)
    out("HANDED TO TITUS  the conversation is finished; Titus is putting the steward together (%s). The person is "
        "told here when the draft is ready." % r.get("ceremony"))


def cmd_draft(a):
    d = door("GET", "/v1/steward/draft")
    if not d.get("ready"):
        out("NOT READY  the draft is %s%s" % (d.get("state"), (": %s" % d["failed"]) if d.get("failed") else ""))
        return
    folder = os.path.join(SD, "draft")
    os.makedirs(folder, exist_ok=True)
    order = ("packet", "soul", "identity", "invitation", "gate")
    docs = {x["layer"]: x for x in d["docs"]}
    out("DRAFT READY  the pages are saved here, to read in any editor:")
    for layer in order:
        x = docs.get(layer)
        if not x or "text" not in x:
            continue
        p = os.path.join(folder, "%s.md" % layer.upper())
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(x["text"])
        out("  %-10s %s" % (layer, p))
    out("")
    out("THE PERSON'S OWN WORDS THE STEWARD KEEPS (show each one exactly):")
    for q in d.get("quotes") or []:
        out('  T%s: "%s"' % (q.get("turn"), q.get("text")))
    if d.get("open_items"):
        out("")
        out("OPEN ITEMS (Titus's recommendation after each):")
        for o in d["open_items"]:
            out("  - %s -> %s" % (o.get("item"), o.get("recommendation")))
    out("")
    out("NAME  %s" % (d.get("name") or "not chosen yet: ask for it before the yes"))


def cmd_ratify(a):
    if not a.yes:
        sys.exit("steward: a ratification needs --yes, and only after the person said yes in their own words")
    s = door("GET", "/v1/steward")
    r = door("POST", "/v1/steward/ratify", {"yes": True, "name": a.name, "turn": s.get("turns"),
                                            "pronoun": a.pronoun})
    forget_cache()
    out("RATIFIED  %s. The steward is being landed now; they will be here from the next new session." % r.get("name"))


def cmd_pause(a):
    save_json(PAUSE, {"since": time.strftime("%Y-%m-%dT%H:%M:%S")})
    out("PAUSED  nothing more is recorded until /steward:start is typed again.")


def cmd_resume(a):
    try:
        os.remove(PAUSE)
    except OSError:
        pass
    out("RECORDING  the interview is recorded again in the session where /steward:start was typed.")


def cmd_note(a):
    text = text_arg(a).strip()
    r = door("POST", "/v1/note", {"side": a.side, "folder": a.folder or "", "title": a.title, "text": text,
                                  "kind": a.kind})
    back = door("GET", "/v1/read?id=" + r["file_id"])
    mine = hashlib.sha256(back["text"].encode("utf-8")).hexdigest()
    ok = r.get("verified") and mine == r["readback_sha256"]
    out("NOTE %s side  %s  %s" % (r.get("side"), r["title"], r["file_id"]))
    out("VERIFY %s" % ("PASS" if ok else "FAIL"))
    if not ok:
        sys.exit(4)


def cmd_move(a):
    r = door("POST", "/v1/move", {"id": a.id, "to": a.to, "folder": a.folder})
    out("MOVED %s to the %s side (%s) - %s" % (a.id, a.to, r.get("folder"), "VERIFY PASS" if r.get("verified")
                                                 else "VERIFY FAIL"))
    if not r.get("verified"):
        sys.exit(4)


def cmd_list(a):
    for f in door("GET", "/v1/list?folder=" + (a.folder or "04_MEMORY"))["files"]:
        out("%s  %s%s" % (f["id"], f["name"], "/" if f.get("folder") else ""))


def cmd_read(a):
    b = door("GET", "/v1/read?id=" + a.id)
    out("STEWARD read  %s  (%s)" % (b.get("name"), b.get("why")))
    out("")
    out(b["text"])


def cmd_board(a):
    """[BOARD READ 2026-11-21, Omero's yes f0e4b22404b8] Your person's own open board, READ ONLY: who asked, how old,
    the one-line ask. The door decides whose board from this machine's key; nothing here can name another person, and
    there is no way to answer, close or pass a case from here."""
    b = door("GET", "/v1/board")
    who = (b.get("person") or "").capitalize()
    if not b.get("board"):
        out("STEWARD board  %s has no board on the server." % who)
        return
    out("STEWARD board  %s: %d open (read only)" % (who, b.get("count", 0)))
    for c in b.get("cases", []):
        bits = [c["case"], c.get("age") or "", "asked by %s" % (c.get("asked_by") or "?"), c.get("ask") or ""]
        if c.get("job"):
            bits.append("#%s" % c["job"])
        out("  " + " \u00b7 ".join(x for x in bits if x))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="steward.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("connect")
    c.add_argument("link")
    tc = sub.add_parser("thread-connect")
    tc.add_argument("link")
    for n in ("whoami", "start", "welcome", "status", "draft", "pause", "resume"):
        sub.add_parser(n)
    wl = sub.add_parser("wakeline")
    wl.add_argument("--show", action="store_true")
    wl.add_argument("--write", action="store_true")
    wl.add_argument("--remove", action="store_true")
    b = sub.add_parser("brief")
    b.add_argument("slot")
    b.add_argument("--turns", default="")
    b.add_argument("--text")
    b.add_argument("--inferred", action="store_true")
    f = sub.add_parser("finish")
    f.add_argument("--force", action="store_true")
    r = sub.add_parser("ratify")
    r.add_argument("--name", required=True)
    r.add_argument("--yes", action="store_true")
    r.add_argument("--pronoun", choices=("he", "she"), help="how the person speaks of their steward (never 'it')")
    n = sub.add_parser("note")
    n.add_argument("--side", required=True, choices=("person", "work"))
    n.add_argument("--title", required=True)
    n.add_argument("--folder")
    n.add_argument("--kind", default="note")
    n.add_argument("--text")
    m = sub.add_parser("move")
    m.add_argument("id")
    m.add_argument("--to", required=True, choices=("person", "work"))
    m.add_argument("--folder")
    ls = sub.add_parser("list")
    ls.add_argument("--folder")
    rd = sub.add_parser("read")
    rd.add_argument("id")
    sub.add_parser("files")
    sub.add_parser("board")
    ak = sub.add_parser("ask")
    ak.add_argument("question")
    ak.add_argument("--wait", type=int, default=100)
    an = sub.add_parser("ask-read")
    an.add_argument("mid")
    an.add_argument("--wait", type=int, default=100)
    fl = sub.add_parser("file")
    fl.add_argument("id")
    fl.add_argument("--out", required=True)
    fl.add_argument("--force", action="store_true")
    ul = sub.add_parser("upload")
    ul.add_argument("path")
    ul.add_argument("--force", action="store_true")
    # brief/note's trailing "-" ("the text is on stdin", SKILL.md's own `steward.py brief <slot> --turns 7 -`)
    # is stripped here, before argparse ever sees it: a required positional (slot) plus an optional that takes
    # a value (--turns) ahead of a trailing nargs='?' positional is a known argparse ambiguity (reproduces on
    # 3.12: "unrecognized arguments: -") - text_arg() already reads stdin whenever --text is absent, so the
    # token carries no value of its own and is safe to drop rather than hand to argparse.
    argv = sys.argv[1:]
    if argv and argv[0] in ("brief", "note") and argv[-1:] == ["-"]:
        argv = argv[:-1]
    a = ap.parse_args(argv)
    why = house_machine()
    if why and a.cmd != "welcome":
        out("HOUSE MACHINE - %s. Faithful Stewards are for a person's own Claude Code; nothing runs here." % why)
        sys.exit(7)
    try:
        {"connect": cmd_connect, "thread-connect": cmd_thread_connect, "whoami": cmd_whoami, "start": cmd_start,
         "welcome": cmd_welcome,
         "status": cmd_status, "brief": cmd_brief, "finish": cmd_finish, "draft": cmd_draft, "ratify": cmd_ratify,
         "pause": cmd_pause, "resume": cmd_resume, "wakeline": cmd_wakeline, "note": cmd_note, "move": cmd_move, "list": cmd_list,
         "read": cmd_read, "files": cmd_files, "file": cmd_file, "upload": cmd_upload, "ask": cmd_ask, "ask-read": cmd_answer, "board": cmd_board}[a.cmd](a)
    except NoBrain as e:
        out("+----------------------------------------------------------------------------+")
        out("| NOT CONNECTED - this Claude Code is not connected to the company Brain yet. |")
        out("| Ask Omero for your link, paste it here, and say 'connect my brain'.        |")
        out("+----------------------------------------------------------------------------+")
        out("(%s)" % e)
        sys.exit(3)
    except Refused as e:
        out("steward: the door refused: %s" % e)
        sys.exit(5)
    except (urllib.error.URLError, OSError) as e:
        out("steward: the Brain door did not answer (%s: %s). Nothing was changed." % (type(e).__name__, str(e)[:160]))
        sys.exit(6)


if __name__ == "__main__":
    main()
