#!/usr/bin/env python3
r"""make-goal's watchdog for a session that runs without the /goal loop (gate-only, timebox). Stdlib only;
runs under python3 -I (it imports nothing of its own).
usage: watchdog.py <slug> --pane <tmux pane id> [--started] [--socket NAME] [--idle S] [--poll S] [--close-wait S]

Run from the folder that holds .goal/<slug>.json, beside the Claude Code session in tmux pane --pane
(launch-tmux.sh starts it in a window named watchdog). --socket NAME talks to `tmux -L NAME`.
Defaults: --idle MG_WATCHDOG_IDLE_S or 300, --poll 5, --close-wait 600 (seconds).

Every --poll s it reads the pane (capture-pane) and logs each event to .goal/<slug>.watchdog.log, and prints
it: one line "<UTC time YYYY-MM-DDTHH:MM:SS+00:00> <KIND> <text>", KIND one of START NUDGE CLOSE SKIP QUIET.
Screen: the input box is a "❯" line with a rule line (────) right above it and another below. Busy: the pane
shows "esc to interrupt". Started: busy seen once, or --started (the caller saw the session working: launch-tmux.sh
starts the watchdog only then, and a first turn can end before the first poll); nothing is typed before that. Idle: not busy on every poll
for --idle s in a row, the input box visible, and no dialog. Dialog (never type): a numbered menu line
(^\s*❯?\s*\d+\.\s), "Do you want", "trust this folder" or "esc to cancel" (any case). While the input box is
visible, busy and dialog signs are read from the box down only (a dialog takes the box's place; this keeps
a numbered list in Claude's last reply from reading as a menu); without the box, from the whole screen.
On every poll that is not busy, and before each send, #{pane_current_command} must not be a shell (bash sh
zsh dash fish): a shell (Claude Code has exited; launch-tmux.sh keeps the pane open) or a gone pane ->
QUIET, exit. A pane in a tmux mode (copy or view mode, #{pane_in_mode}) gets `send-keys -X cancel` before typing.
Typing is two-phase: the first word alone (send-keys -l), read the pane again, the input line must start with
it; then the rest, a 0.5 s pause, Enter. Not confirmed (a draft on the input line?): BSpace once per key typed
(never C-u, which would also wipe the draft), SKIP, try on a later poll.
One watchdog per slug: it holds an exclusive lock on .goal/<slug>.watchdog.lock (holding its pid) from before START.
timebox (the contract has a "timebox" object): before the deadline, at most one NUDGE per idle stretch (a
stretch ends when busy is seen), and none in its last minute. At or after the deadline exactly one CLOSE,
typed at the first poll that is not busy after a poll that was not busy either, with the input box visible,
or once --close-wait s have passed since the deadline, busy or not (never into a dialog; never before Started:
if busy was never seen by then, QUIET, exit). Then QUIET, exit.
gate-only (no "timebox"): reads .goal/<slug>.gate.jsonl rows whose "time" is at or after START. When the
latest such row's decision is allow or allow-ceiling: QUIET, exit. Else at most one NUDGE per idle stretch.
Times are read on any Python 3: a deadline in ...Z, +HH:MM or +HHMM form (no offset = UTC), and the gate's
+0000 (no offset = this machine's local time).
Exit codes: 0 ended (QUIET logged) · 1 usage, no tmux, an unreadable contract or deadline, or another watchdog
            runs for this slug (nothing logged)
            · 3 stopped by a signal (QUIET logged)
"""
import argparse, datetime as dt, errno, fcntl, json, os, re, shutil, signal, subprocess, sys, time

UTC = dt.timezone.utc
SHELLS = {"bash", "sh", "zsh", "dash", "fish"}
MENU = re.compile(r"^\s*❯?\s*\d+\.\s")
DIALOG_WORDS = ("do you want", "trust this folder", "esc to cancel")
TIME_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?$", re.I)
TMUX, PANE, LOGP = ["tmux"], "", ""
last_skip = None


def now():
    return dt.datetime.now(UTC).replace(microsecond=0)


