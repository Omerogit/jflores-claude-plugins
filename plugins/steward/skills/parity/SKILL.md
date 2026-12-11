---
name: parity
description: >
  Laptop-to-server parity: tell the house which accounts and tools this person uses their laptop for, so the
  house can start building the missing reach on the steward's server seat (Telegram). Run it
  once after the steward lands, whenever the person starts using something new on this laptop, and when the person
  or Monday asks for "parity".
---

# Parity: tell the house what this laptop is used for

Omero Flores, 2026-12-10: *"when people have things set up on their laptop, and they're working with their faithful
steward, we should automatically start to build the rails necessary to get all the things that they work on their
laptop on the server so that there'll be a seamless transaction between their bench on their laptop and the office
that resides on the server."*

Your server seat (Telegram) cannot use this laptop's browser sign-ins or files. This skill tells Monday which accounts and tools the person actually uses here. The house compares that list with the server seat every week, opens builds for missing rails, and records a named person-step for anything waiting on a sign-in or keydrop. Reporting the list or passing the stand-up gate does not prove that access works. Any password or secret link reaches the house through keydrop, never typed here.

The script is `scripts/parity.py` in this skill's base directory. Run it with `python3` (on Windows `python` or
`py -3`). Standard library only. It reads names, never values: no passwords, cookies, history or file contents.

1. `parity.py scan`: what this laptop shows by name (Claude Code connectors, OneDrive, Granola) and the ids it
   suggests.
2. `parity.py ids`: every id the house knows, each with a plain label.
3. Choose the ids from what you already know of this person's work: what you have done for them here, and what the
   scan found. Ask the person only what you cannot tell, in one short question with the plain labels, never the ids.
4. `parity.py report ID [ID ...]`: sends the list to Monday. When your laptop thread is on, it posts the list itself
   and says SENT. When it prints a line starting `ASK MONDAY:` instead (inside a job from your server seat), put that
   line in your answer exactly as printed, on its own line. That is how it reaches her.

Rules:
- Report what the person actually uses this laptop for, not everything that is installed.
- Never put a password, a code, an address book or a customer's name into the report. Ids only.
- If it prints REFUSED, say so in one line and stop.
