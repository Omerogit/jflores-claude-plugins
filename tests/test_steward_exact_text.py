# -*- coding: utf-8 -*-
# Steward 1.1.24 (pool-steward-runner-exact-words): a job that carries an EXACT TEXT block goes out as those bytes or not at
# all. Offline: the real runner.py, a fake `claude` that plays three laptops (obeys, rewords, stops), throwaway folders.
#   Run: python tests/test_steward_exact_text.py   (exit 0 = all pass)
#   STEWARD_RUNNER_UNDER_TEST=<path to a runner.py> runs it against today's runner: it must FAIL there.
import importlib.util as ilu
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.environ.get("STEWARD_RUNNER_UNDER_TEST") or os.path.join(HERE, "..", "plugins", "steward", "scripts", "runner.py")
SCRIPTS = os.path.dirname(os.path.abspath(RUNNER))
TMP = tempfile.mkdtemp(prefix="exact-")
SH = os.path.join(TMP, "sh")
os.makedirs(SH)
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(detail)[:700]), flush=True)
    if not cond:
        fails.append(name)


WORDS = "Hi Mr. Guajardo, which block is it, 6, 7 or 8?\nThank you,\nJ Flores  (two spaces) áé "
JOB = ("send this Google Voice text to Mr. Guajardo\n\n<<<EXACT TEXT\n" + WORDS + "\nEXACT TEXT>>>")
# the fake claude: the job text says how this laptop behaves (OBEY, REWORD, STOP, LIMIT)
FAKE = os.path.join(TMP, "claude")
open(FAKE, "w").write('''#!/usr/bin/env python3
import sys
p = sys.stdin.read()
words = p.split("<<<EXACT TEXT\\n", 1)[1].split("\\nEXACT TEXT>>>", 1)[0] if "<<<EXACT TEXT" in p else ""
if "OBEY" in p:
    print("typed it, read it back, sent it.\\n<<<SENT AS READ BACK\\n" + words + "\\nSENT AS READ BACK>>>")
elif "REWORD" in p:     # the 12-01 failure: it wrote its own sentence and said it sent
    print("sent it.\\n<<<SENT AS READ BACK\\nnone of them sit on the expressway frontage road... Which block, 6, 7 or 8?\\nSENT AS READ BACK>>>")
elif "SILENT" in p:     # reworded and gave no read-back at all
    print("done, sent the text.")
elif "EDGE1" in p:     # right words, a lost trailing space
    print("sent.\\n<<<SENT AS READ BACK\\n" + words.rstrip(" ") + "\\nSENT AS READ BACK>>>")
elif "EDGE2" in p:     # right words, a leading blank line
    print("sent.\\n<<<SENT AS READ BACK\\n\\n" + words + "\\nSENT AS READ BACK>>>")
elif "ECHOBAD" in p:   # a matching read-back first, a wrong one last
    print("<<<SENT AS READ BACK\\n" + words + "\\nSENT AS READ BACK>>>\\nthen again\\n<<<SENT AS READ BACK\\nother words\\nSENT AS READ BACK>>>")
elif "ECHO" in p:      # echoes the template first, the real read-back last
    print("form:\\n<<<SENT AS READ BACK\\n<the sent text, copied from the page>\\nSENT AS READ BACK>>>\\nsent.\\n<<<SENT AS READ BACK\\n" + words + "\\nSENT AS READ BACK>>>")
elif "LONG" in p:      # 6000 characters of chatter after the read-back
    print("<<<SENT AS READ BACK\\n" + words + "\\nSENT AS READ BACK>>>\\n" + "x" * 6000)
elif "SLEEPY" in p:
    import time; time.sleep(30)
elif "LIMIT" in p:
    print("STOPPED: the box took only 40 characters and cut the text; nothing sent.")
''')
os.chmod(FAKE, 0o755)
os.environ.update(STEWARD_HOME=SH, STEWARD_CLAUDE=FAKE, STEWARD_IGNORE_HOUSE="1")
sys.path.insert(0, SCRIPTS)
spec = ilu.spec_from_file_location("runner", RUNNER)
RN = ilu.module_from_spec(spec)
spec.loader.exec_module(RN)
RN.TC.conf = lambda: {"steward": "omar-samuel", "person": "omar", "base": "x", "token": "t"}
RN.TC._steward_name = lambda c: "Samuel"
told = []
RN.tell = lambda c, cid, text: told.append(text) or True
need = all(hasattr(RN, n) for n in ("parse_exact", "exact_verdict", "EXACT_RULES"))


