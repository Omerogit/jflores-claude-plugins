# -*- coding: utf-8 -*-
"""steward client upload: the name check uses fullmatch, so a name ending in a newline is NOT sent (pool-steward-door-round-r2-hardening).
MUST-FAIL on 1.1.42 as built in steward-thread-upload-1231-r1 (steward.py.base here): `UPLOAD_NAME.match` + "$" accepts "a.json\\n".
Run:  python client/test_steward_client_fullmatch_1231.py [path/to/steward.py]   (default: the steward.py beside this file)
"""
import importlib.util
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "plugins", "steward", "skills", "start", "scripts", "steward.py")   # in the repo: tests/ beside plugins/
fails = 0


def check(name, ok, got=None):
    global fails
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  got=%r" % (got,)))
    if not ok:
        fails += 1


import importlib.machinery
M = importlib.machinery.SourceFileLoader("steward_under_test", PATH).load_module()

src = open(PATH, encoding="utf-8").read()
check("the upload command refuses by fullmatch, not match", 'UPLOAD_NAME.fullmatch(name)' in src and 'UPLOAD_NAME.match(name)' not in src)
for bad in ("a.json\n", "a.json\r\n", "a\n", "x y", ".hidden", "a..b"):
    ok = M.UPLOAD_NAME.fullmatch(bad) is not None and ".." not in bad
    check("name %r is refused" % bad, not ok, ok)
for good in ("recruiting-board.json", "a", "A_b-1.2.csv", "a" * 80):
    check("name %r passes" % good, M.UPLOAD_NAME.fullmatch(good) is not None)
check("81 characters are refused", M.UPLOAD_NAME.fullmatch("a" * 81) is None)

# behaviour, not just the regex: cmd_upload on a file whose NAME ends in a newline stops at the name check
if os.name == "posix":
    import argparse
    d = tempfile.mkdtemp(prefix="silas-nl-")
    f = os.path.join(d, "board.json\n")
    open(f, "w").write("x")
    said = []
    real_out = M.out
    M.out = lambda *x, **k: said.append(" ".join(str(i) for i in x))
    try:
        try:
            M.cmd_upload(argparse.Namespace(path=f, force=False))
            code = None
        except SystemExit as e:
            code = e.code
    finally:
        M.out = real_out
        os.remove(f)
        os.rmdir(d)
    check("cmd_upload on a newline-named file stops at the NAME check (exit 2, 'name must be')",
          code == 2 and any("name must be" in t for t in said), (code, said))

# Not covered here, and said so: a real laptop run of `upload` on a newline-named file (this house machine refuses to run steward.py).

print("\n%d failure(s)" % fails)
sys.exit(1 if fails else 0)
