#!/usr/bin/env python3
r"""make-goal's watchdog for a session that runs without the /goal loop (gate-only, timebox). Stdlib only;
runs under python3 -I (it imports nothing of its own).
usage: watchdog.py <folder>/.goal/<slug> [--timebox JSON]             a hook with asyncRewake (arm-goal.sh wires it)
       watchdog.py <folder>/.goal/<slug> --record                     a plain hook: record the event, nothing else

It never reads or types on the screen, so how the session looks (its width, an open menu, the transcript view, a
draft in the input box, a new Claude Code release) cannot hide the session from it. Claude Code's own hooks tell it
when a turn starts and ends, and a hook wakes the session.

Sensing. Each call appends its hook event to .goal/<slug>.turns.jsonl. UserPromptSubmit opens a turn: Claude Code
fires it for typed prompts and also for background-task notices, peer messages and this watchdog's own wakes. Stop,
StopFailure (an API error) and Interrupt (Esc) close it; so does SessionStart, except after a compaction.
Waking. On SessionStart, UserPromptSubmit and Stop up to three calls per Claude Code process stay on, the watcher and
two standbys (each holds its byte of .goal/<slug>.watchdog.lock, or of a file in the temp folder where .goal is on a file
system without locks; the others exit 0 at once). The watcher wakes the session by writing one message to stderr and
exiting 2, which asyncRewake hands to Claude. A standby then takes over, so a lost wake is noticed and sent again,
and the next hook events start new standbys. In a timebox the last process never repeats a nudge: it stays for the CLOSE. While a
turn runs or a menu is open, Claude Code itself holds the message and delivers it as soon as it can.

When it sends. No doubt lasts forever: a signal that goes missing costs one late or extra message, never silence.
  idle      no turn is open, and MG_WATCHDOG_IDLE_S have passed since the last sign of work: the later of the last event and
            the newest assistant or user entry in the session's transcript (another Stop hook may have blocked the
            stop, so that work went on). An unreadable transcript counts as no sign.
  stale     a turn is open, but there has been no sign of work for MG_WATCHDOG_STALE_S (its end was missed?).
  stopped   the user pressed Esc: Claude Code then tells the agent not to go on with the stopped work until the user
            writes, so a nudge comes only each MG_WATCHDOG_STALE_S, until a prompt that is not an automatic one.
  NUDGE     timebox, before the deadline's last minute; or gate-only, until the gate allows the stop: once per idle
            stretch, and again each MG_WATCHDOG_STALE_S while nothing answers.
  CLOSE     timebox, at the deadline: as soon as no turn is open, or once MG_WATCHDOG_CLOSE_WAIT_S have passed.
            Delivered means a turn that opened with it ended, and not by an API error: until then it is sent again,
            MG_WATCHDOG_IDLE_S after such an error and otherwise after MG_WATCHDOG_STALE_S. Then QUIET, also for
            the same session started again later.
Nothing is sent before the session's first turn (a resumed or forked session has had one). gate-only ends (QUIET) when
this session's last row in .goal/<slug>.gate.jsonl is allow or allow-ceiling; after a block row, a transcript entry
newer than it means the turn went on.

Seconds, from the session's environment: MG_WATCHDOG_IDLE_S (300), MG_WATCHDOG_STALE_S (3600),
MG_WATCHDOG_CLOSE_WAIT_S (600). A value that is not a number above 0 is ignored.
.goal/<slug>.watchdog.log has one line per event: "<UTC time YYYY-MM-DDTHH:MM:SS+00:00> <KIND> <text>", KIND one of
START NUDGE CLOSE QUIET, and the text opens with "claude <pid>/<start time>:", the Claude Code process it is about. The
log is read back, so each watcher goes on where the last one stopped.
Exit codes: 0 recorded, or nothing (more) to watch · 1 usage · 2 a message for Claude is on stderr
"""
import argparse, datetime as dt, errno, fcntl, hashlib, json, os, re, select, subprocess, sys, tempfile, time

