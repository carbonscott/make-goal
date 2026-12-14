#!/usr/bin/env bash
# skill-e2e.sh — the make-goal skill itself, end to end, headless: interview → draft → approval →
# files written → checker armed (arm-goal.sh) → "launch auto" (launch-tmux.sh).
# The branch's SKILL.md is installed as a project skill, /make-goal-pr, in $PROOF_W/demo/e-skill, so
# the skill under test is this checkout's, not whatever ~/.claude/skills holds.
#   MG_SKILL_DIR   the checkout holding SKILL.md (default: this repository)
#   PROOF_NO_LAUNCH=1  approve and write, but do not launch (a rehearsal)
set -u
LAB=$(cd "$(dirname "$0")/.." && pwd); W=${PROOF_W:-$HOME/make-goal-lab}; OUT=$W/out
SKILL=${MG_SKILL_DIR:-$(cd "$LAB/../.." && pwd)}; SOCK=${PROOF_TMUX:-proof}
D=$W/demo/e-skill; mkdir -p "$OUT"
rm -rf "$D"; mkdir -p "$D/.claude/skills"; ln -s "$SKILL" "$D/.claude/skills/make-goal-pr"; cd "$D" || exit 1
B=$'\033[1m'; DIM=$'\033[2m'; X=$'\033[0m'
sid=""
turn() {  # turn <name> <prompt>: one headless turn of the same session; prints what the skill said
  local name=$1 prompt=$2
  printf '%s$ claude -p "%s"%s\n' "$DIM" "$prompt" "$X" | fold -w 156
  MG_TMUX_SOCKET=$SOCK claude -p "$prompt" ${sid:+--resume "$sid"} --model opus --permission-mode acceptEdits \
    --allowedTools "Bash,Read,Write,Edit,Glob,Grep" --output-format stream-json --verbose < /dev/null > "$OUT/skill-$name.jsonl" 2>/dev/null
  sid=$(jq -r 'select(.type=="system" and .subtype=="init") | .session_id' "$OUT/skill-$name.jsonl" | tail -1)
  jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="tool_use") | "  " + .name + ": " + ((.input.command // .input.file_path // "") | tostring | gsub("\n"; " "))' \
    "$OUT/skill-$name.jsonl" | cut -c1-156
  jq -r 'select(.type=="result") | .result' "$OUT/skill-$name.jsonl" > "$OUT/skill-$name.txt"
  printf '%s── what the skill said (%s, last 24 lines) ──%s\n' "$B" "$name" "$X"; tail -24 "$OUT/skill-$name.txt" | cut -c1-156
}
GOAL="/make-goal-pr Create fizz.py that defines fizzbuzz(n) (returns 'Fizz', 'Buzz', 'FizzBuzz' or str(n)) and test_fizz.py with at least 4 pytest test functions, and make \`python3 -m pytest -q\` pass. Proof: print \`grep -c '^def test_' test_fizz.py\` and the final line of the pytest run. Guardrail: only create or change fizz.py and test_fizz.py. Use the skill's defaults for everything else (delegation, claims file, iterations, guard). Draft the contract now; do not ask me questions."
turn 1-draft "$GOAL"
if ! grep -q "Delegation" "$OUT/skill-1-draft.txt"; then
  turn 1b-draft "Use your defaults for every open question and show the full draft with the Delegation block now."
fi
if [ -n "${PROOF_NO_LAUNCH:-}" ]; then turn 2-approve "Approved. Write it."; else turn 2-approve "Approved. Write it and launch auto."; fi
slug=$(ls .goal/*.goal_line 2>/dev/null | head -1 | xargs -r basename | sed 's/\.goal_line$//')
printf '%s── on disk ──%s\n' "$B" "$X"; ls -1 .goal | tr '\n' ' '; echo
[ -n "$slug" ] && printf 'pinned in the line: %s · sha256 of the contract now: %s\n' \
  "$(grep -o 'sha256 [0-9a-f]\{12\}' .goal/$slug.goal_line | cut -d' ' -f2)" "$(sha256sum .goal/$slug.json | cut -c1-12)"
echo "${slug:-none}" > "$OUT/skill.slug"; echo "$sid" > "$OUT/skill.session"
