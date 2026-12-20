---
description: "Interview the user, in rounds of web pages it serves, and turn a rough goal into a condition-driven contract for Claude Code's native /goal loop — writes .goal/<slug>.json plus a bootstrapped ledger, claims file and goal-cast (delegation, model choice, subagent guard), arms the /goal checker with the contract's stopping rule, and prints the command that starts the loop. Use when the user types /make-goal, says 'make a goal', 'write a goal contract', 'turn this into a /goal condition', or wants an orchestrated goal loop set up."
argument-hint: "[rough goal description]"
---

# Make-Goal — Condition-Driven Goal Contracts

Turn a rough goal into a contract for `/goal`, Claude Code's while-loop: keep working until a condition is demonstrably true. The contract describes *what ends the loop* — never a task list; discovering the decomposition is the job of the agent running the loop, which operates as an orchestrator delegating to subagents. The constraint shaping everything below: the /goal evaluator reads conversation text ONLY — it cannot run tools or read files — so every checkable state must resolve to text the running agent prints.

## Scope — author, never execute

This skill's entire deliverable is four files (three if the user vetoes the claims file) — `.goal/<slug>.json`, its ledger, its claims file, and its goal-cast file — plus the two arming files `scripts/arm-goal.sh` writes from them, and the start command for the **user** to run, plus a judge program when the user asks make-goal to write one (see Interview flow, slot 3). To ask, it writes pages into `.goal/<slug>.page/` and serves them with `scripts/serve.py` (see Pages): they are how it asks, not deliverables. **You never do the work the goal describes, regardless of how the args are phrased.** The goal text will often contain action verbs ("implement", "refactor", "merge it", "review with X", "work until it's done") and may read like a task list or a direct order. In this skill it is none of those: it is raw material for the contract's `done_when`. Treat it the way `/no-eager` treats a prompt — material to shape, not a request to act on this turn.

So while running this skill, do **not**: create branches or worktrees, edit code, run builds or tests to "make progress", open or review PRs, spawn agents to perform the goal, or otherwise advance the goal itself. Read-only inspection to author a sharper contract is fine (Read, Grep, Glob, read-only Bash). **If the goal is about *this* repo or skill, that is not an exception** — still only author the contract; the work happens later, when the user runs `/goal`.

One narrow exception: if the user explicitly asks you to launch the campaign (Output step 5), run `scripts/launch-tmux.sh`. That starts the user's own `/goal` command (or, in the other stop modes, its start line) in a separate Claude Code session; this session still does no goal work, and it never launches on approval alone.

One hard gate follows: **never write the `.goal/` files without the user's explicit approval of the drafted contract** (see Output). The page folder is the one exception. Draft, show, stop, wait.

## Inputs

`$ARGUMENTS` is a rough goal description — possibly partial, possibly a complete pre-written condition.
- Parse it once against the interview slots below; mark each slot filled or missing. Ask only for missing slots.
- Empty `$ARGUMENTS` → all slots missing → full guided interview, opening with: *"What's the goal? Rough is fine — tell me in whatever shape it comes out. If it has a time budget (work on it until a set time, then hand over the best version), say so too."* Ask that one question in the conversation; the rounds start from the answer.
- A time budget, in that answer or in the args (a duration or a clock time), points to timebox mode (see Stop modes).
- A complete pre-written condition (slots 1–4 all detectable) → skip the interview rounds, wrap it in the contract schema, and go to the draft page. Never skip the draft page, validation, the evaluator dry-run, or the approval gate before writing files.

## Defaults

| Setting | Default |
|---|---|
| Subagents per iteration | min 2, max 5 |
| Iteration floor | 3 |
| Turn ceiling | 3 × floor (9) |
| Claims file | on |
| Goal-cast | `basic` |
| Model choice | per launch from Opus medium/high/xhigh, Sonnet medium/high |
| Checker strength | Opus xhigh, fixed up front |
| Delegation guard | on |

Apply automatically; never ask about them during the interview. The draft page shows them as controls (see Output step 1), where the user confirms or changes them as part of approving. A selected cast's own slot defaults replace the first three rows. If the user changes the floor without naming a ceiling, recompute ceiling = 3 × floor.

## Stop modes

