#!/usr/bin/env python3
"""make-goal's Stop-hook judge gate. Stdlib only; runs under python3 -I (it imports nothing of its own).
usage: judge_gate.py state <repo>
       judge_gate.py judges [--items] <contract.json>
       judge_gate.py hook-command --python P --gate G --root DIR --log FILE --limit L --timeout T --judges-json J
                                  [--mode gate-only]
       judge_gate.py stop --root DIR --log FILE --limit L --timeout T [--mode gate-only] --judge CMD ...
                          [--pin SHA=FILE ...]

state         prints "STATE <realpath of repo> <hex>", the fingerprint a judge prints as its first line.
              hex = sha256(HEAD + "\\n" + status + "\\n" + diff) over `git -C <repo>` rev-parse HEAD (stripped),
              status --porcelain=v1 --untracked-files=all and diff HEAD --binary, both limited to
              -- . ':(exclude).goal'. Exit 1 when git cannot answer (not a repo, no commit).
judges        prints the JSON list of judge commands in the contract's done_when string items (the proof
              phrase "proven by printing the output of `<cmd>`, which ends in PASS"), for a jq without regex.
              --items: one list per done_when item instead ([] for an item that is not a string).
hook-command  prints {"command": C, "pins": [{"path", "sha256"}], "unpinned": [CMD]} for arm-goal.sh. C, the
              Stop hook command, is P -I -c BOOT G <sha256 of G> stop ...; then any exit other than 0 or 2 (a
              missing interpreter or gate script, a crash) prints "JUDGE-GATE: judge_gate.py exited <r> (its
              interpreter or the script is missing or broken): restore it or re-arm the goal" and exits 2. BOOT
              reads G once and runs it only if its sha256 is the one pinned at arming (else it prints
              "JUDGE-GATE: G changed since arming; restore it or re-arm" and exits 2). C itself never holds the
              text "JUDGE-GATE" or "Run exactly" (Claude Code shows C in front of every block): both messages
              build "JUDGE-GATE" when they run. Every regular file a judge command names (a token, or the part
              after = in --x=y) is pinned too (--pin); "unpinned" lists the commands that name no such file.
              --mode gate-only puts --mode gate-only in C's stop args; without it C is as it always was.
stop          what the Stop hook runs, hook input JSON on stdin. A run of a judge is a run in the armed folder
              (--root). Per judge command, in order:
              record  the LAST main-thread (not isSidechain) assistant tool_use named Bash whose command is
                      exactly CMD, among rows with no top-level "cwd" or one whose realpath is --root's (a row
                      run from another folder is another program: skipped), with its tool_result. Fresh (its
                      output's first line starting "STATE " is "STATE <repo> <hex>" with hex == fingerprint of
                      repo now; no STATE line is fresh): it passes iff not is_error and its last non-empty line
                      starts "PASS"; not run again. A STATE line naming any folder but --root (realpath) is an
                      error (the judge is wrong), here and in the log and the gate's own runs.
                      (No finished run of a command: the record is read once more after 0.5 s.)
              log     else, this session's latest gate run of CMD that passed and was shown: passes while its
                      STATE line is still fresh; not run again.
              rerun   else the gate runs CMD itself via /bin/sh in --root (never the hook input's cwd), a
                      leading python3 or python replaced by this interpreter with -I, in its own process group,
                      killed after --timeout seconds (source "timeout"); passes iff exit 0 and last line starts
                      "PASS".
              allow (exit 0, prints nothing) when all pass and none by rerun; show (exit 2, stderr starts
              "JUDGE-GATE ran `CMD` itself" then its whole output, verbatim) when all pass and at least one
              by rerun; block (exit 2, stderr starts "JUDGE-GATE", one "Run exactly: CMD" line per failing
              command, never for a passing one) otherwise. Errors (no or unreadable transcript_path, an
              exception while deciding, the log unwritable) block too, naming every CMD. Two errors that
              running a judge cannot clear block with no "Run exactly": a pinned file that changed (restore
              it or re-arm) and a STATE line naming another folder (the judge is wrong: the user fixes it and
              re-arms; the agent must not edit the pinned judge). The show says how long its run counts: while
              the repo is as its STATE line records, or, with no STATE line, at every later stop of the
              session while its log entry stands.
              At call n >= --limit: a block, from a judge's verdict or from an error, lets the stop through
              instead (allow-ceiling: exit 0, nothing on stderr, stdout {"continue": false, "stopReason":
              "JUDGE-GATE: " CEILING, "systemMessage": the same with the stop count and what failed}); a show
              blocks only if this session has no earlier show, else the stop is allowed (logged "allow",
              source "rerun"). Input that is not JSON always blocks and is not logged; a gate file that
              changed since arming always blocks (BOOT). n = 1 + this session's earlier lines in --log; each
              call appends {n, decision, judges: [{command, source, pass, state}], session, time}.
              --mode gate-only (a session with no /goal checker, so nothing to show a run to): a would-be show is
              an allow (logged "allow", its judges keep source "rerun"), and every block message (a judge's FAIL
              or an error) ends with GATE_ONLY (L = --limit), after LAST_STOP when n == L-1.
              Writes only --log.
"""
import hashlib, json, os, re, shlex, signal, subprocess, sys, time

