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
Waking. On SessionStart, UserPromptSubmit and Stop two calls per Claude Code process stay on, the watcher and a
standby (each holds its byte of .goal/<slug>.watchdog.lock; the others exit 0 at once). The watcher wakes the session
by writing one message to stderr and exiting 2, which asyncRewake hands to Claude. The standby then takes over, so a
lost wake is noticed and sent again, and the next hook event starts a new standby. While a turn runs or a menu is
open, Claude Code itself holds the message and delivers it as soon as it can.

When it sends. No doubt lasts forever: a signal that goes missing costs one late or extra message, never silence.
  idle      no turn is open, and --idle s have passed since the last sign of work: the later of the last event and
            the newest assistant or user entry in the session's transcript (another Stop hook may have blocked the
            stop, so that work went on). An unreadable transcript counts as no sign.
  stale     a turn is open, but there has been no sign of work for MG_WATCHDOG_STALE_S (its end was missed?).
  NUDGE     timebox, before the deadline's last minute; or gate-only, until the gate allows the stop: once per idle
            stretch, and again each MG_WATCHDOG_STALE_S while nothing answers.
  CLOSE     timebox, at the deadline: as soon as no turn is open, or once MG_WATCHDOG_CLOSE_WAIT_S have passed.
            Delivered means a turn opened with it: sent again each MG_WATCHDOG_STALE_S until then. Then QUIET.
Nothing is sent before the session's first turn (a resumed session has had one). gate-only ends (QUIET) when the last row of .goal/<slug>.gate.jsonl
from this session is allow or allow-ceiling.

Seconds, from the session's environment: MG_WATCHDOG_IDLE_S (300), MG_WATCHDOG_STALE_S (3600),
MG_WATCHDOG_CLOSE_WAIT_S (600). A value that is not a number above 0 is ignored.
.goal/<slug>.watchdog.log has one line per event: "<UTC time YYYY-MM-DDTHH:MM:SS+00:00> <KIND> <text>", KIND one of
START NUDGE CLOSE QUIET, and the text opens with "claude <pid>/<start time>:", the Claude Code process it is about. The
log is read back, so each watcher goes on where the last one stopped.
Exit codes: 0 recorded, or nothing (more) to watch · 1 usage · 2 a message for Claude is on stderr
"""
import argparse, datetime as dt, fcntl, json, os, re, select, subprocess, sys, time

UTC = dt.timezone.utc
TIME_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?$", re.I)
STAMP_RE = re.compile(r"(?:TIMEBOX|GATE)-WATCHDOG \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
CLOSERS = ("Stop", "StopFailure", "Interrupt")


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
    p.register(2, 0)                             # 0: report only a hang-up or an error
    return os.getppid() != parent or any(e & (select.POLLHUP | select.POLLERR) for _, e in p.poll(0))


def take(fd, byte):
    try:
        fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, byte)
        return True
    except OSError:
        return False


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
    """What the hook events of one Claude Code process say: is a turn open, since when, and what was delivered."""
    def __init__(self, path, key):
        self.first = self.since = self.transcript = None
        self.open = self.started = False
        self.stamps = set()
        for r in rows(path):
            t, ev = parse_time(r.get("time")), r.get("event")
            if r.get("claude") != key or t is None:
                continue
            self.first = self.first or t
            self.transcript = r.get("transcript") or self.transcript
            if ev == "UserPromptSubmit":
                self.open, self.started, self.since = True, True, t
                self.stamps.update(r.get("stamps") or [])
            elif ev in CLOSERS or (ev == "SessionStart" and r.get("source") != "compact"):
                self.open, self.since = False, t
                self.started = self.started or r.get("source") == "resume"


class Log:
    """.goal/<slug>.watchdog.log: written here, and read back for what earlier watchers of this process did."""
    def __init__(self, path, key):
        self.path, self.key = path, key

    def add(self, kind, text):
        append(self.path, "%s %s claude %s: %s" % (now().replace(microsecond=0).isoformat(), kind, self.key, " ".join(text.split())))

    def mine(self):
        """[(time, kind, text)] of this process's lines."""
        try:
            with open(self.path, encoding="utf-8", errors="replace") as f:
                lines = [l.split(" ", 2) for l in f.read().splitlines()]
        except OSError:
            return []
        lines = [(parse_time(l[0]), l[1], l[2]) for l in lines if len(l) == 3]
        return [l for l in lines if l[0] and l[2].startswith("claude %s: " % self.key)]


