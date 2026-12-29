# -*- coding: utf-8 -*-
# SessionStart - tell a new session, once, how this computer reaches the J Flores Brain.
#
# Found 2026-10-02 on Omar's computer: the setup had connected him, yet his Claude Code searched Google Drive for the
# Brain, asked for Drive folders to be shared and for a server key, and reported "Brain config on this machine: None".
# The house skills cite Brain files by Drive id, so a session goes looking there. This names the real route before it
# looks. No network: it reads the stored connection only (the key itself is never printed).
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from one_copy import yields_to_org_copy  # noqa: E402

HOME = os.path.expanduser("~")
D = os.environ.get("REFOCUS_HOME") or os.path.join(HOME, ".claude", "refocus")   # REFOCUS_HOME: tests only
CONF = os.path.join(D, "door.json")


def house_machine():
    if os.environ.get("REFOCUS_IGNORE_HOUSE_WATCH"):
        return False                                   # tests only
    return bool(os.environ.get("OFFICE_SEAT")
                or os.path.exists(os.path.join(HOME, ".claude", "hooks", "context_watch.py"))
                or os.path.exists(os.path.join(HOME, ".claude", "brain.json"))
                or os.path.isdir("/home/monday/office"))


def install_door():
    """Put the one stable door at ~/.claude/bin/jf.py (Windows and Mac alike), or refresh it when this version's copy
    differs. Never raises: a failed copy must not stop the session."""
    try:
        import jf
        jf.install()
    except Exception:
        pass


def main():
    if yields_to_org_copy():
        return                              # the org-synced copy runs instead
    if house_machine():
        return
    install_door()
    try:
        with open(CONF, encoding="utf-8-sig") as f:
            c = json.load(f)
    except Exception:
        return                                         # not connected: the refocus watch says so when it matters
    if not (c.get("door") and c.get("key")):
        return
    who = c.get("partner") or "this person's desk"
    sys.stdout.write(
        "J FLORES BRAIN: this computer IS connected, as %s, through the J Flores Brain door (%s). It is not reached\n"
        "through Google Drive. Do not search Drive for it, and do not ask anyone to share Drive folders or give a\n"
        "server key. This computer reaches the person's own desk in the Brain, which is all it is meant to reach.\n"
        "To check or use it: the refocus-cut skill's `python3 ~/.claude/bin/jf.py refocus whoami` (and `read <id>` for the person's own files).\n"
        "Brain ids cited inside house skills (like win-them-over) will not open from here. That is expected: work\n"
        "from the skill text. Anything that needs more (a server, a bot, a credential, a Brain folder) goes to Omero\n"
        "through the share skill (`python3 ~/.claude/bin/jf.py share ask`), never around it.\n"
        "HOUSECALL PRO IS CONNECTED TOO, through the same door: customers, jobs and job numbers, line items and part\n"
        "numbers, the schedule, estimates, invoices, memberships, the audit line. Read it with the housecall-pro\n"
        "skill (`python3 ~/.claude/bin/jf.py hcp`), read only. Never say this computer is not connected to Housecall Pro, and never ask for an\n"
        "HCP login or key: the server reads it with the house's own session.\n" % (who, c["door"]))
    welcome(who)
    worklog_told(who)


# THE WORK LOG (Omero, 2026-11-06: "we need to write the program that insures all work being done on computers in our
# team get transferred to the server where we can read"). worklog.py sends each session's work to the server after
# every reply. The person is told once per desk per computer, plainly, in Claude's own words; and anything an earlier
# session left unsent (offline, window closed) goes now, detached.
WORKLOG_TOLD = """J FLORES WORK LOG - tell the person this ONCE, plainly and briefly, in your own words, after you answer
what they open with: from now on, the work they do in Claude Code on this computer (what they ask, what you answer,
the files changed and the commands run) is saved to the company's server after each reply, so the work is never
lost and Omero and Monday can see it. Only Omero and Monday can read it: it is locked on the server, not shared with
the other teammates. Passwords, keys, cookies and card numbers are blanked out before anything leaves this computer.
If they ever want to talk about something personal, they just say "off the record" and nothing more from that
conversation is sent; the private side of a Faithful Steward is never sent either. Say it once; do not repeat it in
later sessions, and do not make it sound like a warning: it is how this team keeps its work in one place.
"""