STATE = "STATE "
CEILING_LINE = "stopped at the ceiling, judge still FAIL: not done"
TAIL = 12                      # lines of a failing judge's output quoted in a block
# Runs first in the Stop hook: reads the gate's bytes once, checks them against the sha256 pinned at arming,
# then runs exactly those bytes. No single quote in it (the hook command quotes it in '...').
BOOT = ('import sys,os,hashlib;p,h=sys.argv[1],sys.argv[2];'
        'b=open(p,"rb").read() if os.path.isfile(p) and os.access(p,os.R_OK) else None;'
        '(b is not None and hashlib.sha256(b).hexdigest()==h) or '
        '(sys.stderr.write("JUDGE"+"-GATE: %s changed since arming; restore it or re-arm\\n"%p),sys.exit(2));'
        'sys.argv=[p]+sys.argv[3:];'
        'exec(compile(b,p,"exec"),{"__name__":"__main__","__file__":p,"__builtins__":__builtins__})')
# After the gate: exit 0 and 2 pass through as they are; any other exit (the interpreter or the gate script
# missing, a crash before the gate could report) is explained and turned into a block. Runs under /bin/sh.
AFTER = ("; r=$?; [ $r -eq 0 ] && exit 0; [ $r -eq 2 ] && exit 2; printf '%s-GATE: judge_gate.py exited %s (its "
         "interpreter or the script is missing or broken): restore it or re-arm the goal\\n' JUDGE \"$r\" >&2; exit 2")
# Claude Code shows the hook command in front of every block and show, so it must not hold the gate's own words:
# BOOT and AFTER build "JUDGE-GATE" when they run.
NOT_IN_COMMAND = ("JUDGE-GATE", "Run exactly")
JUDGE_RE = re.compile(r"proven by printing the output of `([^`]+)`,? (?:which ends|ending) in PASS")
# stop --mode gate-only: the end of every block message (L = the stop limit), after LAST_STOP at stop L-1.
GATE_ONLY = ("No goal checker runs in this session: this gate alone ends it, at the first stop where every judge passes, "
             "or at stop {L} of {L} even if a judge still fails. If a judge cannot pass, print a gap report in your reply "
             "to this message: the words gap report, then each failing judge's exact command as in its Run exactly line, "
             "and why it fails.")
LAST_STOP = "Your next stop is the last one (stop {L} of {L})."
gate_only_limit = None         # set by stop --mode gate-only


def git_out(repo, *args):
    r = subprocess.run(["git", "-C", repo] + list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL)
    if r.returncode != 0:
        raise RuntimeError("git %s failed in %s (exit %d)" % (args[0], repo, r.returncode))
    return r.stdout


def fingerprint(repo):
    head = git_out(repo, "rev-parse", "HEAD").strip()
    st = git_out(repo, "status", "--porcelain=v1", "--untracked-files=all", "--", ".", ":(exclude).goal")
    df = git_out(repo, "diff", "HEAD", "--binary", "--", ".", ":(exclude).goal")
    return hashlib.sha256(head + b"\n" + st + b"\n" + df).hexdigest()


def cmd_state(argv):
    if len(argv) != 1:
        sys.stderr.write("usage: judge_gate.py state <repo>\n")
        return 1
    repo = os.path.realpath(os.path.expanduser(argv[0]))
    try:
        hx = fingerprint(repo)
    except (OSError, RuntimeError) as e:
        sys.stderr.write("judge_gate.py state: %s\n" % e)
        return 1
    sys.stdout.write("%s%s %s\n" % (STATE, repo, hx))
    return 0


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def pairs(argv, multi=()):
    """--name value pairs (a value may start with "-"); names in multi collect a list."""
    o = {m: [] for m in multi}
    if len(argv) % 2:
        raise ValueError("options come in --name value pairs: %r" % argv)
    for i in range(0, len(argv), 2):
        k, v = argv[i], argv[i + 1]
        if not k.startswith("--"):
            raise ValueError("not an option: %r" % k)
        k = k[2:]
        if k in multi:
            o[k].append(v)
        else:
            o[k] = v
    return o