def gate_latest(path, start):
    """The last row of the gate log whose time is at or after start, or None."""
    latest = None
    for r in rows(path):
        t = parse_time(r.get("time"), local=True)
        if t and start and t >= start.replace(microsecond=0):
            latest = r
    return latest


def watch(base, box, key, parent):
    idle_s, stale_s = seconds("MG_WATCHDOG_IDLE_S", 300.0), seconds("MG_WATCHDOG_STALE_S", 3600.0)
    close_wait = seconds("MG_WATCHDOG_CLOSE_WAIT_S", 600.0)
    poll = min(5.0, idle_s / 4)
    slug, turns, log = os.path.basename(base), base + ".turns.jsonl", Log(base + ".watchdog.log", key)
    deadline = parse_time(box.get("deadline")) if box else None
    dl, tb, deliv = (" ".join(str((box or {}).get(k, "")).split()) for k in ("deadline", "target_by", "deliverable"))
    mine = log.mine()
    if any(kind == "QUIET" for _, kind, _ in mine):
        return 0
    if not mine:
        log.add("START", "%s watchdog for .goal/%s.json; idle %g s, stale %g s%s" % (
            "timebox" if box else "gate-only", slug, idle_s, stale_s,
            "; deadline %s (target_by %s, deliverable %s), close-wait %g s" % (dl, tb, deliv, close_wait) if box else ""))

    def wake(kind, msg):
        log.add(kind, msg)
        print(msg, file=sys.stderr, flush=True)
        return 2

    while True:
        if orphaned(parent):
            log.add("QUIET", "Claude Code has exited; nothing more to watch")
            return 0
        t, s, mine = now(), Session(turns, key), log.mine()
        ago = lambda x: (t - x).total_seconds()
        sent = [(when, kind, text) for when, kind, text in mine if kind in ("NUDGE", "CLOSE")]
        closes = [m for m in sent if m[1] == "CLOSE"]
        if any(st in s.stamps for m in closes for st in STAMP_RE.findall(m[2])):
            log.add("QUIET", "closing message delivered; nothing more to watch")
            return 0
        if not box:
            row = gate_latest(base + ".gate.jsonl", s.first)
            if row and row.get("decision") in ("allow", "allow-ceiling"):
                log.add("QUIET", "the gate let the session end (%s at stop %s, %s)" % (row.get("decision"), row.get("n"), row.get("time")))
                return 0
        if s.started:
            past = deadline is not None and t >= deadline
            unanswered = (closes if past else sent)[-1:]
            # A message no turn has answered yet: wait stale_s before the next one.
            held = any((past or s.since < when) and ago(when) < stale_s for when, _, _ in unanswered)
            if past:
                if not held and (ago(deadline) >= close_wait or not s.open):
                    return wake("CLOSE", "TIMEBOX-WATCHDOG %s: the deadline %s has passed. Stop new work, leave %s in its "
                                "best state, run your sealed test once more, then write your closing (what you delivered, the "
                                "sealed test's result, what is left) and end your turn." % (zulu(t), dl, deliv))
            elif not held and ago(s.since) >= (stale_s if s.open else idle_s):
                work = max(filter(None, (s.since, transcript_time(s.transcript))))
                left = int((deadline - t).total_seconds() // 60) if box else None
                if ago(work) >= (stale_s if s.open else idle_s) and (left is None or left >= 1):
                    state = "No sign of work from you for %d min" % (ago(work) // 60) if s.open else "You are idle"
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
    row = {"time": now().isoformat(timespec="milliseconds"), "event": event.get("hook_event_name"), "claude": key,
           "session": event.get("session_id"), "transcript": event.get("transcript_path"), "source": event.get("source"),
           "stamps": STAMP_RE.findall(str(event.get("prompt") or "")) or None}
    append(a.base + ".turns.jsonl", json.dumps({k: v for k, v in row.items() if v is not None}, ensure_ascii=False))
    if a.record:
        return 0
    # Two bytes of the lock file per Claude Code process: the watcher's and the standby's. Held until exit.
    fd = os.open(a.base + ".watchdog.lock", os.O_RDWR | os.O_CREAT, 0o644)
    if not take(fd, 2 * parent):
        if not take(fd, 2 * parent + 1):
            return 0                                               # both are on duty, and read the event just added
        while not take(fd, 2 * parent):
            if orphaned(parent):
                return 0
            time.sleep(1)
        fcntl.lockf(fd, fcntl.LOCK_UN, 1, 2 * parent + 1)
    return watch(a.base, box, key, parent)


if __name__ == "__main__":
    sys.exit(main())