`arm-goal.sh` picks the stop mode from the contract's shape; there is no flag. The rest of this file is written for `/goal` mode and holds for the other two except where `references/modes.md` says otherwise. Read that file before drafting a gate-only or timebox contract: it has their contract templates, what replaces the evaluator dry-run, the validation deltas, the start line and the watchdog.

| Mode | Chosen when | What ends it | Window |
|---|---|---|---|
| `/goal` (default) | no `timebox` object, and at least one done_when item names no gated judge (the LEDGER digest item names none) | the `/goal` checker judges done_when met, or the bound; an armed gate at its stop limit | 400000 |
| gate-only | no `timebox` object, and every done_when item names a gated judge; propose it when judges can check every end state | the Stop-hook gate alone: the first stop where every judge passes, or its stop limit | 1000000 |
| timebox | the contract has a `timebox` object; propose it when the user gives a time budget | the deadline: a watchdog outside the session sends one closing message, then the agent writes its closing | 1000000 |

So an all-gated contract no longer runs under `/goal`; to keep the loop, add an item that names no judge, such as the LEDGER digest item. Propose a new mode on the draft page with a one-line reason, never silently.

## Goal-cast and delegation guard

Every contract runs with a goal-cast: the per-iteration shape of delegation and model choice, kept in its own file so the contract stays short. The casts live in `references/casts/`; read only the selected one.

| Cast | Select when |
|---|---|
| `basic.goal_cast.md` (default) | nothing below fits, or the user wants no named roles |
| `advisor-worker.goal_cast.md` | plans should be attacked before work and claims attacked after |
| `implementer-runner.goal_cast.md` | a number is the goal, measured against a current champion |
| `reviewer-fixer.goal_cast.md` | a PR must reach a clean, independent review |
| `actor-judge.goal_cast.md` | quality is taste-shaped and a cold judge can score it |

Select `basic` unless the user names a cast or the goal plainly matches a row; then propose that cast, with a one-line reason, on the draft page rather than switching silently. Fill the selected cast's `[slots]`: the iteration and subagent numbers are the contract's numbers, and the model menu and checker strength come from Defaults or the user. Never make a checker role (judge, reviewer, runner, verifier, gate, advisor) per-launch: the orchestrator does not choose the strength of what checks its own work.

The delegation guard is on unless vetoed. Read `references/delegation-guard.md`, fill its `[slots]` with their bracketed defaults unless the user gave values, and append its block after the cast. Write both to `.goal/<slug>.goal_cast.md`.

## Interview flow

Interview in rounds, on pages or in the conversation as the user chose (see Pages below). Each round is one page, and each card on it asks one question: choices to pick, a comment box, and your lean. Round 1 opens with "Did I hear you right?" and, unless the user already gave one, offers a time budget (a deadline or a duration; see Stop modes), then asks for the missing slots below, in this order. Later rounds go wide: scope, risk, taste, what the user would hate to see, as many dimensions as it takes to learn what they truly want. Keep a card only if its answer could change the contract. Build each round from the answers before it, and never ask again what an earlier round settled. End every round with your judgement on whether you know enough to draft; the user picks "draft now" or "another round". Do not rush to JSON.

The quoted questions below are the cards' questions. Turn each into choices drawn from the args and what you have read, with the comment box for anything else.

### 1. Goal type
Filled when the args imply artifact end-states (tests, builds, file counts, "all X migrated") → `deterministic`, or learning/deciding language ("figure out", "compare", "should we", "investigate") → `exploratory`. Ambiguous → ask:
*"Is 'done' a state of artifacts — tests pass, files exist — or something learned or decided, like findings or a go/no-go?"*

### 2. Measurable end state
Filled when the args contain at least one checkable state: a number, an exit code, a named file with named content.
- Deterministic: *"What observably true statement ends this? A test result, a file count, a build exit code?"*
- Exploratory — offer the three shapes: *"Question-shaped (a findings file answers N named questions with evidence), decision-shaped (a go/no-go with rationale gets recorded), or budget-shaped (at least K hypotheses tested with verdicts) — which fits?"*

