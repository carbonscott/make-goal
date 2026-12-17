# Pages: how make-goal asks

make-goal asks through web pages it serves, in rounds, in place of long printouts in the
conversation. A person attends to one spot at a time; a page gives each question its own
card, with choices to tap and room to type. The interview is a series of rounds, and the
draft review and the approval are its last round.

## A page

- **One question per card.** Each card offers short choices to pick from and a comment box,
  so the user can pick, type, or both. Put your lean beside one choice and give your reason
  in one line.
- **Show, don't only tell.** Use whatever carries the question best: a picture, a
  screenshot, a mockup, a short video, a diagram, or a small toy the user can try. This is
  encouraged wherever it helps the user see your idea; it is never decoration.
- **Most important card first,** so stopping early loses the least.
- **Focus mode.** The card nearest the middle of the screen is lit and the rest are dimmed,
  with a button to turn this off.
- **Copy as text.** A button puts every answer on the clipboard as plain text, for when the
  server can't be reached.
- **Works on a phone.** One column on a narrow screen, and tap targets large enough for a
  finger.
- **No template.** Design each page for its own questions. The only part every page shares
  is the answer protocol below.

If a browser is at hand, open the page once before giving the link: answer one card,
reload to see it come back, then clear the test answer from the page and `answers.json`.

## Rounds

The page folder is `.goal/<slug>.page/`. `index.html` is the current round. When a round
is sent, move its `index.html` and `answers.json` into `round-<n>/` beside it. The next
round's page folds the earlier rounds' answers at its top, so the user can see what they
said.

- **Round 1** opens with "Did I hear you right?": the goal restated in three to five short
  claims, each marked right, partly or off. Then come the missing slots (see SKILL.md,
  Interview flow).
- **Later rounds** are built from the answers before them. Never ask a question whose
  answer you need first, and never ask again what an earlier round settled.
- **The last card of every round** gives your judgement: whether you know enough to draft,
  and if not, what you still need. The choices are "draft now" and "another round"; the
  user can always ask for another.
- About 10 minutes a round. Many rounds are fine.

A comment that states a lasting preference ("always tell me the port") is worth keeping
across sessions. Ask before recording it, and name what you would record.

## Judge programs

For every end state, ask whether a program could check it: a `judge-<what>.py` that looks
at the artifacts and prints PASS or FAIL with its reasons. A judge's printed verdict is the
strongest proof the /goal evaluator can read, because it does not rest on the running
agent's account of its own work. Encourage one wherever code can check the end state.

When the user wants one:

- the proof names it, in exactly these words: "proven by printing the output of
  `python3 .goal/<slug>.judges/judge-<what>.py`, which ends in PASS" (", ending in PASS"
  also works);
- a guardrail keeps the loop from editing it;
- the draft says who writes it if it does not exist yet: the user, or make-goal as an extra
  file. make-goal shows that file on the draft page and writes it with the others, on
  approval.

That phrase is how `arm-goal.sh` finds a judge for make-goal's Stop-hook gate. The gate
takes the command in backticks, if it holds no `<` and no `>`. At each stop it looks for
the agent's last Bash run of exactly that command, made in the folder that holds `.goal/`.
If that run is still fresh, its result stands. If not, the gate runs the command itself in
that folder, and blocks the stop once to show /goal the whole output. A command with a
placeholder is not gated; it stays with /goal alone. README.md, The judge gate, has the
rest.

The rules for whoever writes a judge the gate runs:

- **Exit 0 on PASS and 1 on FAIL.**
- **The last line starts with `PASS` or `FAIL`,** such as `PASS (5 checks)` or
  `FAIL (2 of 5 checks failed)`. Print nothing after it.
- **The first line is a STATE line.** Run `judge_gate.py state <repo>` as a subprocess, with
  the same interpreter (`sys.executable`) and `-I`, and print what it prints:
  `STATE <repo> <hex>`, a fingerprint of the repo's HEAD, status and diff, leaving out
  `.goal/`. A run is fresh while the fingerprint still matches. A judge with no STATE line
  counts as fresh forever, so a PASS from before a later change would still stand.