def zulu(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(s, local=False):
    """A timezone-aware datetime, or None. No offset: UTC, or local time when local is set."""
    m = TIME_RE.match(str(s or "").strip())
    if not m:
        return None
    day, clock, frac, tz = m.groups()
    try:
        t = dt.datetime.strptime(day + "T" + clock, "%Y-%m-%dT%H:%M:%S")
        if frac:
            t = t.replace(microsecond=int((frac[1:] + "000000")[:6]))
        if not tz:
            return t.astimezone() if local else t.replace(tzinfo=UTC)
        if tz.upper() == "Z":
            return t.replace(tzinfo=UTC)
        off = dt.timedelta(hours=int(tz[1:3]), minutes=int(tz[-2:]))
        return t.replace(tzinfo=dt.timezone(off if tz[0] == "+" else -off))
    except ValueError:                           # month 13, offset +25:00 ...
        return None


def one_line(s):
    return " ".join(str(s).split())


def log(kind, text):
    global last_skip
    t = now()
    line = "%s %s %s" % (t.isoformat(), kind, one_line(text))
    with open(LOGP, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)
    last_skip = None
    return t


def skip(why):
    global last_skip
    if why != last_skip:                         # a repeated reason is logged once
        log("SKIP", why)
        last_skip = why


def quiet(why, code=0):
    log("QUIET", why)
    sys.exit(code)


def tmux(*args):
    try:
        r = subprocess.run(TMUX + list(args), capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def is_rule(line):
    s = line.strip()
    return s.startswith("─") and s.count("─") >= 10


class Screen:
    def __init__(self, text):
        lines = text.split("\n")
        self.box = self.input = None
        for i in range(len(lines) - 1, 0, -1):             # the lowest "❯" line with rules above and below
            if re.match(r"\s*❯", lines[i]) and is_rule(lines[i - 1]) and any(is_rule(l) for l in lines[i + 1:i + 12]):
                self.box, self.input = i - 1, re.sub(r"^\s*❯\s?", "", lines[i])
                break
        zone = lines[self.box:] if self.box is not None else lines
        low = "\n".join(zone).lower()
        self.busy = "esc to interrupt" in low
        self.dialog = any(MENU.match(l) for l in zone) or any(w in low for w in DIALOG_WORDS)


def check_command():
    """QUIET, exit when the pane is gone (display -t on a missing pane id prints "" and exits 0, so list them all)
    or runs a shell in front. Else True when the pane is in a tmux mode (copy or view mode: keys go to that mode)."""
    rows = (tmux("list-panes", "-a", "-F", "#{pane_id} #{pane_in_mode} #{pane_current_command}") or "").splitlines()
    row = next((r.split(" ", 2) for r in rows if r.split(" ", 1)[0] == PANE), None)
    if row is None:
        quiet("pane %s is gone; nothing more to watch" % PANE)
    in_mode, cmd = row[1:2] == ["1"], (row[2:] or [""])[0]
    name = os.path.basename(cmd.strip()).lstrip("-")
    if name in SHELLS:
        quiet("pane %s runs %s in front, not Claude Code (it has exited, or runs without job control); nothing typed"
              % (PANE, name))
    return in_mode


def look():
    """The pane's Screen; None for one failed read. A gone pane: QUIET, exit."""
    text = tmux("capture-pane", "-p", "-t", PANE)
    if text is None:
        check_command()
        return None
    return Screen(text)


def send(message):
    """Type one message, two-phase. True when it was entered."""
    prefix, rest = message.split(" ", 1)
    if check_command():                          # copy or view mode (someone scrolled back): leave it first
        tmux("send-keys", "-t", PANE, "-X", "cancel")
        time.sleep(0.2)
        if check_command():
            skip("pane %s stays in a tmux mode after send-keys -X cancel; nothing typed" % PANE)
            return False
    s = look()
    if s is None:
        return False
    if s.dialog:
        skip("a dialog is on screen; nothing typed")
        return False
    if s.box is None:
        skip("the input box is not visible; nothing typed")
        return False
    tmux("send-keys", "-t", PANE, "-l", prefix)
    for _ in range(8):
        time.sleep(0.25)
        s = look()
        if s and s.box is not None and not s.dialog and s.input.lstrip().startswith(prefix):
            tmux("send-keys", "-t", PANE, "-l", " " + rest)
            time.sleep(0.5)
            tmux("send-keys", "-t", PANE, "Enter")
            return True
    tmux("send-keys", "-t", PANE, "-N", str(len(prefix)), "BSpace")   # only what was typed: a draft stays
    skip("%s did not appear at the start of the input line (a draft there?); erased the %d keys typed, will try again"
         % (prefix, len(prefix)))
    return False


def gate_latest(path, start):
    """The last row of the gate log whose time is at or after start, or None."""
    latest = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            rows = f.read().splitlines()
    except OSError:
        return None
    for line in rows:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        t = parse_time(r.get("time"), local=True) if isinstance(r, dict) else None
        if t and t >= start:
            latest = r
    return latest


def main():
    global TMUX, PANE, LOGP

    class Parser(argparse.ArgumentParser):
        def error(self, message):
            self.print_usage(sys.stderr)
            print("watchdog.py: " + message, file=sys.stderr)
            sys.exit(1)

    p = Parser(prog="watchdog.py")
    p.add_argument("slug")
    p.add_argument("--pane", required=True)
    p.add_argument("--started", action="store_true")
    p.add_argument("--socket")
    p.add_argument("--idle", type=float, default=None)
    p.add_argument("--poll", type=float, default=5.0)
    p.add_argument("--close-wait", type=float, default=600.0)
    a = p.parse_args()
    if a.idle is None:
        try:
            a.idle = float(os.environ.get("MG_WATCHDOG_IDLE_S") or 300)
        except ValueError:
            p.error("MG_WATCHDOG_IDLE_S is not a number")
    if min(a.idle, a.poll, a.close_wait) < 0 or a.poll <= 0:
        p.error("--idle, --poll and --close-wait take seconds (--poll above 0)")
    if not shutil.which("tmux"):
        p.error("tmux not found on PATH")
    path = os.path.join(".goal", a.slug + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            contract = json.load(f)
    except (OSError, ValueError) as e:
        p.error("cannot read %s in %s (%s)" % (path, os.getcwd(), e))
    box = contract.get("timebox") if isinstance(contract, dict) else None
    lock = os.path.join(".goal", a.slug + ".watchdog.lock")
    try:                                         # held until exit; never truncated before it is ours
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES):
            print("watchdog.py: another watchdog runs for %s (it holds %s); not starting a second" % (a.slug, lock),
                  file=sys.stderr)
            sys.exit(1)
        p.error("cannot lock %s (%s)" % (lock, e))
    os.ftruncate(fd, 0)
    os.write(fd, b"%d\n" % os.getpid())
    TMUX = ["tmux", "-L", a.socket] if a.socket else ["tmux"]
    PANE, LOGP = a.pane, os.path.join(".goal", a.slug + ".watchdog.log")
    where = "pane %s%s, idle %g s, poll %g s" % (PANE, " (tmux -L %s)" % a.socket if a.socket else "", a.idle, a.poll)
    if isinstance(box, dict):
        deadline = parse_time(box.get("deadline"))
        if deadline is None:
            p.error("%s: timebox.deadline %r is not a time like 2026-12-19T21:00:00Z" % (path, box.get("deadline")))
        dl, tb, deliv = (one_line(box.get(k, "")) for k in ("deadline", "target_by", "deliverable"))
        start = log("START", "timebox watchdog for %s on %s; deadline %s (target_by %s, deliverable %s), close-wait %g s"
                    % (path, where, dl, tb, deliv, a.close_wait))
    else:
        deadline, gate = None, os.path.join(".goal", a.slug + ".gate.jsonl")
        start = log("START", "gate-only watchdog for %s on %s; reads %s rows from now on" % (path, where, gate))
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, lambda n, _f: quiet("stopped by %s" % signal.Signals(n).name, 3))

    started, nudged, prev_busy, quiet_since = a.started, False, True, None
    while True:
        s = look()
        if s is not None:
            if s.busy:
                started, nudged, quiet_since = True, False, None
            else:
                check_command()
                if started and quiet_since is None:
                    quiet_since = time.monotonic()
            idle = (quiet_since is not None and time.monotonic() - quiet_since >= a.idle
                    and s.box is not None and not s.dialog)
            t = now()
            if deadline is None:
                row = gate_latest(gate, start)
                if row and row.get("decision") in ("allow", "allow-ceiling"):
                    quiet("the gate let the session end (%s at stop %s, %s); exiting"
                          % (row.get("decision"), row.get("n"), row.get("time")))
                if idle and not nudged:
                    msg = ("GATE-WATCHDOG %s: the session is idle, but the Stop-hook gate has not let it end. Continue toward "
                           "done_when in .goal/%s.json, and end your turn when every judge passes." % (zulu(t), a.slug))
                    if send(msg):
                        nudged = True
                        log("NUDGE", msg)
            elif t < deadline:
                left = int((deadline - t).total_seconds() // 60)
                if idle and not nudged and left >= 1:
                    msg = ("TIMEBOX-WATCHDOG %s: %d min left until the deadline %s (target_by %s). You are idle: keep improving "
                           "%s toward your own target, and end your turn when nothing is in flight." % (zulu(t), left, dl, tb, deliv))
                    if send(msg):
                        nudged = True
                        log("NUDGE", msg)
            else:
                forced = (t - deadline).total_seconds() >= a.close_wait
                if not started and forced:
                    quiet("the session never showed it was working, and close-wait has passed since the deadline; nothing typed")
                if started and (forced or (not s.busy and not prev_busy and s.box is not None and not s.dialog)):
                    msg = ("TIMEBOX-WATCHDOG %s: the deadline %s has passed. Stop new work, leave %s in its best state, run your "
                           "sealed test once more, then write your closing (what you delivered, the sealed test's result, "
                           "what is left) and end your turn." % (zulu(t), dl, deliv))
                    if send(msg):
                        log("CLOSE", msg)
                        quiet("closing message sent%s; exiting" % (" after close-wait (the session was busy)" if s.busy else ""))
            prev_busy = s.busy
        time.sleep(a.poll)


if __name__ == "__main__":
    main()
