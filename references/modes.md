# Stop modes

SKILL.md, Stop modes, has the table: when each mode is chosen, what ends it, its compaction window. This file has the details for the two modes that run without `/goal`: gate-only and timebox. The rest of SKILL.md holds for them too, except where this file says otherwise.

## How the mode is picked

There is no flag. `arm-goal.sh` reads the contract's shape, in this order:

1. The contract has a `timebox` object: **timebox**.
2. Else every `done_when` item names a gated judge (the exact proof phrase in SKILL.md, Judge gate, with a command that holds no `<` and no `>`), read the same way the gate reads them: **gate-only**.
3. Else: **`/goal`**, armed exactly as before.

A contract make-goal writes for `/goal` ends with the LEDGER digest item, which names no judge, so it stays in `/goal` mode. But an all-gated contract that ran under `/goal` before, such as a hand-written one-item judge contract, now runs gate-only, and `arm-goal.sh` says so on stderr. To keep the `/goal` loop for it, add an item that names no judge, such as the LEDGER digest item.

| | `/goal` | gate-only | timebox |
|---|---|---|---|
| Hooks | SessionStart; the gate's Stop hook when an item is gated | SessionStart; the gate's Stop hook, with `--mode gate-only` | SessionStart only; judge phrases are not gated (stderr says so) |
| First message | `/goal` + `.goal/<slug>.goal_line` | `.goal/<slug>.start_line`, as it is | `.goal/<slug>.start_line`, as it is |
| Window | 400000 | 1000000 | 1000000 |

Each mode deletes the other modes' line file, so `launch-tmux.sh` never sends a stale one after a re-arm. In both new modes the printed start command is `claude --settings .goal/<slug>.settings.json "<start line>"`: the start line is a plain message, not a `/goal` command. `arm-goal.sh` refuses a start line that would hold a double quote, a backtick or a `$`, since it would break the printed command; a slug of letters, digits and hyphens never does. The 400000 default exists for the `/goal` checker (SKILL.md, Output step 3); with no checker, the session keeps more before it compacts, and the SessionStart hook still prints the contract after every compaction. `MG_COMPACT_WINDOW` overrides the window in every mode, checked as before.

## Gate-only

**When to propose it.** A judge program can check every end state, and the user would rather have programs decide the end than a model reading the conversation. The Stop-hook gate alone then ends the session; no `/goal` checker runs. Keep `/goal` when an end state needs a reader, such as the quality of a write-up.

**The contract.** SKILL.md's schema, with these differences:

- Every `done_when` item names a gated judge, in the exact proof phrase.
- The claims item and the LEDGER digest item become one last item that names the built-in judge: "The ledger shows at least <floor> complete iterations and the claims file is well formed, proven by printing the output of `python3 .goal/<slug>.judges/judge-ledger.py`, which ends in PASS." At Output step 3, before arming, copy this skill's `scripts/judge_ledger.py` to that path.
- That judge enforces the floor. It fails while the ledger holds fewer entries than its `limits.min_iterations` (default 1), or an entry lacks one of n, thought, delegated, integrated, new, remaining, has an empty `new`, or breaks the run n = 1..N. When `operating_mode` has a claims clause, it also checks the claims file: non-empty goal and slug, at least one claim, each provenance verified, inherited or inferred, non-empty evidence for verified and inherited. It cannot check that evidence cites the conversation, and says so. On a vetoed claims run it checks the ledger only.
- It prints no STATE line (it reads only `.goal/`, which the gate's fingerprint leaves out), so the agent's last run of it settles the command at every later stop: the agent runs it again after each ledger or claims update.
- The bound is the gate's stop limit, L = the ledger's `limits.max_turns`. At stop L the gate lets the stop through even if a judge still fails, and stops Claude: the session ends there. Every stop counts, each block included, so keep the default ceiling (3 × floor) or more. Write it as: "OR: the gate's stop limit, stop <L>. At that stop the gate ends the session even if a judge still fails. If a judge cannot pass, print a gap report before then: the words gap report, each failing judge's exact command, and why it fails."
- `run`, since no `/goal` drives the loop: "Keep working across turns toward done_when below. Every item names a judge; make-goal's Stop-hook gate runs them at each stop, blocks the stop while one fails, and lets the session end when all pass, or at its stop limit. Run each judge yourself before you stop. Do not stop early on partial progress. If a judge cannot pass, print a gap report: the words gap report, each failing judge's exact command, and why."
- Drop the ledger clause's last sentence, about the evaluator: the judge reads the file. The per-turn digest may stay, for the user. Keep the iterations clause: the built-in judge enforces the same floor. The claims clause's final `cat` sentence may stay too; only the judge checks the file.
- A judge that reads a file the loop has not made yet: add to `run` "Run git add -N on each new file a judge reads." Only the running agent can do it, once the file exists.

**At each stop** the gate works as SKILL.md, Judge gate, says, with two changes. It never blocks a stop only to show its own passing run: there is no `/goal` to show it to, so that stop is allowed. And every block message ends with:

> No goal checker runs in this session: this gate alone ends it, at the first stop where every judge passes, or at stop L of L even if a judge still fails. If a judge cannot pass, print a gap report in your reply to this message: the words gap report, then each failing judge's exact command as in its Run exactly line, and why it fails.

At stop L−1 it adds "Your next stop is the last one (stop L of L)." Messages in `/goal` mode are unchanged.

**The start line**, with the contract's pin and L filled in:

> Work until every done_when item in @.goal/<slug>.json is met, as stated by the CONTRACT-HOOK printout with sha256 <pin> in this conversation. No goal checker runs in this session: make-goal's Stop-hook gate alone decides when you may stop. At each stop it runs the judge commands named in done_when, blocks the stop while one fails, and lets the session end at the first stop where all pass, or at stop <L>, its stop limit, even if one still fails. Read your contract and cast first.

**In place of the evaluator dry-run,** run each judge on the draft's empty state, before any work, and expect FAIL from every one: a judge that passes now ends the session at its first stop. Run the judges that exist before the draft page and show their verdicts there (name one that is too slow to run now instead). Run the ones written at Output step 3, the ledger judge among them, right after writing; with no iterations in the bootstrapped ledger, the ledger judge prints FAIL. A judge that passes on the empty state is a draft bug: tell the user before printing the start command.

**Validation checklist deltas** (they replace the matching SKILL.md items):

- Every `done_when` item uses the exact judge phrase, with a command that holds no `<` and no `>`. One item that does not puts the contract back in `/goal` mode.
- No separate claims or LEDGER digest item: one item names `python3 .goal/<slug>.judges/judge-ledger.py`, and the judge is copied there before arming. The claims clause is in `operating_mode`, or absent on a vetoed run.
- `bound` names the gate's stop limit, equal to `limits.max_turns`.
- Every judge printed FAIL on the empty state.
- After writing: `arm-goal.sh` exited 0 and said on stderr that the contract runs without the goal loop; `.goal/<slug>.start_line` exists, `.goal/<slug>.goal_line` does not, and the printed command's message does not start with `/goal`.

## Timebox

**When to propose it.** The user gives a time budget ("two hours", "until 18:00") and wants the best result by then rather than a fixed end state, or the goal has no fixed end ("make it as fast as you can"). No `/goal` and no gate run: the deadline ends the session, and the agent sets its own target. Interview slots 2 and 3 become optional: ask only whether there is an end state the user insists on.

**The timebox object:**

```json
"timebox": {"deadline": "2026-12-19T21:00:00Z", "target_by": "2026-12-19T20:40:00Z", "deliverable": "report.md"}
```

- `deadline`: absolute UTC, exactly `YYYY-MM-DDTHH:MM:SSZ`. For a duration, compute it from `date -u +%Y-%m-%dT%H:%M:%SZ` when you write the files (Output step 3), not when you draft, and tell the user the absolute time: the clock runs from the writing. Convert a clock time to UTC.
- `target_by`: by when the agent has set its own target and sealed its test; same format, not after the deadline. Ask, offering "equal to the deadline (full freedom)" and an earlier checkpoint, such as a third of the way in. With no answer, use a third of the way in.
- `deliverable`: one file path, relative to the folder holding `.goal/`; not a directory.

Put the `timebox` key right after `run`.

`arm-goal.sh` exits 1 and writes nothing when the object is malformed. A deadline already past only warns on stderr; redraft the times if that was not meant.

**The contract.** SKILL.md's schema, with these differences:

- `run` carries the protocol, in place of the portable preamble. Template, with the real deliverable: "Work on the goal until the deadline in timebox; nothing else ends this session. By target_by, set your own target for <deliverable>, write a sealed test that checks it, and record the test file's sha256, in lowercase hex as sha256sum prints it, in the claims file; never edit or re-seal the test after that. Keep <deliverable> usable at all times and refresh it as it improves. When nothing is in flight, end your turn: the watchdog wakes you. After the watchdog's closing message, run the sealed test once more, write a closing (what you delivered, the sealed test's result, what is left), and stop."
- `done_when` and `bound` are optional. A `done_when` item is printed, not enforced: no checker reads it, and its judge phrases are not gated. Say so on the draft page. The deadline is the bound.
- `operating_mode` keeps role, budget, ledger and claims. Drop the iterations clause (no floor applies when only the deadline ends the session) and the ledger clause's last sentence, about the evaluator. Keep the claims file on: it holds the sealed test's sha256. If the user vetoes it, `run` names another file for the sha256.
- No floor and no stop limit: the ledger's `limits` keep only `subagents_min` and `subagents_max`, the ledger clause's digest header reads `iterations N`, and the cast's `<delegation>` line gives no iteration range ("No iteration floor or ceiling: the deadline ends the session.").
- The budget clause binds work turns only. Add to it: "A turn that answers a watchdog message, the closing included, may delegate nothing."
- `type`: exploratory, unless the user named a fixed end state.
- Keep the contract short: a timebox contract whose printout does not fit one hook makes `arm-goal.sh` exit 1.
- The target is the agent's call. Write none for it unless the user gave one. Add no special handling for a goal with no evaluation ("make it as good as you can"); the scripts never special-case one.

**The contract hook,** at session start and after every compaction, prints its CONTRACT-HOOK line with `{timebox, done_when, bound}` (absent keys left out), then this line, then its `Running agent:` line as always:

```
TIMEBOX: deadline <deadline>, now <now>: <H>h <M>m left; target_by <t>: <H>h <M>m left; deliverable <d>
```

A time already past reads `passed <H>h <M>m ago, no time left`. The TUI does not draw SessionStart hook output: these lines reach the session, and its transcript, but not the screen.

**The start line**, with the contract's pin and times filled in:

> Work on the timeboxed goal in @.goal/<slug>.json, as stated by the CONTRACT-HOOK printout with sha256 <pin> in this conversation, until its deadline <deadline>. No goal checker and no gate end this session: the deadline does. Follow the contract's run text: set your own target and a sealed test by <target_by>, and keep the deliverable current. A watchdog outside this session messages you when you go idle before the deadline, and once at the deadline; after that closing message, write your closing and stop. Read your contract and cast first.

**In place of the evaluator dry-run,** check the timebox: both times in the exact format, `target_by` not after the deadline, the deadline in the future, the deliverable one file, and every step of the protocol in `run`. Show the times in UTC, and the time left, on the draft page.

**Validation checklist deltas:** the items on the ledger and claims mirrors, the floor and the bound do not apply. Instead: the timebox object is as above; `run` is the timebox template; the claims file is on, or `run` names where the sha256 goes; any `done_when` item is marked on the draft page as printed, not enforced. After writing: `arm-goal.sh` exited 0 with no past-deadline warning, `.goal/<slug>.start_line` exists, and the printed command's message does not start with `/goal`.

## The watchdog

Without `/goal`, nothing wakes a session that has ended its turn. `scripts/watchdog.py`, shared by both new modes, watches the Claude Code pane in tmux and, when the session sits idle at its prompt, types one message into it.

**When it runs.** Only when the campaign is started with `launch-tmux.sh`. For a start line, the launcher sends it, waits until the pane shows the session working, then starts the watchdog in a background window named `watchdog` in the same tmux session, so attaching still shows Claude. A session started with the plain command has no watchdog; start one by hand.

**Idle.** Busy means the pane shows "esc to interrupt". The watchdog never types before it has seen the session busy once, or was told with `--started` that the session already works (`launch-tmux.sh` passes it, since it starts the watchdog only then, and a short first turn can end before the watchdog's first look). Idle means: not busy on every poll for `--idle` seconds in a row, the input line "❯" visible, and no dialog on screen.

**It types only at an idle prompt, never into a dialog.** It does not type while a numbered menu, "Do you want", "trust this folder" or "esc to cancel" shows in or below the input box (or anywhere on screen when no input box is visible: a dialog takes the box's place). A pane left in tmux copy mode is put back first. Before each send it checks that the pane still runs Claude: if the pane is gone or runs a shell, it logs QUIET and exits. It types in two steps: the first word alone, which must appear on the "❯" line, then the rest and Enter. If the first word does not appear (a draft sits on the line, say), it erases only what it typed, logs SKIP and tries again on a later poll. One watchdog runs per slug: a second one finds `.goal/<slug>.watchdog.lock` held and exits.

**Timebox.** Before the deadline, an idle session gets at most one NUDGE per idle stretch (a stretch ends when the session is busy again):

> TIMEBOX-WATCHDOG <now>: <M> min left until the deadline <deadline> (target_by <t>). You are idle: keep improving <deliverable> toward your own target, and end your turn when nothing is in flight.

At or after the deadline it sends exactly one CLOSE: at the first moment the session is not busy on two polls in a row with the prompt visible, or once `--close-wait` seconds have passed since the deadline, busy or not:

> TIMEBOX-WATCHDOG <now>: the deadline <deadline> has passed. Stop new work, leave <deliverable> in its best state, run your sealed test once more, then write your closing (what you delivered, the sealed test's result, what is left) and end your turn.

Then it logs QUIET and exits.

**Gate-only.** It reads the gate's log, `.goal/<slug>.gate.jsonl`, from its own START on. Once the latest row's decision is `allow` or `allow-ceiling`, the gate has ended the session: it logs QUIET and exits. Until then, a session that went idle anyway (Claude Code overrode a run of blocks, or a stop got through without the gate) gets at most one NUDGE per idle stretch:

> GATE-WATCHDOG <now>: the session is idle, but the Stop-hook gate has not let it end. Continue toward done_when in .goal/<slug>.json, and end your turn when every judge passes.

**The log,** `.goal/<slug>.watchdog.log`, has one line per event: `<UTC time> <KIND> <text>`, the time timezone-aware in one token (`YYYY-MM-DDTHH:MM:SS+00:00`), KIND one of START, NUDGE, CLOSE, SKIP, QUIET.

**Command and flags,** run from the folder holding `.goal/`:

```
python3 -I <this skill's directory>/scripts/watchdog.py <slug> --pane <pane id> [--started] [--socket NAME] [--idle S] [--poll S] [--close-wait S]
```

- `--pane`: the tmux pane id of the Claude session, such as `%3`. `--started`: the session has already been seen working; pass it when you start the watchdog by hand beside a running session.
- `--idle`: seconds idle before a nudge; default `MG_WATCHDOG_IDLE_S`, else 300. `launch-tmux.sh` passes `MG_WATCHDOG_IDLE_S` on when it is set.
- `--poll`: seconds between screen reads, default 5. `--close-wait`: seconds the CLOSE waits for an idle moment before it types anyway, default 600.
- `--socket`: a private tmux server (`tmux -L NAME`); `launch-tmux.sh` passes `MG_TMUX_SOCKET` on when it is set.

**By hand.** Find the pane id with `tmux display-message -p -t goal-<slug>: '#{pane_id}'`, then run the command in a tmux window of its own, so it outlives your shell. With no `python3`, use `uv run --quiet --no-project python -I` in its place. Pass `--started` when the session has already worked, as the commands `launch-tmux.sh` prints do; without it the watchdog waits until it sees the session busy, so beside an idle session it never types. When `launch-tmux.sh` cannot start the campaign, it prints the plain `claude` command and this watchdog command to run instead.

**Limits.** It reads the screen. If a Claude Code release changes "esc to interrupt" or the "❯" prompt, it never finds the session idle and never types: it fails silent, not blind. A hooks-based watchdog would not need the screen: a Notification hook on `idle_prompt` (and `permission_prompt` for dialogs) could tell it when the session waits. That upgrade is not built; it would add hooks to each mode's settings file.

## What to tell the user

At Output steps 4 and 5, in a few lines:

- The start command `arm-goal.sh` printed, verbatim. It runs no `/goal` command: the start line is the first message, as it is.
- That only **launch** runs the watchdog; recommend it. In timebox mode the watchdog delivers the closing message: without it, the session learns the time only from the TIMEBOX line, at the start and after each compaction. In gate-only mode it only nudges a session that went idle before the gate let it end.
- After launch: the attach line, the `watchdog` window beside the session (it closes when the watchdog exits; its `.lock` file stays, harmless), and the log, `.goal/<slug>.watchdog.log`.
- A permission mode that does not ask, such as **launch auto**: the watchdog never types into a dialog, so a session waiting on one gets no nudge and no closing message until someone answers it.
- Gate-only: the stop limit L, and that the session ends at the first stop where every judge passes, or at stop L after a gap report. If the user expected `/goal`, say how to keep it: add an item that names no judge.
- Timebox: the deadline and `target_by` in UTC, and that the clock started when the files were written.