UTC = dt.timezone.utc
TIME_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?$", re.I)
STAMP_RE = re.compile(r"(?:TIMEBOX|GATE)-WATCHDOG \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
CLOSERS = ("Stop", "StopFailure", "Interrupt")
AUTOMATIC = ("<task-notification", "<cross-session-message")     # how prompts nobody typed begin


def now():
    return dt.datetime.now(UTC)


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


def seconds(name, default):
    try:
        v = float(os.environ.get(name) or default)
    except ValueError:
        return default
    return v if 0 < v < float("inf") else default


def process_key(pid):
    """The Claude Code process, told apart from a later one with the same pid by its start time."""
    try:
        with open("/proc/%d/stat" % pid, encoding="utf-8", errors="replace") as f:
            return "%d/%s" % (pid, f.read().rsplit(")", 1)[1].split()[19])
    except (OSError, IndexError):
        try:
            r = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=10)
            return "%d/%s" % (pid, "-".join(r.stdout.split()))
        except (OSError, subprocess.TimeoutExpired):
            return "%d/" % pid


def append(path, line):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, (line + "\n").encode("utf-8"))              # one write: lines of parallel hooks never mix
    finally:
        os.close(fd)


def orphaned(parent):
    """Claude Code has exited: another parent, or nobody reads our stderr (it exited before we looked up our parent)."""
    p = select.poll()
    p.register(2, select.POLLOUT)                # a hang-up or an error is reported whatever we ask for
    return os.getppid() != parent or any(e & (select.POLLHUP | select.POLLERR) for _, e in p.poll(0))


def take(fd, byte):
    try:
        fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, byte)
        return True
    except OSError as e:
        if e.errno in (errno.EAGAIN, errno.EACCES):
            return False                         # another process holds it
        raise                                    # a file system without locks


def lock_file(base, byte):
    """An open file whose bytes can be locked: beside the contract, else in this machine's temp folder."""
    name = "make-goal-%d-%s.lock" % (os.getuid(), hashlib.sha256(base.encode()).hexdigest()[:16])
    for path in (base + ".watchdog.lock", os.path.join(tempfile.gettempdir(), name)):
        try:
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        except OSError:
            continue
        try:
            if take(fd, byte):                                     # only a probe
                fcntl.lockf(fd, fcntl.LOCK_UN, 1, byte)
            return fd
        except OSError:
            os.close(fd)
    raise SystemExit("watchdog.py: no file can be locked beside %s or in %s" % (base, tempfile.gettempdir()))


def rows(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def transcript_time(path, tail=2_000_000):
    """The time of the newest assistant or user entry of the main conversation in the transcript's tail, or None."""
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - tail))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError, ValueError):
        return None
    for line in reversed(lines):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("type") in ("assistant", "user") and not r.get("isSidechain"):
            t = parse_time(r.get("timestamp"))
            if t:
                return t
    return None


class Session:
    """What the hook events say about one Claude Code process: is a turn open, since when, and which messages arrived."""
    def __init__(self, path, key):
        self.since = self.failed = self.transcript = None
        self.open = self.started = self.stopped = False
        self.ids, answered, opened = set(), {}, {}          # answered: stamp -> session; opened: process -> stamps
        for r in rows(path):
            t, ev, who = parse_time(r.get("time")), r.get("event"), r.get("claude")
            if t is None:
                continue
            # Any process: a message is answered when the turn it opened ends, unless an API error ended it.
            if ev == "UserPromptSubmit":
                opened[who] = opened.get(who, []) + (r.get("stamps") or [])
            elif ev in CLOSERS:
                stamps = opened.pop(who, [])
                if ev != "StopFailure":
                    answered.update((st, r.get("session")) for st in stamps)
            if who != key:
                continue
            self.ids.add(r.get("session"))
            self.transcript = r.get("transcript") or self.transcript
            if ev == "UserPromptSubmit":
                self.open, self.started, self.since = True, True, t
                self.stopped = self.stopped and bool(r.get("automatic"))
            elif ev in CLOSERS:
                self.open, self.started, self.since = False, True, t
                self.stopped = self.stopped or (ev == "Interrupt" and r.get("source") == "user")
                self.failed = t if ev == "StopFailure" else self.failed
            elif ev == "SessionStart" and r.get("source") != "compact":
                self.open, self.stopped, self.since = False, False, t
                self.started = self.started or r.get("source") in ("resume", "fork")
        self.answered = {st for st, session in answered.items() if session in self.ids}
        self.opened = set(opened.get(key, []))