def posint(s, what):
    if not s.isdigit() or int(s) < 1:
        raise ValueError("%s must be a positive whole number, not %r" % (what, s))
    return int(s)


def pins_for(judges, root):
    """sha256 of every regular file a judge command names (a token, or the part after = in --x=y), and the
    commands that name no such file."""
    out, seen, unpinned = [], set(), []
    for cmd in judges:
        try:
            toks = shlex.split(cmd)
        except ValueError:
            toks = cmd.split()
        named = False
        for t in toks:
            for c in [t] + ([t.split("=", 1)[1]] if "=" in t else []):
                if not c:
                    continue
                f = os.path.abspath(os.path.join(root, os.path.expanduser(c)))
                if os.path.isfile(f):
                    named = True
                    if f not in seen:
                        seen.add(f)
                        out.append((sha256_file(f), f))
        if not named:
            unpinned.append(cmd)
    return out, unpinned


def cmd_hook_command(argv):
    """Print the Stop hook command for arm-goal.sh: the absolute interpreter with -I runs BOOT, which checks the
    gate's pinned sha256 and runs it as `stop`; every failure turns into exit 2 (a block)."""
    o = pairs(argv)
    py, gate, root, log = o["python"], o["gate"], o["root"], o["log"]
    limit, timeout = posint(o["limit"], "the stop limit"), posint(o["timeout"], "MG_GATE_TIMEOUT_S")
    judges = json.loads(o["judges-json"])
    if not os.path.isabs(py):
        raise ValueError("the interpreter must be an absolute path, not %r" % py)
    if not (isinstance(judges, list) and judges and all(isinstance(j, str) and j for j in judges)):
        raise ValueError("--judges-json must be a non-empty list of commands")
    parts = [py, "-I", "-c", BOOT, gate, sha256_file(gate), "stop", "--root", root, "--log", log,
             "--limit", str(limit), "--timeout", str(timeout)]
    if "mode" in o:
        if o["mode"] != "gate-only":
            raise ValueError("--mode must be gate-only, not %r" % o["mode"])
        parts += ["--mode", "gate-only"]
    for j in judges:
        parts += ["--judge", j]
    pins, unpinned = pins_for(judges, root)
    for sha, f in pins:
        parts += ["--pin", "%s=%s" % (sha, f)]
    cmd = " ".join(shlex.quote(x) for x in parts) + AFTER
    for s in NOT_IN_COMMAND:
        if s in cmd:
            raise ValueError("a judge command holds %r, which the gate's messages use" % s)
    sys.stdout.write(json.dumps({"command": cmd, "pins": [{"path": f, "sha256": sha} for sha, f in pins],
                                 "unpinned": unpinned}) + "\n")
    return 0


def cmd_judges(argv):
    """The judge commands of a contract, as arm-goal.sh's jq finds them (for a jq without regex support)."""
    items = argv[:1] == ["--items"]
    argv = argv[1:] if items else argv
    if len(argv) != 1:
        sys.stderr.write("usage: judge_gate.py judges [--items] <contract.json>\n")
        return 1
    with open(argv[0], "rb") as f:
        dw = json.loads(f.read().decode("utf-8")).get("done_when")
    per = [JUDGE_RE.findall(it) if isinstance(it, str) else [] for it in dw] if isinstance(dw, list) else []
    sys.stdout.write(json.dumps(per if items else [c for cs in per for c in cs]) + "\n")
    return 0


# ---- stop

def text_of(body):
    if isinstance(body, list):
        return "\n".join(str(b.get("text", "")) for b in body if isinstance(b, dict))
    return body if isinstance(body, str) else ("" if body is None else str(body))


def passed(out, is_error):
    lines = [l for l in out.strip().splitlines() if l.strip()]
    return not is_error and bool(lines) and lines[-1].strip().startswith("PASS")


def state_line(out):
    for l in out.splitlines():
        if l.strip().startswith(STATE):
            return l.strip()
    return None


def parse_state(line):
    """(repo, hex) of a well-formed STATE line, else None."""
    rest = line[len(STATE):].rsplit(" ", 1)
    if len(rest) != 2 or not rest[0] or not re.fullmatch(r"[0-9a-f]{64}", rest[1]):
        return None
    return rest[0], rest[1]


