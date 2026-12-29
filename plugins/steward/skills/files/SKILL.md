---
name: files
description: >
  Save, list and fetch the person's WORK files in the company Drive (their WORK FILES folder in the J Flores Brain),
  instead of a personal OneDrive or the desktop. Use whenever a work document is made or needs to be kept: quotes,
  reports, spreadsheets, letters. Never deletes anything.
---

# Work files go to the company Drive

Work files belong in the company's storage, where the company can keep them safe and find them, not on a personal
OneDrive or one computer's desktop. This person's key reaches their own WORK FILES folder and nothing else.

Every command here goes through ONE fixed door, so the person's "Allow" is saved once and matches every time (never put a version number, a path, `cd`, or an env-var such as PYTHONIOENCODING in front of it). The command always begins exactly `python3 ~/.claude/bin/jf.py files` on a Mac, and `python ~/.claude/bin/jf.py files` on Windows; everything that changes (titles, files, ids) goes after that, as arguments. Standard library only. It uses the key already saved by the setup.

- `python3 ~/.claude/bin/jf.py files list [Folder/Sub]` - what is there.
- `python3 ~/.claude/bin/jf.py files put FILE [Folder/Sub]` - save one work file (up to 20 MB). Same name already there is refused;
  add `--replace` only when the person means to put a new version over it.
- `python3 ~/.claude/bin/jf.py files putdir DIR [Folder/Sub]` - copy a whole folder up, keeping its folders. Files already there are skipped
  and listed. It refuses a folder inside OneDrive (or above one) and reads nothing: OneDrive files may live only in the
  cloud, and reading them downloads them.
- `python3 ~/.claude/bin/jf.py files get ID [OUT]` - bring one back by its id.

Rules:
- Work files only. Personal files stay where they are.
- Nothing is deleted, in Drive or on this computer. After saving, show the person what landed (`list`).
- Choose plain folder names by what the work is (Quotes, Reports, Vendors, ...). Say where you saved it.
- If it prints NOT CONNECTED or REFUSED, say so in one line and stop; do not look for a way around it.