class Log:
    """.goal/<slug>.watchdog.log: written here, and read back for what earlier watchers of this process did."""
    def __init__(self, path, key):
        self.path, self.key = path, key

    def add(self, kind, text):
        append(self.path, "%s %s claude %s: %s" % (now().replace(microsecond=0).isoformat(), kind, self.key, " ".join(text.split())))

    def lines(self):
        """[(time, kind, text, whether it is about this process)]"""
        try:
            with open(self.path, encoding="utf-8", errors="replace") as f:
                parts = [l.split(" ", 2) for l in f.read().splitlines()]
        except OSError:
            return []
        out = [(parse_time(l[0]), l[1], l[2], l[2].startswith("claude %s: " % self.key)) for l in parts if len(l) == 3]
        return [l for l in out if l[0]]


def gate_latest(path, ids):
    """(time, row) of the last row of the gate log from one of these sessions, or (None, {})."""
    for r in reversed(rows(path)):
        t = parse_time(r.get("time"), local=True)
        if t and r.get("session") in ids:
            return t, r
    return None, {}


def watch(base, box, key, parent, last_one):
    """The watcher's loop; its return value is the exit code. last_one(): no standby would take over."""
    idle_s, stale_s = seconds("MG_WATCHDOG_IDLE_S", 300.0), seconds("MG_WATCHDOG_STALE_S", 3600.0)
    close_wait = seconds("MG_WATCHDOG_CLOSE_WAIT_S", 600.0)
    poll = min(5.0, idle_s / 4)
    slug, turns, log = os.path.basename(base), base + ".turns.jsonl", Log(base + ".watchdog.log", key)
    deadline = parse_time(box.get("deadline")) if box else None
    dl, tb, deliv = (" ".join(str((box or {}).get(k, "")).split()) for k in ("deadline", "target_by", "deliverable"))
    ago = lambda x: (now() - x).total_seconds()

    def quiet(text):
        mine = [kind for _, kind, _, own in log.lines() if own]
        if mine and mine[-1] != "QUIET":
            log.add("QUIET", text)
        return 0

    def wake(kind, msg):
        log.add(kind, msg)
        print(msg, file=sys.stderr, flush=True)
        return 2

    while True:
        if orphaned(parent):
            return quiet("Claude Code has exited; nothing more to watch")
        t, s, lines = now(), Session(turns, key), log.lines()
        sent = [l for l in lines if l[1] in ("NUDGE", "CLOSE") and l[3]]
        closes = [l for l in lines if l[1] == "CLOSE" and "the deadline %s has passed" % dl in l[2]] if box else []
        if any(st in s.answered for l in closes for st in STAMP_RE.findall(l[2])):
            return quiet("closing message delivered; nothing more to watch")
        gate_t, gate = (None, {}) if box else gate_latest(base + ".gate.jsonl", s.ids)
        if gate.get("decision") in ("allow", "allow-ceiling"):
            return quiet("the gate let the session end (%s at stop %s, %s)" % (gate.get("decision"), gate.get("n"), gate.get("time")))
        if not any(own for _, _, _, own in lines):
            log.add("START", "%s watchdog for .goal/%s.json; idle %g s, stale %g s%s" % (
                "timebox" if box else "gate-only", slug, idle_s, stale_s,
                "; deadline %s (target_by %s, deliverable %s), close-wait %g s" % (dl, tb, deliv, close_wait) if box else ""))
        closes = [l for l in closes if l[3]]
        if s.started and deadline and t >= deadline:
            if closes:                                     # sent, but its turn has not ended well yet
                failed = s.failed and s.failed >= closes[-1][0] and not s.open
                due = ago(s.failed) >= idle_s if failed else ago(closes[-1][0]) >= stale_s
            else:
                due = not s.open or ago(deadline) >= close_wait
            if due:
                return wake("CLOSE", "TIMEBOX-WATCHDOG %s: the deadline %s has passed. Stop new work, leave %s in its best "
                            "state, run your sealed test once more, then write your closing (what you delivered, the sealed "
                            "test's result, what is left) and end your turn." % (zulu(t), dl, deliv))
        elif s.started:
            seen = transcript_time(s.transcript) if ago(s.since) >= idle_s else None
            work = max(s.since, seen) if seen else s.since
            blocked = (gate.get("decision") == "block" and gate_t >= s.since.replace(microsecond=0)
                       and seen is not None and (seen - gate_t).total_seconds() > 1)          # gate_t has whole seconds
            wait = stale_s if s.open or s.stopped or blocked else idle_s
            repeat = bool(sent) and s.since < sent[-1][0]      # no turn has answered the last message
            left = int((deadline - t).total_seconds() // 60) if box else 1
            if ago(work) >= wait and left >= 1 and not (repeat and (ago(sent[-1][0]) < stale_s or box and last_one())):
                state = "No sign of work from you for %d min" % (ago(work) // 60) if s.open or blocked else "You are idle"
                if box:
                    return wake("NUDGE", "TIMEBOX-WATCHDOG %s: %d min left until the deadline %s (target_by %s). %s: keep "
                                "improving %s toward your own target, and end your turn when nothing is in flight."
                                % (zulu(t), left, dl, tb, state, deliv))
                return wake("NUDGE", "GATE-WATCHDOG %s: %s, but the Stop-hook gate has not let the session end. Continue "
                            "toward done_when in .goal/%s.json, and end your turn when every judge passes." % (zulu(t), state, slug))
        time.sleep(min(poll, max(0.2, (deadline - t).total_seconds())) if deadline and t < deadline else poll)


def main():
    p = argparse.ArgumentParser(prog="watchdog.py")
    p.error = lambda message: (print("watchdog.py: " + message, file=sys.stderr), sys.exit(1))   # never 2: that wakes Claude
    p.add_argument("base")
    p.add_argument("--timebox")
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    box = None
    if a.timebox is not None:
        try:
            box = json.loads(a.timebox)
        except ValueError:
            pass
        if not isinstance(box, dict) or parse_time(box.get("deadline")) is None:
            p.error("--timebox must be a JSON object whose deadline is a time like 2026-12-19T21:00:00Z")
    if not os.path.isdir(os.path.dirname(a.base) or "."):
        p.error("no folder %s" % os.path.dirname(a.base))
    try:
        event = json.load(sys.stdin)
        event = event if isinstance(event, dict) else {}
    except ValueError:
        event = {}
    parent = os.getppid()
    key = process_key(parent)
    prompt = str(event.get("prompt") or "")
    row = {"time": now().isoformat(timespec="milliseconds"), "event": event.get("hook_event_name"), "claude": key,
           "session": event.get("session_id"), "transcript": event.get("transcript_path"), "source": event.get("source"),
           "automatic": prompt.lstrip().startswith(AUTOMATIC) or None, "stamps": STAMP_RE.findall(prompt) or None}
    append(a.base + ".turns.jsonl", json.dumps({k: v for k, v in row.items() if v is not None}, ensure_ascii=False))
    if a.record:
        return 0
    # Three bytes of the lock file per Claude Code process: the watcher's and two standbys'. Held until exit.
    watcher, standbys = 4 * parent, (4 * parent + 1, 4 * parent + 2)
    fd = lock_file(a.base, 4 * parent + 3)
    if not take(fd, watcher):
        mine = next((b for b in standbys if take(fd, b)), None)
        if mine is None:
            return 0                                               # all are on duty, and read the event just added
        while not take(fd, watcher):
            if orphaned(parent):
                return 0
            time.sleep(1)
        fcntl.lockf(fd, fcntl.LOCK_UN, 1, mine)

    def last_one():
        free = [b for b in standbys if take(fd, b)]
        for b in free:
            fcntl.lockf(fd, fcntl.LOCK_UN, 1, b)
        return len(free) == len(standbys)

    return watch(a.base, box, key, parent, last_one)


if __name__ == "__main__":
    sys.exit(main())
