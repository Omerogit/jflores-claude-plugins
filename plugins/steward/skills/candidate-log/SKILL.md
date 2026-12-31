---
name: candidate-log
description: >
  The shared candidate log. Read it before you offer, book or move a candidate's time or write to a candidate, and write to
  it after every send, offer and reply you see, in the same run. The server seat (Samuel) and Harper use the same log, so
  a slot you offer here is never offered again there. Use for every recruiting task: first messages, offers, replies, interviews.
---

# One log for every offer and send

Omar's laptop, his server seat and Harper cannot see each other's sends or calendar moves. This log is how they do. Every
line is written as "laptop" by the door, whatever you send.

Every command goes through ONE fixed door (never a version number, a path, `cd` or an env-var prefix before it):

- `python3 ~/.claude/bin/jf.py candidates slots --day 2026-12-31` - what is booked or offered that day. Read this BEFORE you offer a time.
- `python3 ~/.claude/bin/jf.py candidates read [--candidate "Name"] [--since 24h]` - what was sent, offered or answered.
- `python3 ~/.claude/bin/jf.py candidates log --candidate "Name" --kind K [--slot "YYYY-MM-DD HH:MM"] [--minutes 30] [--channel text] [--summary "one line"]`
  - K is sent, offered, booked, moved, reply_seen, declined or cancelled. Slots are Central time.

Rules:
- In the SAME run, right after each send, offer or reply you see, log it: `sent` for a first message, `offered` with the slot(s), `reply_seen` when they answer.
- Offering, booking or moving into a time another candidate holds is refused as a CLASH, and nothing is written: pick another time. Exit code 3 also means a resend inside two hours; do not add `--again` unless the person asked to send it twice.
- The summary is one line with no phone number, no email and no message text.
- If it prints NOT CONNECTED, NOT SENT or REFUSED, say so in one line and tell the person that the offer was NOT logged. Never skip the log quietly.