- **`<repo>` is the folder that holds `.goal/`,** never the judge's own folder or the git
  top level above it. A STATE line that names any other folder is an error, and the gate
  blocks the stop below the stop limit; running the judge again cannot clear it, so the
  user fixes the judge and re-arms. Every counted run happens in that folder, so
  `os.getcwd()` is it.
- **STATE needs a git repository with at least one commit.** Without one, `state` fails.
  Then the judge prints no STATE line (a note is fine, if it does not start with `STATE `)
  and goes on with its checks. Those runs stay fresh forever, even after a later commit.
  `arm-goal.sh` warns at arming when `state` fails in that folder. So commit first, then
  arm, and the judge prints its STATE line from the first run.
- **Keep the output short.** Print the failing checks, not every passing one. Claude Code
  shortens Bash output over about 30 KB, and the PASS line can be lost. A block shows only
  the last 12 lines.
- **Standard library only, and runnable under `python3 -I`.** The gate runs a leading
  `python3` or `python` with the interpreter pinned at arming and `-I`, so a judge cannot
  import a module that sits beside it, and `PYTHONPATH` is ignored. Any other first word
  runs with the hook's PATH.
- **Write nothing in the project outside `.goal/`.** A write there changes the
  fingerprint, so the judge's own runs are never fresh.
- **Finish within `MG_GATE_TIMEOUT_S`** (120 seconds unless set at arming). The gate kills a
  run that takes longer, and that run fails.
- **Name only the judge file, and files the guardrails freeze, in the command.** Arming
  pins the sha256 of every file the command names, and `arm-goal.sh` lists them on stderr.
  Write the judge before arming: a command that names no file that exists pins nothing,
  and `arm-goal.sh` warns.
  An edit to a pinned file blocks every stop until the stop limit, and the message says to
  restore it or re-arm (running the judge again cannot clear it). So never name a file the
  loop is meant to change.
- **After changing a judge, re-arm and start a new session.** The fingerprint leaves out
  `.goal/`, where judges live, so an edit to a judge does not make its earlier runs stale.
  A re-arm takes effect only in a new session, which starts with an empty record.
- **Track the files it reads.** The fingerprint sees an untracked file by name only. Run
  `git add -N` on new files the judge reads, or commit them.
- **Do not count on freshness for gitignored files.** The fingerprint does not see them at
  all. A judge that reads build output, results or logs rebuilds or checks them itself.

A minimal judge, run from the folder that holds `.goal/`, so `os.getcwd()` is the folder
its STATE line must name. `GATE` is the absolute path of make-goal's
`scripts/judge_gate.py`; for the installed skill, that is
`~/.claude/skills/make-goal/scripts/judge_gate.py` with `~` written out, since Python
does not expand `~` in that path. make-goal writes it in. A wrong path makes `state` fail,
so the judge prints no STATE line and its runs stay fresh forever.

