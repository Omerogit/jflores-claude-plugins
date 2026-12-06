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

The script is `scripts/workfiles.py` in this skill's base directory. Run it with `python3` (on Windows `python` or
`py -3`). Standard library only; it uses the key already saved by the setup.

- `workfiles.py list [Folder/Sub]` - what is there.
- `workfiles.py put FILE [Folder/Sub]` - save one work file (up to 20 MB). Same name already there is refused;
  add `--replace` only when the person means to put a new version over it.
- `workfiles.py putdir DIR [Folder/Sub]` - copy a whole folder up, keeping its folders. Files already there are skipped
  and listed. It refuses a folder inside OneDrive (or above one) and reads nothing: OneDrive files may live only in the
  cloud, and reading them downloads them.
- `workfiles.py get ID [OUT]` - bring one back by its id.

Rules:
- Work files only. Personal files stay where they are.
- Nothing is deleted, in Drive or on this computer. After saving, show the person what landed (`list`).
- Choose plain folder names by what the work is (Quotes, Reports, Vendors, ...). Say where you saved it.
- If it prints NOT CONNECTED or REFUSED, say so in one line and stop; do not look for a way around it.