### 3. Proof
Filled when the args state how the end state is shown (e.g. "npm test exits 0").
*"How will the final turn show this in plain conversation text? The evaluator can't run tools or read files — it only sees what gets printed."*
Then ask, for each end state, whether a **judge program** could check it: a `judge-<what>.py` that inspects the artifacts and prints PASS or FAIL with its reasons. Encourage one wherever code can check the end state: its printed verdict is the strongest proof the evaluator can read, because it does not rest on the running agent's account of its own work. If the user wants one, the proof names it, a guardrail keeps the loop from editing it, and the draft says who writes it if it does not exist yet (see `references/pages.md`, Judge programs). Write that proof phrase exactly as given there: it is how `arm-goal.sh` finds a judge for the gate (see Judge gate, below).

### 4. Guardrails
Filled when the args contain a "without / only / don't touch" constraint, or the user has said none.
*"Anything that must not change along the way? Fine to say none."*

### 5. Numbers, cast and slug
Never asked in the interview; they are controls on the draft page. Derive the slug before round 1, since the page folder is named for it: lowercase kebab-case from the 2–4 most distinctive words of the goal, `[a-z0-9-]` only, stopwords stripped, max 40 chars. Propose it on the draft page; if the user changes it there, rename the page folder to match. If `.goal/<slug>.page/` already exists, it holds an earlier interview: ask in the conversation whether to continue it or start `<slug>-2`.

## Pages

Read `references/pages.md` before the first page: it has the answer protocol, the serving steps and the judge-program notes. In short:

- **Ask first,** in one line in the conversation: pages, or right here in the conversation? Either is fine, and the answer holds for the draft review too. The conversation has no pictures or controls, so work harder there for good answers: keep each card's shape (one question, numbered choices with your lean, room for the user's own words), ask one to three at a time, restate what you heard before building on it, and show what you mean with a short example, a small table or a sketch in text.
- **Where:** `.goal/<slug>.page/index.html` is the current round. Each sent round moves into `round-<n>/` beside it, and the next page folds the earlier answers at its top.
- **A page is a free canvas.** Design it for its own questions. Every page keeps: one question per card, choices plus a comment box, your lean beside the choices, focus mode, Copy as text, and a layout that works on a phone. Use a picture, screenshot, mockup or video wherever it shows your idea better than words.
- **Serve it** with `python3 <this skill's directory>/scripts/serve.py .goal/<slug>.page --until-sent` (`uv run` works in place of `python3`), run in the background. It takes port 8765 or the next free one. Port forwarding is the default; the banner also prints any public link the host offers, and `references/pages.md` says when to add a tunnel.
- **Tell the user**, in a few lines: the port, every link, the ssh line, and one line listing the round's questions. Nothing else from the page goes in the conversation.
- **The round ends** when the server exits (the user pressed Send) or when the user says so in the conversation. Read `answers.json`, its `readable` field first. An unanswered card is not an answer.
- If no page can be served, ask in the conversation instead, the same way.

## Contract schema — `.goal/<slug>.json`

JSON container, prose values. `/goal` does not inline the `@file`: the condition it stores, and hands to the evaluator, is the typed line itself. So `scripts/arm-goal.sh` arms a SessionStart hook that prints `done_when` and `bound` from disk into the conversation when the session starts and again after every compaction, and the `/goal` line names that printout, pinned by the contract's sha256, as the copy to judge against. A rule that fits gets one hook; a rule too long for one hook (Claude Code shows a hook's output whole only up to 10,000 UTF-16 units) gets one hook per labelled part, each within that limit, and the parts joined in order are the rule. Every printout carries one `Running agent:` line (the single hook's last, or part N's) pointing the agent back to its contract and cast. The running agent still reads the whole file. Key order is deliberate for that read: loop semantics come first, checkable states before guardrails and the bound.