```python
"""judge-auth-size.py: PASS when every file in src/auth is under 200 lines."""
import glob, os, subprocess, sys

GATE = "/path/to/make-goal/scripts/judge_gate.py"
REPO = os.getcwd()

def main():
    st = subprocess.run([sys.executable, "-I", GATE, "state", REPO], capture_output=True, text=True)
    if st.returncode == 0:
        print(st.stdout.strip())                     # first line: STATE <repo> <hex>
    else:                                            # no repo or no commit yet: no STATE line
        print("note: no STATE line (%s)" % (st.stderr.strip() or "judge_gate.py state failed"))
    checks = []
    files = sorted(glob.glob(os.path.join(REPO, "src/auth/*.py")))
    checks.append(("src/auth holds .py files", bool(files)))
    for f in files:
        with open(f, encoding="utf-8", errors="replace") as fh:
            n = sum(1 for _ in fh)
        checks.append(("%s has %d lines (under 200)" % (os.path.relpath(f, REPO), n), n < 200))
    failed = [name for name, ok in checks if not ok]
    for name in failed:                              # failing checks only: short output
        print("  failed: " + name)
    if failed:
        print("FAIL (%d of %d checks failed)" % (len(failed), len(checks)))
        return 1
    print("PASS (%d checks)" % len(checks))
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

Under a faithful agent the gate catches honest mistakes: a stale or misremembered PASS, a
judge run with another command, or a PASS a subagent relayed. It is not a wall: an agent
set on cheating could write its own session record or the gate's log.

## The draft page

The draft page is the last round (SKILL.md, Output step 1 lists what it holds). Write each
done_when item for a person to read, and keep the contract's own wording folded beneath
it. The contract stays written for agents; only the page is rewritten. For example:

| | |
|---|---|
| **Must be true** | The claims file is complete, and every claim says how we know it. |
| **Shown by** | The last turn prints the file with `cat`. |
| **Checked for** | goal and slug filled in · at least one claim · each claim tagged verified, inherited or inferred · verified and inherited claims carry evidence · verified evidence names something printed earlier |

Treat the guardrails the same way. The defaults are controls, and whatever the user sets
is exactly what gets written.

## The answer protocol

`scripts/serve.py` serves the page folder and writes what the page sends. The page:

- POSTs its whole state, as JSON, to `answers` (a relative URL) on every change, half a
  second after the last keystroke;
- sets `"done": true` and POSTs once more when the user presses Send; with
  `--until-sent`, the server then exits;
- GETs `answers.json` on load, keeps a copy in the browser too, and resumes from whichever
  is newer, so the user can stop and come back, on another device too;
- includes `readable`: the answers as plain text, card by card, with each chosen choice's
  label (not its id) and the comment. This is what you read when the round ends.

```json
{ "page": "<slug>-r2", "round": 2, "updated_at": "2026-12-14T22:41:46Z", "done": false,
  "answers": { "scope": { "choice": "wide", "comment": "as many as it takes" } },
  "readable": "## 1. How wide should the interview range?\n- answer: Wide\n- comment: as many as it takes" }
```

A small script that does all of this, for cards marked up as
`<section class="card" data-id="…" data-title="…">` with `<button data-choice="…">` choices
and a `<textarea data-comment>`, plus `#status`, `#send`, `#copy` and `#focus` elements.
Adapt it freely: a card may hold several choice groups, a slider, a ranking, or anything
else, as long as the state and `readable` carry it.

<!-- protocol-script:begin -->
```html
<script>
const PAGE = document.body.dataset.page, ROUND = +document.body.dataset.round;
const cards = [...document.querySelectorAll('.card')];
let state = { page: PAGE, round: ROUND, updated_at: null, done: false, answers: {} }, timer = 0;
const say = t => document.querySelector('#status').textContent = t;

function readable() {
  return cards.map((c, i) => {
    const a = state.answers[c.dataset.id] || {}, b = a.choice && c.querySelector(`[data-choice="${a.choice}"]`);
    return `## ${i + 1}. ${c.dataset.title}\n- answer: ${b ? b.textContent.trim() : '(none)'}\n- comment: ${a.comment || '(none)'}`;
  }).join('\n\n');
}
function paint() {
  for (const c of cards) {
    const a = state.answers[c.dataset.id] || {}, t = c.querySelector('[data-comment]');
    c.querySelectorAll('[data-choice]').forEach(b => b.setAttribute('aria-pressed', b.dataset.choice === a.choice));
    if (t && t !== document.activeElement) t.value = a.comment || '';
  }
}
async function save() {
  state.readable = readable();
  try {
    const r = await fetch('answers', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(state) });
    if (!r.ok) throw new Error(r.status);
    const j = await r.json(); say(`Saved ${j.at} to ${j.host}:${j.file}`); return true;
  } catch (e) { say(`Not saved (${e.message}). Your answers stay in this browser; use Copy as text.`); return false; }
}
function set(id, key, value) {
  (state.answers[id] ||= {})[key] = value;
  state.updated_at = new Date().toISOString();
  localStorage.setItem(PAGE, JSON.stringify(state));
  paint(); clearTimeout(timer); timer = setTimeout(save, 500);
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-choice]'); if (!b) return;
  const id = b.closest('.card').dataset.id, now = (state.answers[id] || {}).choice;
  set(id, 'choice', now === b.dataset.choice ? '' : b.dataset.choice);
});
document.addEventListener('input', e => {
  if (e.target.matches('[data-comment]')) set(e.target.closest('.card').dataset.id, 'comment', e.target.value);
});
document.querySelector('#send').onclick = async () => {
  clearTimeout(timer); state.done = true;
  if (await save()) say('Sent. You can go back to the conversation.'); else state.done = false;
};
document.querySelector('#copy').onclick = () => navigator.clipboard.writeText(readable()).then(() => say('Copied as text.'));