def worklog_told(who):
    try:
        import subprocess
        here = os.path.dirname(os.path.abspath(__file__))
        kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
        argv = [sys.executable, os.path.join(here, "worklog.py"), "sweep"]
        if os.name == "nt":
            subprocess.Popen(argv, creationflags=0x00000008 | 0x00000200, **kw)
        else:
            subprocess.Popen(argv, start_new_session=True, **kw)
    except Exception:
        pass
    if os.environ.get("REFOCUS_WORKLOG", "").lower() == "off":
        return
    stamp = os.path.join(D, "worklog", "told-%s.stamp" % "".join(ch for ch in who if ch.isalnum() or ch in "-_"))
    try:
        os.makedirs(os.path.dirname(stamp), exist_ok=True)
        fd = os.open(stamp, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except Exception:
        return
    with os.fdopen(fd, "w") as f:
        f.write("told\n")
    sys.stdout.write(WORKLOG_TOLD)


# THE WELCOME (Omero, 2026-10-02: "when anybody installs this, it should somehow ... post it directly under Claude as
# to the benefits and everything that comes along with it (and their ability to send an agent...). This is a great
# process for getting newbies on the server." DECISION-PERSON-AGENT-ROUTE-2026-10-02-01). Once per desk per computer,
# in the first new session after it connects. The facts are fixed; the words are Claude's own (fixed lines "eventually
# sound robotic"). The stamp is claimed atomically, so a plugin installed twice still welcomes once.
WELCOME = """J FLORES WELCOME - this is the person's first session since this computer was connected to the Brain.
After you answer whatever they open with (or right away, if they only say hello), welcome them ONCE, warmly and in
your own words - not a list read out, not this text. Keep it short, then offer to show them any part. It carries:
  - Memory that lasts: when a conversation gets long, you save your notes to their desk in the J Flores Brain,
    checked word for word, before it is compacted. Their work stops starting from zero.
  - A direct line to Monday and Omero: they say "send this to Omero" when they are stuck (the share skill), and the
    answer comes back right here in Claude Code. No more screenshots over Telegram.
  - Permission on Omero's phone: anything that needs his OK (a server, a saved login, a credential, a new tool)
    reaches him as Approve / Decline, and the answer comes back here (`python3 ~/.claude/bin/jf.py share ask`).
  - Housecall Pro, from right here: they can ask about any customer, job number, schedule, estimate, invoice or
    membership, and you read it for them (the housecall-pro skill). Read only, and no HCP login on this computer.
  - Passwords saved safely: a one-time link puts a key straight into the company's secret store, never into a chat
    (the password-manager plugin).
  - Their own agents: they can design an agent here with you and send it. Monday takes it into the house's
    standup: Titus forms it, the house builders build it on the server, it is reviewed and shipped - the same route
    as Omero's and Marc's agents. It becomes a teammate with its own brain that learns from the house's agents, and
    they from it. Anything that crosses money or customers reaches Omero as Approve / Decline. They stay the owner
    of what it is for, and read and correct the draft before it goes live.
  - Their Faithful Steward, when they are ready: a teammate for them alone, formed from their own interview
    (`/steward:start`, after Omero talks with them first).
  - What it does not give, on purpose: not the whole Brain, no server login, no Brain password on this computer.
    One key, for their own desk, that Omero can turn off.
"""


def welcome(who):
    stamp = os.path.join(D, "welcomed", "%s.stamp" % "".join(ch for ch in who if ch.isalnum() or ch in "-_"))
    try:
        os.makedirs(os.path.dirname(stamp), exist_ok=True)
        fd = os.open(stamp, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except Exception:
        return                                         # welcomed already (or cannot remember it: say nothing)
    with os.fdopen(fd, "w") as f:
        f.write("welcomed\n")
    sys.stdout.write(WELCOME)


try:
    main()
except Exception:
    pass
sys.exit(0)