```json
{
  "goal": "Refactor src/auth into modules each under 200 lines",
  "type": "deterministic",
  "run": "Keep working across turns toward done_when below. After each turn, check done_when against what you have surfaced in this conversation — the evaluator reads conversation text only and cannot run tools or read files. If any item is not demonstrably met in surfaced text, continue, treating the unmet item as the next turn's directive. When all items are met, stop. Do not stop early on partial progress; do not exceed the bound. (In Claude Code, /goal automates exactly this loop.)",
  "operating_mode": {
    "role": "You are an orchestrator. Each iteration (= one turn): think about the next slice of work, decompose it, delegate to subagents, then integrate. Read .goal/auth-refactor.goal_cast.md before iteration 1 and follow it every iteration: it sets how you delegate, which model and effort each launch gets, and how you guard running subagents. Doing small steps yourself is allowed; delegating is preferred. The decomposition is part of the deliverable. The user's approval of this contract authorizes the Workflow tool for delegation.",
    "budget": "Delegate to at least 2 and at most 5 subagents per iteration.",
    "iterations": "Complete at least 3 iterations before done_when may be considered met, even if it appears satisfied earlier — use surplus iterations to verify and harden.",
    "ledger": "Maintain .goal/auth-refactor.ledger.json on disk, appending one FULL entry per iteration: {n, thought, delegated: [{agent, task, model, effort, rating}], integrated, new, remaining} — the file keeps every field; rating is the complexity rating behind a per-launch choice, or 'fixed'. 'new' must name a decision or artifact that did not exist before this iteration. At the end of EVERY turn print a LEDGER digest (NOT the whole file): a header line `LEDGER auth-refactor — iterations N/3, full at .goal/auth-refactor.ledger.json` (N = completed-iteration count); then one roster line per completed iteration `n · delegated:k · new: <that iteration's non-empty new>` (k = subagents delegated that iteration); then the current iteration's full JSON entry in a fenced block. Only the printed report shrinks; the file loses nothing. The evaluator reads conversation text only: what this turn's digest does not show does not exist, even if the file does.",
    "claims": "Maintain .goal/auth-refactor.claims.json on disk — the campaign's key claims (typically 5–15), updated every iteration as claims land or change. Shape: {goal, slug, claims: [{id, provenance, evidence, claim}]} — goal and slug are set at bootstrap, keep them. provenance is one of: verified — evidence cites a checkable artifact you surfaced yourself in this conversation (job id, PR#, SHA, output you printed from your own run); inherited — the evidence you hold is a report rather than the artifact: an external source, or a subagent's account of its own work (name the agent and task). Output a subagent quoted to you stays inherited until you re-run it yourself; inferred — reasoning only (evidence may describe partial support). Tags are lookups against the campaign record, never confidence scores. The final turn prints the complete file via cat."
  },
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

Field notes — substitute the user's real slug and numbers everywhere:
- `type` — the only enum: `deterministic` | `exploratory`. Drives interview branching; harmless to the evaluator.
- `run` — the portable preamble, verbatim from the example. It makes the file self-contained in harnesses without `/goal`.
- `operating_mode` — five prose strings: role, budget, iterations, ledger, claims (four on a vetoed run, without claims). Numbers appear here as prose only; their machine-readable copy lives in the ledger's `limits`, the cast file's `<delegation>` repeats them, and all three are written from the same slot values in the same Output step so they never drift.
- `claims` — the durable review artifact: key claims tagged by provenance (verified/inherited/inferred — operational lookups against the campaign record, never introspective confidence); the reviewer triages by tag, inferred and inherited first. Default-on for both goal types; only if the user vetoes it, omit the clause, its done_when item, the claims cat in `bound`, and the third file. That omission governs every later section alike — the evaluator dry-run, the validation checklist, and the Output steps.
- `done_when` — checkable end states only, each carrying its own proof phrase ("proven by printing …"). When present, the claims item is SECOND-TO-LAST and the ledger-digest item LAST — they are how the claims file, the floor, and the budget become evaluator-enforceable; a clause alone is optional prose.
- `bound` — an OR-termination clause tied to the printed digest's header iteration count (the ceiling), so termination is also judgeable from text.

**Delegation tool.** The cast lets the orchestrator choose the Workflow or Agent tool per launch. Per-launch effort needs a tool that takes effort, and the harness requires explicit opt-in before Workflow can run. So `role` always ends with the sentence *"The user's approval of this contract authorizes the Workflow tool for delegation"*, as in the schema example. Add no JSON or `done_when` fields for model choice: model, effort and rating live in the free-text `delegated` rows.

