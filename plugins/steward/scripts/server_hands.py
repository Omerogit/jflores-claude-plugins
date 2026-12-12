# -*- coding: utf-8 -*-
"""ONE STEWARD, ONE ANSWER (1.1.31, 2026-12-12, build samuel-laptop-mail-one-answer).

What happened: on 12-12 Omar asked Samuel on his laptop whether Samuel got his email. The laptop body said it could
not open or check email. Samuel on Telegram (the server seat, which holds the samuel@ mailbox) said it had it. Two
bodies of one teammate gave him opposite answers.

The laptop has had a door to its own server seat since 1.1.18: `steward.py ask "<question>"` posts the question into
the steward's room, the seat answers it with whatever hands it really has, and the answer comes back to the laptop.
Nothing told the laptop body to use it. This module does:

  standing_rule()  one paragraph added to every waking of a landed steward: before you say you can't, ask your server
                   self, and answer only from what it actually replies, saying where it was read.
  nudge(prompt)    on a prompt that touches something the server seat MAY hold, one context line with the exact
                   command. Silent on every other prompt.

r3 (Bez's hold H1 on r1/r2): the list below is ROUTING HINTS, never a statement of what any steward's server holds.
Stewards differ (on 12-12 Haru's seat had no calendar or work-mail credentials and no steward had a calendar-write
block), and a matched word proves nothing. The words here never promise a hand: the laptop asks, and relays what the
server says, including an honest "I don't have that". Three states are kept apart in the words: NOT SENT (no link,
nothing read), SENT AND AWAITING ITS REPLY, and SENT BUT THE ANSWER READ FAILED.

The hint ids follow the parity ids (skills/parity/scripts/parity.py), so this list and the weekly parity check
(office/steward_parity.py) speak the same words. Matching leans wide on purpose: a false match costs one context line,
a missed one costs a wrong "I can't".
"""
import os
import re
import sys

# (hint id, plain words, regex). Things a steward's server seat MAY hold; whether it does is the seat's to say.
HANDS = [
    ("mail", "email",
     r"e-?mails?|inbox|mailbox|correos?|mails?\b|gmail|ionos|outlook|attachment|adjunto|newsletter|"
     r"(did|have) you (get|got|receive|see|read) (my|the|his|her|their|it|that|this)|"
     r"(recibiste|te lleg[oó]|viste) (mi|el|la|lo|eso)"),
    ("calendar", "the calendar",
     r"calendars?|calendario|agenda|appointments?|citas?\b|meetings?\b|reuni[oó]n|schedule[ds]?\b|"
     r"what('s| is| do i have) (on )?(today|tomorrow|this week|monday|tuesday|wednesday|thursday|friday)"),
    ("texts", "texts, calls or voicemails",
     r"\btexts?\b|\bsms\b|mensajes?|voicemails?|buz[oó]n|google voice|dialpad|missed calls?|llamadas?|recordings?|"
     r"grabaci[oó]n"),
    ("hcp", "Housecall Pro",
     r"housecall|\bhcp\b|\bjob ?#?\d{3,}|ticket|estimates?|invoices?|factura|cotizaci[oó]n"),
    ("telegram-files", "a photo or file sent on Telegram",
     r"telegram|the (photo|picture|file|pdf|document) (i|he|she) sent|la (foto|imagen) que"),
    ("banks", "bank statements",
     r"\bbank\b|banco|statements?|estado de cuenta|lender|deposits?|dep[oó]sito"),
    ("board", "the board and its cases", r"\bboard\b|\bcases?\b|\bC-\d+\b|pendientes"),
]
_RX = [(hid, label, re.compile(rx, re.I)) for hid, label, rx in HANDS]

# The exact words for an unlinked laptop (Bez's example, r1 verdict): no promise that a hand exists, no claim of a read.
NOT_LINKED_SAY = ("I haven't checked that yet. This laptop isn't linked to my server side, so the question was not "
                  "sent; you can reach me on Telegram while we connect it.")


