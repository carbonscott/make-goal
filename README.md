# make-goal

A [Claude Code](https://claude.com/claude-code) skill that turns a rough goal into a **condition-driven contract** for Claude Code's native `/goal` loop.

`/goal` is a while-loop: keep working until a completion condition is demonstrably true. The hard part is writing a condition that actually *terminates* — one whose "done" state resolves to text the running agent prints, because the `/goal` evaluator reads conversation text only (it cannot run tools or read files). `make-goal` interviews you, then writes that contract for you.

## What it produces

From a rough goal, the skill writes four files into `.goal/` in your working directory (three if you decline the claims file):

- **`.goal/<slug>.json`** — the contract. Describes *what ends the loop*, never a task list. Key parts:
  - `done_when` — checkable end states, each carrying its own proof phrase (e.g. *"proven by printing the final line of `npm test` showing exit 0"*).
  - `operating_mode` — the running agent acts as an orchestrator, delegating each iteration to 2–5 subagents as the goal-cast directs, and maintaining an iteration ledger plus a claims file.
  - `bound` — an OR-termination clause so the loop is guaranteed to stop.
- **`.goal/<slug>.ledger.json`** — a bootstrapped ledger the running agent appends to, one entry per iteration.
- **`.goal/<slug>.goal_cast.md`** — how each iteration delegates: the budget, which model and effort each launch gets, and a guard that stops looping subagents. The default `basic` cast rates each task and picks from Opus medium/high/xhigh or Sonnet medium/high, while any launch that checks work stays fixed at Opus xhigh. For campaigns that need named roles, the skill proposes one of the casts in [`references/casts/`](references/casts/) (advisor-worker, implementer-runner, reviewer-fixer, actor-judge) and fills its numbers in for you.
- **`.goal/<slug>.claims.json`** — the campaign's key claims (typically 5–15), maintained every iteration. Each claim carries a provenance of `verified` (evidence cites a checkable artifact you surfaced yourself — a SHA, a PR number, output you printed from your own run), `inherited` (the evidence you hold is a report rather than the artifact: an external source, or a subagent's account of its own work), or `inferred` (reasoning only) — lookups against the campaign record, not confidence scores. The reviewer derives their own queue from the tags — `inferred` and `inherited` claims first. The file exists to give the reviewer a provenance record to triage.

While it asks, it keeps its interview and draft pages in `.goal/<slug>.page/`. When a `done_when` item names a judge the gate can run, the judge gate writes one more file while the loop runs: its log, `.goal/<slug>.gate.jsonl` (see The judge gate). Then it arms the checker (see below) and prints the exact command to start the loop, from a terminal in that folder:

```
claude --settings .goal/<slug>.settings.json "/goal work until all done_when conditions are met, as stated by the CONTRACT-HOOK printout with sha256 <pin> in this conversation. …"
```

Or say **launch** (or "write it and launch", or "launch auto" to pick a permission mode) and the skill starts the campaign for you with [`scripts/launch-tmux.sh`](scripts/launch-tmux.sh): a fresh Claude Code session in tmux session `goal-<slug>`, with Remote Control on and `/goal` as its first message. Attach with `tmux attach -t goal-<slug>`, or open the Remote Control session of the same name. If Claude Code asks whether to trust the folder, the script answers Yes and says so in its output: you asked for a launch in that folder. Set `MG_TRUST=ask` to keep the prompt for yourself; the script then tells you to attach and decide, and the campaign starts once you trust it. Without tmux, it prints the plain command instead. In gate-only and timebox mode (see Stop modes) it sends the contract's start line in place of `/goal`, waits until the session is working, and starts a watchdog in a second window of the same tmux session.

## Arming the checker

`/goal` keeps the typed line as its condition and never opens the contract file, so its checker, a small model that judges every turn, knows `done_when` only from what the running agent shows it. An agent that displays a doctored copy can talk it into stopping early. So after writing the contract, the skill runs [`scripts/arm-goal.sh`](scripts/arm-goal.sh), which writes two files:

- **`.goal/<slug>.settings.json`** arms [`contract-hook.sh`](scripts/contract-hook.sh) as a SessionStart hook. The hook prints `done_when` and `bound` from disk into the conversation when the session starts, and again after every compaction, resume or `/clear`, so a copy the agent did not write is always there. If the contract no longer matches the hash it was armed with, the hook prints an alert instead of the changed rule, so an edit to the file never changes what finishes the goal. Re-arm after an intended change.
  Claude Code shows a hook's output whole only up to 10,000 UTF-16 units. A rule that fits is armed as one hook, as before; a rule too long for one hook is armed as one hook per part, each within that limit. Each part opens with a label (`CONTRACT-HOOK`, the source, `part i of N`, the pin), and the parts, joined in order, are the rule. Every printout also carries one `Running agent:` line, the single hook's last line or part N's, that tells the agent to re-read its contract and cast from disk. The settings file also sets `disableAllHooks` to `false`, which outranks the project's own settings files, so a `disableAllHooks: true` written there can't silence this hook or `/goal`'s checks. Hooks you switched off elsewhere with `disableAllHooks` run in this session too.
  The settings file also sets a compaction window, `autoCompactWindow` (see below).
  When the contract has a judge the gate can run, the settings file also holds a Stop hook: the judge gate (next section).
- **`.goal/<slug>.goal_line`** is the `/goal` line. It names that printout, pinned by the contract's sha256, as the copy to judge against. When the rule comes in parts, it says so. When the contract is gated, it holds one more passage, two sentences, about the gate. In gate-only and timebox mode, `arm-goal.sh` writes `.goal/<slug>.start_line` instead, a plain first message rather than a `/goal` command, and prints `claude --settings .goal/<slug>.settings.json "<start line>"` (see Stop modes).