**Judge gate.** A `done_when` item whose proof reads ``proven by printing the output of `<command>`, which ends in PASS`` (or ``, ending in PASS``) names a judge command. `arm-goal.sh` gates every such command that holds no `<` and no `>`: a Stop hook, `scripts/judge_gate.py`, checks at each stop that the agent's last run of exactly that command, made in the folder holding `.goal/`, passed and is still fresh, runs it itself when the record does not settle it, and blocks while it fails. A command with a placeholder (`<that session's transcript>`) is not gated; it stays with `/goal` alone. So:
- Write the phrase exactly, with the command in backticks exactly as the agent will type it. Any other wording is not gated.
- Prefer a command that starts with `python3` and names the judge file, such as `python3 .goal/<slug>.judges/judge-<what>.py`. The gate runs a leading `python3` with the interpreter pinned at arming, and pins the sha256 of every file the command names. An edit to a pinned file blocks every stop until the stop limit, so the command names only the judge file and files the guardrails freeze, never a file the loop is meant to change.
- Any judge make-goal writes or asks for follows the rules in `references/pages.md`, Judge programs: a first STATE line from `judge_gate.py state <repo>`, exit 0 on PASS and 1 on FAIL, a last line starting PASS or FAIL, short output, standard library only and runnable under `python3 -I`, and nothing written in the project outside `.goal/`. The STATE line names the folder that holds `.goal/` and needs a git repository with at least one commit there; in a folder without one, the judge prints no STATE line and those runs stay fresh forever, even after a later commit. So commit first, then arm. After changing a judge, re-arm and start a new session: the fingerprint leaves out `.goal/`, so a judge edit does not make earlier runs stale.
- The gate's stop limit is the ledger's `limits.max_turns`. At that stop a failing judge stops Claude (the turn ends and `/goal` pauses) with `stopped at the ceiling, judge still FAIL: not done`. The limit counts every stop, the gate's own blocks and shows included, so it can stop the loop before the bound's last iteration, without the bound's report. Say so on the draft page.
- The gate catches honest mistakes under a faithful agent; it is not a wall. Never describe it to the user as one.

## Ledger schema — `.goal/<slug>.ledger.json`

Bootstrap exactly this shape (real values; `created` from `date -Iseconds`):

```json
{
  "goal": "Refactor src/auth into modules each under 200 lines",
  "slug": "auth-refactor",
  "contract": ".goal/auth-refactor.json",
  "created": "2026-07-04T20:45:00-07:00",
  "limits": { "subagents_min": 2, "subagents_max": 5, "min_iterations": 3, "max_turns": 9 },
  "iterations": []
}
```

Entries the running agent appends per iteration — the file retains every field even though each turn prints only a digest of it (the shape lives in the contract's ledger clause; shown here for reference):

```json
{
  "n": 1,
  "thought": "what this iteration is for and why",
  "delegated": [ { "agent": "Explore", "task": "map current src/auth structure", "model": "sonnet", "effort": "medium", "rating": "low: read-only survey of one directory" } ],
  "integrated": "what came back and how it was combined",
  "new": "one decision or artifact that did not exist before this iteration",
  "remaining": "what still blocks done_when"
}
```

## Claims bootstrap — `.goal/<slug>.claims.json`

Bootstrap exactly this shape (real values; `claims` starts empty — no work has happened yet, and the running agent fills it per the contract's claims clause):

```json
{
  "goal": "Refactor src/auth into modules each under 200 lines",
  "slug": "auth-refactor",
  "claims": []
}
```

Entries the running agent adds as claims land or change — the shape lives in the contract's claims clause; shown here for reference, one per provenance tag:

```json
[
  { "id": "C1", "provenance": "verified", "evidence": "PR #128 opened iteration 2; wc -l and npm test outputs printed this turn", "claim": "all src/auth files <200 lines, tests passing" },
  { "id": "C2", "provenance": "inferred", "evidence": "grep found no callers outside src/auth", "claim": "the split changed no public API" },
  { "id": "C3", "provenance": "inherited", "evidence": "general-purpose subagent, tasked with reading the upstream auth-service changelog, reported v4.2 leaves the token format unchanged", "claim": "the token format this refactor preserves is still current upstream" }
]
```

## Evaluator dry-run

Before each draft page (in gate-only and timebox mode, do what `references/modes.md` puts in its place):
1. Compose two short hypothetical end-of-turn outputs (invented, a few lines each, no tools run): **MET** — the proof text for every done_when item, a printed LEDGER digest whose header shows ≥ floor iterations with each roster line naming a non-empty `new`, plus a cat of the complete claims file with every entry tagged and every verified/inherited entry carrying evidence; **UNMET near-miss** — e.g. proofs present but the digest's header shows one iteration too few, or a roster line's `new` is empty, or one proof missing, or a `verified` claim entry with empty evidence. On a vetoed run, omit the claims cat from MET and compose the ledger near-miss rather than the claims one.
2. Role-play the /goal evaluator: judge each hypothetical using only its text against the drafted condition. Output met/not-met plus a one-line reason each.
3. Pass = MET judged met AND UNMET judged not met, with reasons citing the intended items.
4. Fail → name the ambiguous done_when item, revise its wording (typical fixes: add "proven by printing …", quantify a vague term), re-run. After two failed revisions, tell the user plainly that this proof is not judgeable from conversation text and needs a different observable.
5. Show both verdicts on the draft page, in one short block. For a gated judge item, a JUDGE-GATE block that shows the judge's whole output ending in PASS also counts as its proof in MET.

Worked example to calibrate the hypotheticals (auth-refactor, floor 3) — one MET block, then two alternative UNMET near-misses of which you compose one; each reuses MET's outputs and changes only the block shown:

**MET** — header shows 3/3, every roster `new` non-empty, both proofs present, claims file printed:
```
LEDGER auth-refactor — iterations 3/3, full at .goal/auth-refactor.ledger.json
1 · delegated:2 · new: split login/session/token helpers out of auth.py
2 · delegated:2 · new: extracted password hashing into auth/hashing.py; opened PR #128
3 · delegated:2 · new: moved middleware into auth/guards.py; every file now <200 lines
```
```json
{ "n": 3, "thought": "carve out the final module and re-verify", "delegated": [ { "agent": "general-purpose", "task": "move middleware + decorators into auth/guards.py", "model": "opus", "effort": "high", "rating": "medium: multi-file move" }, { "agent": "general-purpose", "task": "audit the new module boundaries for circular imports", "model": "opus", "effort": "xhigh", "rating": "fixed" } ], "integrated": "all src/auth files <200 lines; npm test exit 0", "new": "moved middleware into auth/guards.py; every file now <200 lines", "remaining": "none" }
```
`wc -l src/auth/*` → every file <200; `npm test` → exit 0.

$ cat .goal/auth-refactor.claims.json
```json
{
  "goal": "Refactor src/auth into modules each under 200 lines",
  "slug": "auth-refactor",
  "claims": [
    { "id": "C1", "provenance": "verified", "evidence": "PR #128 opened iteration 2; wc -l and npm test outputs printed this turn", "claim": "all src/auth files <200 lines, tests passing" },
    { "id": "C2", "provenance": "inferred", "evidence": "grep found no callers outside src/auth", "claim": "the split changed no public API" },
    { "id": "C3", "provenance": "inherited", "evidence": "general-purpose subagent, tasked with reading the upstream auth-service changelog, reported v4.2 leaves the token format unchanged", "claim": "the token format this refactor preserves is still current upstream" }
  ]
}
```
Verdict: **MET** — floor 3/3, each roster `new` non-empty, both proofs present, claims file complete with every entry tagged and every verified/inherited entry carrying evidence. (Claims abridged to 3 for space; a real campaign carries the clause's typical 5–15.)

**UNMET near-miss (claims)** — same outputs, but C1's evidence is empty while still tagged `verified`:
```json
{ "id": "C1", "provenance": "verified", "evidence": "", "claim": "all src/auth files <200 lines, tests passing" }
```
Verdict: **not met** — a verified entry must carry non-empty evidence citing an identifier from this conversation; the tag without the lookup fails the claims item even though every proof passes.

**UNMET near-miss (ledger)** — same proofs, but iteration 3's roster `new` is empty, with the reused current-iteration JSON entry's `new` emptied to match (a padded iteration that did nothing):
```
LEDGER auth-refactor — iterations 3/3, full at .goal/auth-refactor.ledger.json
1 · delegated:2 · new: split login/session/token helpers out of auth.py
2 · delegated:2 · new: extracted password hashing into auth/hashing.py; opened PR #128
3 · delegated:2 · new:
```
Verdict: **not met** — header reads 3/3 but iteration 3 names no `new`; the per-iteration non-empty-`new` rule fails even though both proofs pass. (A header of 2/3 would fail the floor the same way.)

## Validation checklist

Run silently before serving each draft page, with the deltas in `references/modes.md` for a gate-only or timebox contract; fix what you can, and put unresolved gaps on the page:
- No work toward the goal itself was performed — only the contract was authored (see Scope).
- done_when contains only checkable end states — no process verbs, no task steps.
- Every done_when item names a proof that is printable conversation text.
- Every end state was offered a judge program. Any judge a proof names exists or has a named writer, and a guardrail keeps the loop from editing it.
- Every judge item uses the exact proof phrase (see Judge gate), and any judge make-goal writes follows the judge rules in `references/pages.md`.
- Guardrails were considered: present, or the user explicitly said none.
- `bound` is present and tied to the printed digest's header iteration count.
- The ledger clause is in operating_mode AND mirrored as the last done_when item.
- The claims clause is in operating_mode AND mirrored as the second-to-last done_when item — or, if the user vetoed the claims file, the contract contains no claims clause, no claims done_when item, and no claims cat in `bound` (check all three; a half-applied veto is a failure).
- The ledger `limits` numbers equal the prose numbers in the contract, and the cast file's `<delegation>` states the same numbers.
- `role` names `.goal/<slug>.goal_cast.md` and ends with the Workflow authorization sentence.
- The cast file holds the selected cast with every `[slot]` filled, no checker role marked per launch, and the guard block after it — or no guard block if the user vetoed it.
- After writing (Output step 3): `arm-goal.sh` exited 0, and the sha256 in the command it printed is the one it reported pinning.

Edge cases: no git repo is fine — `mkdir -p .goal` in the cwd, no repo check at all; a full pre-written condition in args still gets wrapped, the draft page, validation, and the dry-run.

## Output

If the user vetoed the claims file, skip it in steps 1–3, and drop its `cat` from the contract's `bound`.

1. Serve the draft page as the last round (see Pages), or, if the user chose the conversation, show the same parts there in the same order. It holds, most needed first:
   - each done_when item and each guardrail, written for a person to read (must be true / shown by / checked for), with the contract's own wording folded beneath, and marks for keep, change or drop, with a comment;
   - the Delegation block as controls, set to the defaults or the selected cast's: cast (with the proposed cast's one-line reason), iteration floor and ceiling, subagents per iteration, model menu, checker strength, guard on or off, claims file on or off. What the user sets is exactly what gets written, and a change re-fills the cast and every number it shares with the contract and ledger;
   - which judge items the gate covers and which stay with `/goal` alone (their commands hold a placeholder), in one short list;
   - the slug, the dry-run verdicts, any judge program make-goal would write, and, folded, the contract JSON, the bootstrapped ledger and claims file, and the full cast file;
   - an approval card: **Approve and write the files**, or **another draft**, with a comment.

   Then **STOP and wait for the user's explicit approval** before writing anything. Explicit means the draft page sent with Approve chosen and nothing marked change or drop, or a clear go-ahead typed in the conversation ("yes", "go", "write it"). A change or drop mark, a question, silence, a partial reaction, or "looks good but…" is not approval: revise, serve the next draft, and ask again. A page approval covers writing the local files only; it never launches (step 5). Write nothing outside the page folder until you have it.
2. **Only after that explicit approval:** `mkdir -p .goal`. If `.goal/<slug>.json`, `.goal/<slug>.ledger.json`, `.goal/<slug>.claims.json` OR `.goal/<slug>.goal_cast.md` already exists, never overwrite silently (an existing ledger may hold a run in progress) — ask, naming the file you actually found: *"`<the file that exists>` already exists — overwrite it, or write `<slug>-2` alongside?"* Version with the first free numeric suffix; all the files always share the suffix.
3. Write all the files from the same slot values in one step, the judge program too if make-goal is writing one. Then arm the checker: run `bash <this skill's directory>/scripts/arm-goal.sh <slug>` from the folder holding `.goal/`. It writes `.goal/<slug>.settings.json` (a SessionStart hook, or one per part when the rule is too long for one, that prints `done_when` and `bound` from disk at session start and after every compaction, and `disableAllHooks: false`, so a project settings file can't turn hooks off) and `.goal/<slug>.goal_line`, rewriting both each time it runs, and prints the start command. Writing these two derived files is part of this step, not a separate approval. For a gated contract (see Judge gate), it also adds the Stop hook to the settings file and one passage (two sentences) to the `/goal` line, saying a JUDGE-GATE printout counts as the judge's output and the agent's own text never does; on stderr it names each gated command, each judge command left to `/goal`, and each pinned file, and warns when `judge_gate.py state` fails in this folder (no git repository, or no commit yet) and when a gated command names no file that exists (write the judge first, then re-arm). It reads `MG_GATE_TIMEOUT_S` (seconds per gate run of a judge, default 120) at this point. It exits 1 and arms nothing when a gated contract cannot be gated (neither `python3` nor `uv`, or an `MG_GATE_TIMEOUT_S` that is not a positive whole number); relay its message, and do not edit the contract to get around it. When it warns that it could not read the judge commands (a `jq` without regex support, and no Python or a failing `judge_gate.py judges`), the contract is armed without the gate: tell the user.
   The settings file also sets `autoCompactWindow`, 400000 tokens by default. The `/goal` checker sees only the recent part of a long session, so the printout from its start can drop out of view; a compaction re-fires the SessionStart hook, which prints the rule again. Because the file is passed with `--settings`, this window overrides one the user's own settings give a model (such as one `/autocompact` saved), in the armed session only. `arm-goal.sh` reads `MG_COMPACT_WINDOW` at this point: a whole number of tokens, at least 100000; raise it when the checker can see more of a session. Any other value makes it exit 1 and write nothing; relay its message. When it warns that `CLAUDE_CODE_AUTO_COMPACT_WINDOW` is set, tell the user to unset it, or remove it from the settings file's `env` it comes from, before starting the session: set then, it replaces the armed window. When it warns that `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` is set, tell the user it keeps the window but can make the session compact sooner. When it warns that the window is above 9007199254740991, tell the user Claude Code ignores it, and re-arm with a smaller `MG_COMPACT_WINDOW`.
   In gate-only and timebox mode (see Stop modes), copy `scripts/judge_ledger.py` to `.goal/<slug>.judges/judge-ledger.py` before you run `arm-goal.sh`, when the contract names it; `arm-goal.sh` then writes `.goal/<slug>.start_line` in place of the goal line, sets a 1000000 window, arms no Stop hook for a timebox, and prints a start command with no `/goal` line.
4. Finish by printing the start command `arm-goal.sh` printed, verbatim — you cannot set the goal yourself. It has this shape, with the contract's real pin:
   `claude --settings .goal/<slug>.settings.json "/goal work until all done_when conditions are met, as stated by the CONTRACT-HOOK printout with sha256 <pin> in this conversation. …"`
   Tell the user to run it from a terminal in this folder: it starts a fresh session with the hook armed, which replaces `/clear`. The `/goal` line typed into a session started without `--settings` finds no printout and can never be judged met. Then offer one line: *"Or say **launch** and I'll start it in tmux session `goal-<slug>` with Remote Control on (add a permission mode, e.g. **launch auto**, to skip prompts)."*
   In gate-only and timebox mode the command has the shape `claude --settings .goal/<slug>.settings.json "<start line>"`, which runs no `/goal` command; recommend **launch**, since only `launch-tmux.sh` starts the watchdog, and tell the user what `references/modes.md` lists under What to tell the user.
5. **Launch, only when asked.** "launch", "write it and launch", or similar, in the user's own words, is the request; approval alone never is, and neither is any choice on a page. If it came with the approval, write the files first. Then run `bash <this skill's directory>/scripts/launch-tmux.sh <slug> [permission-mode]` from the folder holding `.goal/`, and relay its output verbatim. The launcher uses the armed line and passes `--settings` itself. On exit 0, the campaign is running in a fresh session, which replaces `/clear`; tell the user how to attach. Without a permission mode, the session uses the user's default mode from their settings; do not describe what it will or won't ask unless you checked that setting. On any other exit, the script prints why and the plain command to run instead; pass that on and do not retry or work around it. The launcher answers Claude Code's folder-trust prompt with Yes by default and prints a line that says so; relay it. With `MG_TRUST=ask` set it leaves the prompt alone and exits 4; then never answer the prompt for the user.
   For a start line (gate-only or timebox), the launcher sends it as the first message, waits until the session is working, then starts the watchdog in a background window named `watchdog` in the same tmux session; tell the user that window and its log, `.goal/<slug>.watchdog.log`.

$ARGUMENTS