def go(mid, job):
    shutil.rmtree(RN.RD, ignore_errors=True)
    del told[:]
    RN.save(os.path.join(RN.JOBS, "%s.job.json" % mid), {"mid": mid, "ts": 1.0, "job": job})
    RN.run(mid)
    RN.report({"steward": "omar-samuel", "person": "omar"}, RN.load(RN.STATE, {}))
    return told[-1] if told else ""


try:
    # 1. the prompt: the block is called out as bytes to send, never reworded, read back before Send, STOP if it cannot
    p = RN.preamble({"steward": "omar-samuel", "person": "omar"}, JOB + "\nOBEY")
    check("01 the runner's prompt for a job with an EXACT TEXT block says: only those characters, read back before Send, "
          "STOPPED if they will not fit", "EXACT TEXT block" in p and "BEFORE you press Send" in p and "STOPPED:" in p
          and "Do not fix, shorten" in p, p[-900:])
    plain = RN.preamble({"steward": "omar-samuel", "person": "omar"}, "check free space on C:")
    check("01 a job without the block gets no exact-text rule (nothing else changes)", "EXACT TEXT" not in plain, plain[-200:])

    # 2. the parse: the text is the lines between the markers, byte for byte (two spaces, accents, blank lines kept)
    got = RN.parse_exact(JOB) if need else (None, None)
    check("02 the block's text is taken byte for byte", got == (WORDS, None), got)
    check("02 an unclosed block, two blocks, an empty block: an error, never a guess",
          need and all(RN.parse_exact(j)[1] for j in (
              "x\n<<<EXACT TEXT\nabc", "<<<EXACT TEXT\na\nEXACT TEXT>>>\n<<<EXACT TEXT\nb\nEXACT TEXT>>>",
              "<<<EXACT TEXT\n\nEXACT TEXT>>>")), "")

    # 3. a laptop that obeys: the room hears the words and the read-back match
    r = go("m1", JOB + "\nOBEY")
    check("03 a faithful send is reported as sent as given, with the words and the read-back", "EXACT TEXT MATCHES" in r and "character for character" in r
          and WORDS in r and "What the session read back" in r and "What the page showed" not in r and "NOT CONFIRMED" not in r, r)

    # 4. THE 12-01 FAILURE: the laptop rewords and says it sent. MUST FAIL ON TODAY'S RUNNER (it reports a plain "done").
    r = go("m2", JOB + "\nREWORD")
    check("04 a reworded send is reported NOT CONFIRMED, with what was meant to go and what the page showed",
          "EXACT TEXT NOT CONFIRMED" in r and "is different from the exact text" in r and "possibly different" not in r
          and WORDS in r and "expressway frontage road" in r and "What the session read back" in r and "character for character" not in r, r)
    r = go("m3", JOB + "\nSILENT")
    check("04 a send with no read-back at all is NOT CONFIRMED too, and says there was none", "EXACT TEXT NOT CONFIRMED" in r
          and "gave no read-back" in r and "possibly different" in r and WORDS in r, r)

    # 5. a send that would alter the text: STOPPED, and it says so; nothing is called sent
    r = go("m4", JOB + "\nLIMIT")
    check("05 a STOP is reported as stopped with the words it was to send", "STOPPED, nothing was sent" in r
          and WORDS in r and "STOPPED: the box took only 40 characters" in r and "character for character" not in r, r)

    # 6. a broken block never runs
    r = go("m5", "send this\n<<<EXACT TEXT\nHi there\nOBEY")
    check("06 an unclosed block does not run: the room hears nothing was sent",
          "could not start" in r and "nothing was sent" in r and "typed it" not in r, r)
    # 7. Nathan/Shallum r1: the compare is exact, the marker checks hold, the last read-back counts, the whole answer is judged
    for tag in ("EDGE1", "EDGE2"):
        r = go("e" + tag, JOB + "\n" + tag)
        check("07 a read-back that differs only by edge whitespace (%s) is NOT CONFIRMED" % tag,
              "EXACT TEXT NOT CONFIRMED" in r and "character for character" not in r, r)
    for j in ("<<<EXACT TEXT\na\nEXACT TEXT>>>\n<<<EXACT TEXT\nb\nEXACT TEXT>>>", "EXACT TEXT>>>\nx\n<<<EXACT TEXT"):
        check("07 two blocks, or a close line before the open line, is an error: %r" % j[:20], need and RN.parse_exact(j)[1], "")
    r = go("eecho", JOB + "\nECHO")
    check("07 a session that echoes the template first and the real read-back last is judged on the last",
          "EXACT TEXT MATCHES" in r, r)
    r = go("eecho2", JOB + "\nECHOBAD")
    check("07 ...and a wrong one last is NOT CONFIRMED (the first never counts)", "EXACT TEXT NOT CONFIRMED" in r, r)
    r = go("elong", JOB + "\nLONG")
    check("07 a read-back followed by more than OUT_MAX of chatter is still judged on the whole answer",
          "EXACT TEXT MATCHES" in r, r)

    # 8. a job ended by the timeout, or by STOP, is never a plain 'done' and never quiet
    RN.JOB_TIMEOUT = 2
    r = go("etime", JOB + "\nSLEEPY")
    check("08 a timed-out job says EXACT TEXT NOT CONFIRMED, it may have sent, with the words",
          "ran past" in r and "EXACT TEXT NOT CONFIRMED" in r and "may have sent" in r and WORDS in r, r)
    shutil.rmtree(RN.RD, ignore_errors=True)
    del told[:]
    RN.save(os.path.join(RN.JOBS, "estop.job.json"), {"mid": "estop", "ts": 1.0, "job": JOB + "\nSTOPPED"})
    RN.save(os.path.join(RN.JOBS, "estop.done.json"), {"mid": "estop", "job_ts": 1.0, "secs": 5, "rc": -15, "out": "",
                                                       "exact": "unconfirmed", "sent": None, "want": WORDS})
    st = {"stopped": ["estop"]}
    RN.report({"steward": "omar-samuel", "person": "omar"}, st)
    r = told[-1] if told else ""
    check("08 a job ended by a STOP says EXACT TEXT NOT CONFIRMED, it may have sent, with the words",
          "ended by a STOP" in r and "EXACT TEXT NOT CONFIRMED" in r and "may have sent" in r and WORDS in r, r)
    # 9. Bez r2: ended after a read-back never contradicts itself
    shutil.rmtree(RN.RD, ignore_errors=True)
    del told[:]
    RN.save(os.path.join(RN.JOBS, "eend.done.json"), {"mid": "eend", "job_ts": 1.0, "secs": 5, "rc": -15, "out": "", "exact": "sent",
                                                      "sent": WORDS, "want": WORDS})
    RN.report({"steward": "omar-samuel", "person": "omar"}, {"stopped": ["eend"]})
    r = told[-1] if told else ""
    check("09 ended after a read-back: NOT CONFIRMED, may have sent, read-back shown, never 'before it could show'",
          "EXACT TEXT NOT CONFIRMED" in r and "may have sent" in r and "Its read-back is below" in r
          and "before it could show" not in r and "What the session read back" in r and "MATCHES" not in r, r)
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("%d failure(s)" % len(fails))
sys.exit(1 if fails else 0)