def check_folder(line, root):
    """A well-formed STATE line must name the armed folder: any other folder is an error, not stale or fresh."""
    ps = parse_state(line) if line is not None else None
    if ps and os.path.realpath(ps[0]) != os.path.realpath(root):
        raise FolderError("the judge's STATE line names %s, not the folder that holds .goal/ (%s)" % (ps[0], root))


def fresh(line, root):
    """No STATE line: fresh. Else fresh iff the armed folder it names still has that fingerprint."""
    if line is None:
        return True
    check_folder(line, root)
    ps = parse_state(line)
    if ps is None:
        return False
    try:
        return fingerprint(ps[0]) == ps[1]
    except (OSError, RuntimeError):
        return False


def read_rows(path):
    rows = []
    with open(path, "rb") as f:
        for raw in f:
            try:
                r = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            if isinstance(r, dict) and not r.get("isSidechain"):
                rows.append(r)
    return rows


def blocks(r, kind):
    m = r.get("message")
    c = m.get("content") if isinstance(m, dict) else None
    return [b for b in c if isinstance(b, dict) and b.get("type") == kind] if isinstance(c, list) else []


def same_folder(r, root):
    """A row with no top-level cwd counts as run in root; one with a cwd counts only if it is root."""
    cwd = r.get("cwd")
    return not isinstance(cwd, str) or not cwd or os.path.realpath(cwd) == os.path.realpath(root)


def record(rows, cmd, root):
    """(output, is_error) of the last main-thread Bash tool_use whose command is exactly cmd and that ran in
    root, or None when there is none or it has no tool_result yet. Only type "assistant" rows hold a run:
    Claude Code also writes rows (api-request-blob) that repeat a tool_use after its result."""
    last = None
    for k, r in enumerate(rows):
        if r.get("type") == "assistant" and same_folder(r, root):
            for b in blocks(r, "tool_use"):
                inp = b.get("input")
                if b.get("name") == "Bash" and isinstance(inp, dict) and inp.get("command") == cmd:
                    last = (k, b.get("id"))
    if last is None:
        return None
    for r in rows[last[0] + 1:]:
        if r.get("type") == "user":
            for b in blocks(r, "tool_result"):
                if b.get("tool_use_id") == last[1]:
                    return text_of(b.get("content")), bool(b.get("is_error"))
    return None


def read_log(path):
    try:
        f = open(path, "rb")
    except FileNotFoundError:
        return []
    out = []
    with f:
        for raw in f:
            try:
                r = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            if isinstance(r, dict):
                out.append(r)
    return out


def from_log(lines, cmd):
    """The STATE line of this session's latest gate run of cmd that passed and was shown (or "" when none)."""
    found = ""
    for l in lines:
        if l.get("decision") == "show":
            for j in l.get("judges") or []:
                if isinstance(j, dict) and j.get("command") == cmd and j.get("source") == "rerun" and j.get("pass"):
                    found = j.get("state")
    return found