def touched(prompt):
    """The hints a prompt touches, in list order: [(id, label)]."""
    p = prompt or ""
    return [(hid, label) for hid, label, rx in _RX if rx.search(p)]


def steward_cmd(root):
    """The exact command line for steward.py, with this machine's own python (the hook runs under it)."""
    exe = sys.executable or "python3"
    path = os.path.join(root, "skills", "start", "scripts", "steward.py")
    q = (lambda s: '"%s"' % s) if os.name == "nt" or " " in exe + path else (lambda s: s)
    return "%s %s" % (q(exe), q(path))


def standing_rule(agent, person, root, linked):
    """The paragraph every waking of a landed steward carries."""
    cmd = steward_cmd(root)
    v = {"a": agent, "p": person, "c": cmd, "nl": NOT_LINKED_SAY}
    rule = (
        "ONE STEWARD, ONE ANSWER. You are %(a)s here on %(p)s's laptop, and you are also %(a)s on the server "
        "(Telegram). Your server self may have hands this laptop does not, such as a mailbox, a calendar, texts, "
        "Housecall Pro or the board, but which ones it has differs from steward to steward and you cannot know from "
        "here. They are one teammate: never give %(p)s a different answer than your server self would. When %(p)s "
        "asks about something you have no tool for here, do not say you can't, and do not say your server side has "
        "it either. Ask your server self:\n"
        "  %(c)s ask \"<the question, with everything your server self needs to find it>\"\n"
        "and answer only from what it actually replies, naming where it was read (\"I checked on my server side: "
        "...\"). If it replies that it does not have that hand either, say exactly that, once, in its words. The "
        "command prints one of these, and each means something different:\n"
        "  ANSWER: the reply. Answer from it.\n"
        "  NO ANSWER YET: the question was sent and is awaiting its reply; nothing has been read yet. Say exactly "
        "that, and read it later with %(c)s ask-read <the id it printed>. Never ask twice.\n"
        "  SENT, ANSWER READ FAILED: the question was sent, but reading the reply failed. Do not say nothing "
        "happened and do not ask again: read it with %(c)s ask-read <the id it printed>.\n"
        "  POSTED, NOT VERIFIED: the question reached your server self but the door could not confirm it; the "
        "command goes on to read the reply by its id. Never ask again: use %(c)s ask-read <the id it printed>.\n"
        "  NOT CONFIRMED SENT: you do not know whether the question arrived, and nothing was read. Do not ask again on "
        "your own (it could arrive twice). Say you could not confirm it got through and nothing has been checked, and "
        "that %(p)s can reach you on Telegram.\n"
        "  NOT LINKED: the question was NOT sent and nothing was read. Say: \"%(nl)s\"\n" % v)
    if not linked:
        rule += ("THIS LAPTOP IS NOT LINKED to your server self yet, so an ask will print NOT LINKED. Never answer as "
                 "if you had checked, and never promise what your server side can do. A link from Monday (steward.py "
                 "thread-connect <link>) connects it.\n")
    return rule


def nudge(prompt, agent, person, root, linked):
    """One context line when the prompt touches a hint; "" otherwise."""
    if os.environ.get("STEWARD_RUNNER_JOB") or os.environ.get("STEWARD_SERVER_SELF") == "off":
        return ""                       # a job from the seat itself never asks the seat back
    hands = touched(prompt)
    if not hands:
        return ""
    cmd = steward_cmd(root)
    names = ", ".join(label for _hid, label in hands)
    if not linked:
        return ("[steward] This may touch %s. If you have no tool for it on this laptop, do not say you can't, and do "
                "not claim to have checked: this laptop is not linked to your server self, so nothing can be sent or "
                "read. Say: \"%s\"\n" % (names, NOT_LINKED_SAY))
    return ("[steward] This may touch %s. Whether your server self (%s on Telegram) has that is for it to say. If you "
            "have no tool for it on this laptop, do not say you can't: ask with %s ask \"<the question>\" and answer "
            "only from what it replies, saying you checked on your server side.\n" % (names, agent, cmd))