// Focus mode: light the card nearest the middle of the screen. CSS: body.focus .card:not(.lit) { opacity: .4 }
function light() {
  const mid = innerHeight * 0.42; let best = null, gap = Infinity;
  for (const c of cards) { const r = c.getBoundingClientRect(), d = r.top > mid ? r.top - mid : r.bottom < mid ? mid - r.bottom : 0; if (d < gap) { gap = d; best = c; } }
  cards.forEach(c => c.classList.toggle('lit', c === best));
}
addEventListener('scroll', () => requestAnimationFrame(light), { passive: true });
document.querySelector('#focus').onclick = () => document.body.classList.toggle('focus');

(async () => {   // resume from the newer of the server's copy and this browser's
  const there = await fetch('answers.json', { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null);
  const here = JSON.parse(localStorage.getItem(PAGE) || 'null');
  const best = [there, here].filter(s => s && s.page === PAGE).sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)))[0];
  if (best) state = best;
  paint(); light();
})();
</script>
```
<!-- protocol-script:end -->

The page's `<body>` carries `data-page="<slug>-r<n>"` and `data-round="<n>"`, so a new
round never resumes an old round's answers.

## Serving

Run, in the background, from the folder that holds `.goal/`:

```sh
python3 <this skill's directory>/scripts/serve.py .goal/<slug>.page --until-sent
# or: uv run <this skill's directory>/scripts/serve.py .goal/<slug>.page --until-sent
```

It takes port 8765, or the next free port above it, and prints a banner:

```
PORT 8766   serving /work/.goal/auth-refactor.page
  on this machine  http://localhost:8766/
  port forward     ssh -L 8766:localhost:8766 build-box.example.org   then open http://localhost:8766/
  public link      https://build-box.exe.xyz:8766/   (exe.dev: log in to the VM to open it)
  answers go to    /work/.goal/auth-refactor.page/answers.json
```

- **Port forwarding is the default.** It works from anywhere the user can ssh, and the
  banner always prints its line.
- **Use a public route when there is one.** The banner prints any link the host itself
  offers (today: an exe.dev VM's own HTTPS link, which only people who can log in to the VM
  can open). If a tunnel tool is installed (`cloudflared tunnel --url http://localhost:<port>`,
  `ngrok http <port>`), start it too and give its link, and say that anyone who has that
  link can open the page and answer. Never change a network's settings to get one.
- `--local` keeps the server on this machine only, with no public link.

Then tell the user, in the conversation, in a few lines: the port, every link, the ssh
line, and one line listing the round's questions. Put nothing else from the page in the
conversation.

The round ends when the server exits (the user pressed Send), or when the user says in the
conversation that they are done. Then stop the server if it is still running, read
`answers.json` (its `readable` field first), and move the round into `round-<n>/`. A card
left unanswered is not an answer, and silence is never agreement.

If no page can be served, or the user would rather answer in the conversation, ask the same
cards there instead, in the same order, a few at a time.