def rerun(cmd, cwd, timeout):
    """Run cmd as the gate: /bin/sh in cwd (the armed folder), a leading python3/python made this interpreter
    with -I, its own process group, killed at the timeout. Returns (output, exit code or None on timeout)."""
    exe = sys.executable
    if not exe or not os.path.isabs(exe):
        raise RuntimeError("the gate's interpreter has no absolute path (%r)" % exe)
    m = re.match(r"(\s*)(python3|python)(?=\s|$)", cmd)
    run = m.group(1) + shlex.quote(exe) + " -I" + cmd[m.end(2):] if m else cmd
    p = subprocess.Popen(["/bin/sh", "-c", run], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            out, _ = p.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            out = b""
        rc = None
    return out.decode("utf-8", "replace"), rc


def tail(out):
    lines = [l.rstrip() for l in out.strip().splitlines()][-TAIL:]
    return ["  | " + (l if len(l) <= 300 else l[:300] + "...") for l in lines]


def run_exactly(judges):
    return ["Run exactly: " + c for c in judges]


def block_end(n=None):
    """What a block message ends with: nothing in /goal mode; in gate-only a last line with GATE_ONLY."""
    if gate_only_limit is None:
        return ""
    last = LAST_STOP.format(L=gate_only_limit) + " " if n is not None and n == gate_only_limit - 1 else ""
    return "\n" + last + GATE_ONLY.format(L=gate_only_limit)


def ceiling(n, limit, what):
    sys.stdout.write(json.dumps({
        "continue": False, "stopReason": "JUDGE-GATE: " + CEILING_LINE,
        "systemMessage": "JUDGE-GATE: %s (stop %d of %d; %s)" % (CEILING_LINE, n, limit, what)}) + "\n")
    return 0


def error_exit(reason, judges, logp, n, limit, session, advice=None):
    """An error once the input parsed: block below the limit, allow-ceiling at it; logged (best effort)."""
    decision = "allow-ceiling" if n >= limit else "block"
    try:
        append_log(logp, n, decision, [dict(command=c, source="error", state=None, **{"pass": False})
                                       for c in judges], session)
    except OSError:
        pass
    if decision == "allow-ceiling":
        return ceiling(n, limit, "error: %s; not settled: %s" % (reason, ", ".join(judges)))
    if advice:                       # an error running a judge cannot clear: no "Run exactly"
        sys.stderr.write("JUDGE-GATE error: %s. %s%s\n" % (reason, advice, block_end(n)))
        return 2
    return error_block(reason, judges, n)


def error_block(reason, judges, n=None):
    sys.stderr.write("\n".join(["JUDGE-GATE error: %s. This stop is blocked (the gate fails closed). Run each "
                                "command below exactly as written, by itself, with the Bash tool:" % reason]
                               + run_exactly(judges)) + block_end(n) + "\n")
    return 2


def append_log(path, n, decision, results, session):
    line = {"n": n, "decision": decision,
            "judges": [{"command": r["command"], "source": r["source"], "pass": r["pass"], "state": r["state"]}
                       for r in results],
            "session": session, "time": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with open(path, "a") as f:
        f.write(json.dumps(line) + "\n")


def judge(cmd, rows, logged, root, timeout):
    """Settle one judge command: record, else log, else rerun (in root)."""
    rec = record(rows, cmd, root)
    if rec is not None:
        out, is_error = rec
        st = state_line(out)
        if fresh(st, root):
            ok = passed(out, is_error)
            why = "" if ok else "your last run of it in this session failed (%s)" % (
                "it exited non-zero" if is_error else "its last line does not start with PASS")
            return dict(command=cmd, source="record", pass_=ok, state=st, out=out, why=why)
    st = from_log(logged, cmd)
    if st != "" and fresh(st, root):
        return dict(command=cmd, source="log", pass_=True, state=st, out="", why="")
    seen = "your last run of it is stale (the repo changed since)" if rec is not None else \
        "this session holds no finished run of it"
    out, rc = rerun(cmd, root, timeout)
    check_folder(state_line(out), root)
    if rc is None:
        return dict(command=cmd, source="timeout", pass_=False, state=state_line(out), out=out,
                    why="%s, so the gate ran it itself, and it did not finish within %d s (MG_GATE_TIMEOUT_S); "
                        "it was killed" % (seen, timeout))
    ok = rc == 0 and passed(out, False)
    return dict(command=cmd, source="rerun", pass_=ok, state=state_line(out), out=out, seen=seen,
                why="" if ok else "%s, so the gate ran it itself: exit %d" % (seen, rc))


def cmd_stop(argv):
    global gate_only_limit
    o = pairs(argv, multi=("judge", "pin"))
    root, logp, judges = o["root"], o["log"], o["judge"]
    limit, timeout = posint(o["limit"], "--limit"), posint(o["timeout"], "--timeout")
    if o.get("mode", "gate-only") != "gate-only":
        raise ValueError("--mode must be gate-only, not %r" % o["mode"])
    gate_only = "mode" in o
    if gate_only:
        gate_only_limit = limit
    if not judges:
        raise ValueError("no --judge command")
    try:
        hin = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if not isinstance(hin, dict):
            raise ValueError
    except ValueError:
        return error_block("the Stop hook input is not JSON", judges)        # no session to count: not logged
    session = hin.get("session_id")
    n = 1
    try:
        logged = [l for l in read_log(logp) if l.get("session") == session]
        n += len(logged)
        changed = []
        for sha, path in (p.split("=", 1) for p in o["pin"]):
            try:
                now = sha256_file(path)
            except OSError:
                now = "missing"
            if now != sha:
                changed.append("%s (sha256 now %s, armed %s)" % (path, now[:12], sha[:12]))
        if changed:
            raise PinError("%s changed since arming; restore it or re-arm" % "; ".join(changed))
        tp = hin.get("transcript_path")
        if not isinstance(tp, str) or not tp:
            raise RuntimeError("the Stop hook input names no transcript_path")
        try:
            rows = read_rows(tp)
        except OSError as e:
            raise RuntimeError("the session record %s cannot be read (%s)" % (tp, e.strerror or e))
        if any(record(rows, c, root) is None for c in judges):
            time.sleep(0.5)                  # a tool_result just written may not be on disk yet: read once more
            rows = read_rows(tp)
        results = [judge(c, rows, logged, root, timeout) for c in judges]
        for r in results:
            r["pass"] = r.pop("pass_")
    except Exception as e:
        reason = str(e) if isinstance(e, GateError) else "%s: %s" % (type(e).__name__, e)
        return error_exit(reason, judges, logp, n, limit, session, advice=getattr(e, "advice", None))

    failing = [r for r in results if not r["pass"]]
    if not failing:
        shown = [r for r in results if r["source"] == "rerun"]
        decision = "show" if shown else "allow"
        # At the limit a show blocks once per session: a judge whose own run changes the repo is never fresh.
        if shown and n >= limit and any(l.get("decision") == "show" for l in logged):
            decision = "allow"
        if gate_only:                        # no /goal checker to show a run to
            decision = "allow"
    else:
        decision = "allow-ceiling" if n >= limit else "block"
    try:
        append_log(logp, n, decision, results, session)
    except OSError as e:
        return error_exit("the gate log %s cannot be written (%s)" % (logp, e.strerror or e), judges, logp, n,
                          limit, session)
    if decision == "allow":
        return 0
    if decision == "show":
        msg = []
        for r in shown:
            lasts = ("later stops are allowed from this run, without running it again, while the repository is "
                     "as its STATE line records" if r["state"] else "it prints no STATE line, so later stops in "
                     "this session are allowed from this run whatever changes, while its log entry stands")
            msg.append("JUDGE-GATE ran `%s` itself, because %s; exit code 0. This stop is blocked once so /goal "
                       "sees the output; %s. Its whole output:" % (r["command"], r["seen"], lasts))
            msg.extend(r["out"].rstrip("\n").splitlines())
        sys.stderr.write("\n".join(msg) + "\n")
        return 2
    if decision == "allow-ceiling":
        return ceiling(n, limit, "failing: " + ", ".join(r["command"] for r in failing))
    msg = ["JUDGE-GATE blocked this stop: %d of %d judge command(s) have no fresh passing run. Run each command "
           "below exactly as written, by itself, with the Bash tool, and fix what it reports until its last line "
           "starts with PASS (stop %d of %d)." % (len(failing), len(results), n, limit)]
    for r in failing:
        msg.append("Run exactly: " + r["command"])
        msg.append("  why: " + r["why"] + (", its last lines:" if r["out"].strip() else ", no output."))
        msg.extend(tail(r["out"]))
    sys.stderr.write("\n".join(msg) + block_end(n) + "\n")
    return 2


class GateError(Exception):
    """An error whose message is meant for the agent as it is."""


class PinError(GateError):
    advice = ("The gate pins every file a judge command names, so no judge run counts until the file is restored or "
              "the goal is re-armed with arm-goal.sh; running a judge again cannot clear this. If the change is your "
              "own work, do not undo it: say in your reply which file changed, so the user can re-arm.")


class FolderError(GateError):
    advice = ("Running the judge again cannot help: the judge itself is wrong (its STATE line must name the folder "
              "that holds .goal/), and the user must fix it and re-arm. Do not edit the judge yourself (it is "
              "pinned): say in your reply that its STATE line names the wrong folder.")


def main(argv):
    if argv and argv[0] == "state":
        return cmd_state(argv[1:])
    if argv and argv[0] == "stop":
        try:
            return cmd_stop(argv[1:])
        except Exception as e:
            sys.stderr.write("JUDGE-GATE error: %s: %s. This stop is blocked (the gate fails closed).%s\n"
                             % (type(e).__name__, e, block_end()))
            return 2
    if argv and argv[0] == "judges":
        try:
            return cmd_judges(argv[1:])
        except (OSError, ValueError, AttributeError, TypeError) as e:
            sys.stderr.write("judge_gate.py judges: %s: %s\n" % (type(e).__name__, e))
            return 1
    if argv and argv[0] == "hook-command":
        try:
            return cmd_hook_command(argv[1:])
        except (OSError, ValueError, KeyError) as e:
            sys.stderr.write("judge_gate.py hook-command: %s: %s\n" % (type(e).__name__, e))
            return 1
    sys.stderr.write(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