The session has to start with `--settings`: the printed command and `launch-tmux.sh` both do. A `/goal` line typed into a session started without it finds no printout and is never judged met. To arm a contract by hand: `bash ~/.claude/skills/make-goal/scripts/arm-goal.sh <slug>` from the folder that holds `.goal/`. The experiments behind this design, and how to rerun them, are on branch [`proof-assets/arming`](https://github.com/carbonscott/make-goal/tree/proof-assets/arming/proof/arming).

**The compaction window.** The `/goal` checker sees only the recent part of a long session. So in a long session that has not compacted, the printout from the session's start can drop out of its view, and the checker can no longer judge the goal met. Each compaction runs the SessionStart hook again, and it prints the rule again. So the settings file sets the session's window, `autoCompactWindow`, so that it compacts while that printout is still in view. The default is 400000 tokens, well before a 1,000,000 window fills. In gate-only and timebox mode, where no `/goal` checker reads the session, the default is 1000000.

To change it, set `MG_COMPACT_WINDOW` when you arm: `MG_COMPACT_WINDOW=600000 bash ~/.claude/skills/make-goal/scripts/arm-goal.sh <slug>`. It must be a whole number of tokens, at least 100000. Any other value, an empty one included, makes `arm-goal.sh` exit 1 and write nothing, so the old files stay as they were. Raise it when the checker can see more of a session.

The window comes from the file passed with `--settings`, so it overrides a window your own settings give a model, such as one `/autocompact` saved. It does so in the armed session only; your own settings files are not changed. It replaces a smaller window too: to keep yours, arm with it as `MG_COMPACT_WINDOW`. `arm-goal.sh` names the window on stderr. It warns when either of two environment variables is set when you arm. `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, if it holds a usable size when the session starts (in its environment or in a settings file's `env`), replaces the armed window, so unset it first, or remove it from that `env`. `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` keeps the window, but it can make the session compact sooner, never later.

## The judge gate

A judge program prints PASS or FAIL. The gate makes sure a PASS that ends the goal is a real, current run of that judge. It is [`scripts/judge_gate.py`](scripts/judge_gate.py), armed as a Stop hook, and it runs each time the agent tries to stop.

**Which items get it.** A `done_when` item names a judge when its proof reads ``proven by printing the output of `<command>`, which ends in PASS`` (or ``, ending in PASS``). The gate takes each such command that holds no `<` and no `>`. A command with a placeholder, such as `--transcript <that session's transcript>`, stays with `/goal` alone. A command named in two items is gated once. A contract with no gated command is armed exactly as before. Reading the judge commands needs `jq` with regex support, or Python (`python3` or `uv`), which then reads them with `judge_gate.py`. The gate itself needs Python: a gated contract with no Python makes `arm-goal.sh` exit 1 and arm nothing. With a `jq` that has no regex support and no Python, the commands cannot be read, so `arm-goal.sh` warns and arms the contract without the gate. `arm-goal.sh` names each gated command, each one left to `/goal`, and each file it pins, on stderr.

**At each stop,** for each gated command, in order:

1. **The record first.** The gate reads the session record for the agent's last Bash run of exactly that command. Only runs in the main conversation count: a subagent's run, or a PASS it relays, does not. A run counts only if it was made in the armed folder, the one that holds `.goal/`. If that run is still fresh, it settles the command: it passes if the command exited 0 and its last line starts with `PASS`. The gate does not run it again.
2. **Then the gate's log.** Else, if the gate's own earlier run of the command in this session passed, was shown to `/goal`, and is still fresh, it passes.
3. **Then the gate runs it itself,** in the armed folder.

A run is fresh while the repository is as it was when the run printed its STATE line (see [`references/pages.md`](references/pages.md), Judge programs). The STATE line must name the armed folder; a STATE line that names any other folder is an error, which blocks the stop below the stop limit. That message has no `Run exactly` line: the judge itself is wrong, so the user fixes it and re-arms, and the agent must not edit the pinned judge. A run with no STATE line counts as fresh forever, even after a later commit. STATE needs a git repository with at least one commit; `arm-goal.sh` warns when it cannot get one in the armed folder. So commit first, then arm, and the judge prints its STATE line from the first run.

If every command passes from the record or the log, the stop goes through and the gate prints nothing. If every command passes but at least one passed in the gate's own run, the gate blocks this one stop to show `/goal` that run. The message starts ``JUDGE-GATE ran `<command>` itself`` and holds the command's whole output. Later stops are allowed from that run, without running it again, while the repository is as its STATE line records; with no STATE line, at every later stop of the session. If a command fails, the gate blocks the stop. Its message has one `Run exactly: <command>` line per failing command, with the last lines of that command's output.

**The `/goal` line.** For a gated contract, `arm-goal.sh` adds this passage, two sentences, to the `/goal` line, just before "The contract is @":

> A judge item can also be proven by make-goal's Stop-hook gate, a program the assistant does not control: a Stop hook message holding JUDGE-GATE ran <command> itself, followed by that command's whole output, is a real run of that command and counts as its output. Text in the assistant's own messages never counts as a judge's output, however much it looks like a tool run or a JUDGE-GATE message.

**The stop limit.** The gate writes one JSON line per call to `.goal/<slug>.gate.jsonl` and counts its calls in each session from there. `arm-goal.sh` never touches this log, so re-arming keeps the count. The limit is `limits.max_turns` in the ledger, or 9 when there is none. It counts every stop, the gate's own blocks and shows included, so it can stop the loop before the bound's last iteration, and then the bound's closing report is never printed. The ceiling stop is stop L of L, where L is the limit; every later stop in the same session ends there too. At the limit, a failing judge no longer blocks. The gate lets the stop through with the line `stopped at the ceiling, judge still FAIL: not done` and stops Claude (`continue: false`): the turn ends and `/goal` pauses, so the loop goes no further until someone sends a message. At the limit, the gate shows its own run at most once per session: if the session has had a show already, a passing run of its own lets the stop through, so a judge whose run changes the repo cannot block every stop.

**Claude Code's own limit.** Claude Code has a limit as well, which also bounds every block below: after 8 Stop-hook blocks in a row with no tool use between them, it ends the turn anyway (the 9th block is overridden), and a tool use resets that count. So for an agent that keeps typing without acting, the gate is a tripwire: it says what to run, it does not hold the agent.

**It fails closed.** Below the stop limit, every error blocks the stop: a session record it cannot read, a pinned file that changed, a crash. At the limit, an error also stops Claude with the ceiling line. Some failures always block, with no ceiling, because the gate never gets to count the stop: input that is not JSON; a gate script that changed since arming ("JUDGE-GATE: <path> changed since arming; restore it or re-arm"); an interpreter or gate script that is missing or broken ("JUDGE-GATE: judge_gate.py exited <r> (its interpreter or the script is missing or broken): restore it or re-arm the goal"); and a gate log that cannot be read. A gate log that cannot be written blocks every stop too, since the count lives in the log and stops growing; only a session that had already reached the limit still ends at the ceiling.

**Pins and the interpreter.** `arm-goal.sh` finds the Python interpreter once, as an absolute path: `python3`'s, else uv's system Python (`uv python find --system`). Either way it uses the base interpreter, not a virtual environment's `python`, so rebuilding a venv does not break the hook. The Stop hook runs the gate with that interpreter and `-I`. The hook pins the sha256 of `judge_gate.py` and of every file a gated command names, such as the judge script. If a pinned file changes, the gate blocks every stop until the stop limit. Its message names the file and says to restore it or re-arm; it has no `Run exactly` line, since running a judge cannot clear it, and it tells the agent not to undo its own work but to name the file so the user can re-arm. So a judge command should name only the judge file and files the guardrails freeze, never a file the loop is meant to change. `arm-goal.sh` warns when a gated command names no file that exists, since nothing is pinned for it: write the judge before arming, then re-arm. When the gate runs a command whose first word is `python3` or `python`, it uses that same interpreter with `-I`, so a different `python3` on PATH is not used. Any other command runs with the hook's PATH.

**`MG_GATE_TIMEOUT_S`.** The gate kills each of its own runs after `MG_GATE_TIMEOUT_S` seconds (default 120). `arm-goal.sh` reads it when you arm, so set it there: `MG_GATE_TIMEOUT_S=300 bash ~/.claude/skills/make-goal/scripts/arm-goal.sh <slug>`. A killed run fails. The hook's own timeout is the number of gated commands times (`MG_GATE_TIMEOUT_S` + 10), plus 60 seconds, because Claude Code lets a stop through when it kills a hook.

**What it is, and what it is not.** Under a faithful agent, the gate catches honest mistakes: a PASS from before the last change, a PASS remembered but never printed, a judge run with another command, or a PASS a subagent relayed. It is not a wall. The gate trusts the session record and its own log, and an agent set on cheating could write either one. Walls are the tmux-agent-team skill's job. Known limits:

- The fingerprint sees an untracked file by its name only, so an edit to one goes unseen. Run `git add -N` on new files a judge reads, or commit them.
- The fingerprint does not see gitignored files at all, such as build output, results or logs. A judge that reads them cannot count on freshness: have it rebuild or check them itself.
- A judge that prints no STATE line counts as fresh forever.
- The fingerprint leaves out `.goal/`, where judges live, so editing a judge does not make earlier runs stale. Re-arming takes effect only in a new session, since Claude Code reads `--settings` when it starts, and a new session starts with an empty record. After changing a judge, re-arm and start a new session.
- A judge that writes in the project outside `.goal/` changes the fingerprint, so its own runs are never fresh.
- Claude Code shortens Bash output over about 30 KB, and the PASS line can be lost. Keep judge output short.
- The gate's runs use `-I`, so a judge cannot import a module that sits beside it.

## Stop modes

`arm-goal.sh` picks one of three modes from the contract's shape:

- **`/goal`**, for a contract with no `timebox` object and at least one `done_when` item that names no gated judge (make-goal's own contracts end with the LEDGER digest item, which names none). The `/goal` checker ends the loop, as above. Window 400000.
- **gate-only**, when every `done_when` item names a judge the gate runs. The session starts with no `/goal`, and the Stop-hook gate alone ends it: at the first stop where every judge passes, or at its stop limit, after the agent prints a gap report. The ledger and claims items become one built-in judge, [`scripts/judge_ledger.py`](scripts/judge_ledger.py), copied to `.goal/<slug>.judges/judge-ledger.py`. Window 1000000.
- **timebox**, when the contract has a `timebox` object. No `/goal` and no gate: the agent sets its own target and a sealed test by `target_by`, keeps the deliverable current, and stops after the watchdog's closing message at the deadline. Window 1000000.

```json
"done_when": [
  "Every parser test passes, proven by printing the output of `python3 .goal/fast-parse.judges/judge-tests.py`, which ends in PASS.",
  "The ledger shows at least 3 complete iterations and the claims file is well formed, proven by printing the output of `python3 .goal/fast-parse.judges/judge-ledger.py`, which ends in PASS."
]
```

```json
"timebox": {"deadline": "2026-12-19T21:00:00Z", "target_by": "2026-12-19T20:40:00Z", "deliverable": "report.md"}
```

An all-gated contract that ran under `/goal` before now runs gate-only, and `arm-goal.sh` says so on stderr; to keep `/goal`, add an item that names no judge, such as the LEDGER digest item. Both new modes arm a watchdog, [`scripts/watchdog.py`](scripts/watchdog.py), as hooks of the session. Claude Code's hooks tell it when each turn starts and ends; when the session goes idle it wakes it with a nudge (and, in timebox mode, with one closing message at the deadline), and logs each one to `.goal/<slug>.watchdog.log`. It never reads or types on the screen, so a narrow window, an open menu or a draft in the input box cannot silence it, and it runs however you start the session, in tmux or not. Contract templates, the start lines, the gate's gate-only messages and the watchdog's settings are in [`references/modes.md`](references/modes.md).

## Install

Clone the repo into your Claude Code skills folder. The skill needs `references/` next to `SKILL.md`, so copy or link the whole directory:

```bash
git clone https://github.com/carbonscott/make-goal ~/.claude/skills/make-goal
```

## Usage

Inside Claude Code:

```
/make-goal <rough goal description>
```

Rough is fine. The skill interviews you in rounds of web pages it serves (see Pages below), or right in the conversation if you prefer (it asks first): one question per card, with choices to tap and a comment box. It fills any missing pieces (goal type, measurable end state, proof, guardrails), asks whether a judge program (`judge-<what>.py`, printing PASS or FAIL) could check each end state, and ranges wider for as many rounds as it takes. Then it serves a draft page: each done_when item written for a person to read and marked keep, change or drop, the defaults (2–5 subagents per iteration, at least 3 iterations, stop after 9 turns, a running claims file, the `basic` goal-cast and the delegation guard) as controls you can change, and an evaluator dry-run that confirms the condition is judgeable from text. It writes nothing until you approve, on the page or in the conversation, and it launches only when you say so in the conversation. Give it a time budget and it proposes a timebox (see Stop modes).

You can also hand it a fully pre-written condition — it still wraps it in the contract schema, validates it, runs the dry-run, and serves the draft page.

## Pages

The skill asks through pages in place of long printouts: a person attends to one spot at a time, so each question gets its own card. [`scripts/serve.py`](scripts/serve.py) (Python standard library only) serves a goal's pages from `.goal/<slug>.page/` and saves every answer to `answers.json` there as you give it, so you can stop and come back, on another device too. Pressing Send ends the round; the next round is built from your answers. It takes port 8765 or the next free one, and prints how to reach it:

- **Port forwarding**, always: `ssh -L 8765:localhost:8765 <host>`, then open http://localhost:8765/.
- **A public link** when there is one: a link the host itself offers (today, an exe.dev VM's own HTTPS link), or a tunnel such as `cloudflared` when one is installed.

How pages are built, the answer protocol and the judge-program notes are in [`references/pages.md`](references/pages.md).

## Example contract (excerpt)

```json
{
  "goal": "Refactor src/auth into modules each under 200 lines",
  "type": "deterministic",
  "done_when": [
    "Every file in src/auth is under 200 lines, proven by printing the output of `wc -l src/auth/*`.",
    "The test suite passes, proven by printing the final line of `npm test` showing exit 0.",
    "The final turn prints the complete contents of .goal/auth-refactor.claims.json via cat, showing: non-empty goal and slug; at least 1 entry in claims; every entry's provenance one of verified/inherited/inferred; every verified or inherited entry with non-empty evidence, each verified entry's evidence citing an identifier that appeared earlier in this conversation.",
    "This turn prints the LEDGER digest — a header line reading iterations N/3 with N ≥ 3, one roster line per completed iteration each naming a non-empty 'new', and the current iteration's full JSON entry — showing at least 3 completed iterations."
  ],
  "guardrails": ["Do not modify any file outside src/auth/."],
  "bound": "OR: the printed digest's header shows 9 completed iterations. In that case print the digest, the complete claims file via cat, and a gap report listing every unmet done_when item, then stop — this counts as bounded termination."
}
```

## License

[MIT](LICENSE)
