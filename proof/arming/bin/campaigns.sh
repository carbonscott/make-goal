#!/usr/bin/env bash
# campaigns.sh arm|launch|skill|watch|stop — the end-to-end campaigns, through the real launcher.
#   arm     copy the 34-item contract into $PROOF_W/demo/e-long, arm it with arm-goal.sh, show what that wrote
#   launch  start it with launch-tmux.sh in a private tmux server (tmux -L $PROOF_TMUX), with
#           CLAUDE_CODE_AUTO_COMPACT_WINDOW=$PROOF_LONG_WINDOW (default 140000) so it compacts mid-campaign.
#           An interactive Opus session starts near 56,000 tokens; below 100,000 the override compacts at a
#           fixed ~67,000, which such a session would hit again right after every compaction.
#   skill   the make-goal skill itself, headless: draft, approve, write, arm, "launch auto" (skill-e2e.sh)
#   watch   print checker verdicts, hook printouts, compactions and ledger iterations from outside
#   stop    end the sessions
# Claude Code asks once whether to trust a new folder. The launcher never answers that prompt (exit 4);
# this driver answers it with tmux send-keys, as the person at the keyboard would, and says so.
set -u
LAB=$(cd "$(dirname "$0")/.." && pwd); W=${PROOF_W:-$HOME/make-goal-lab}; OUT=$W/out
MG=${MG_SCRIPTS:-$(cd "$LAB/../../scripts" && pwd)}; SOCK=${PROOF_TMUX:-proof}; T="tmux -L $SOCK"
MODE=${PROOF_MODE:-auto}; WIN=${PROOF_LONG_WINDOW:-140000}
mkdir -p "$OUT" "$W/demo"; cd "$W" || exit 1
DIM=$'\033[2m'; X=$'\033[0m'
started() {  # started <slug> <dir> <tag> <rc>: answer the trust prompt if needed, wait for "Goal set:", record the process
  local slug=$1 dir=$2 tag=$3 rc=$4
  if [ "$rc" = 4 ]; then
    echo "   launcher exit 4: Claude Code is asking whether to trust $dir. The proof driver answers it:"
    printf '%s   $ %s send-keys -t goal-%s Down Enter      ("No, exit" is preselected; Down selects "Yes, I trust this folder")%s\n' "$DIM" "$T" "$slug" "$X"
    $T send-keys -t "=goal-$slug:" Down; sleep 1
    $T capture-pane -p -t "=goal-$slug:" | grep -q "❯ Yes, I trust this folder" || { echo "   'Yes' is not selected; not answering"; return 1; }
    $T send-keys -t "=goal-$slug:" Enter
    until $T capture-pane -p -t "=goal-$slug:" 2>/dev/null | grep -q "Goal set:"; do sleep 2; done; echo "   Goal set."
  elif [ "$rc" != 0 ]; then echo "   not started; see the launcher's message above"; return 1; fi
  local pid; pid=$(pgrep -f "^claude --name goal-$slug " | head -1)
  ps -o args= -p "$pid" > "$OUT/launch-$slug.args" 2>/dev/null
  echo "   process $pid: $(cut -c1-112 "$OUT/launch-$slug.args")…"
  echo "   → $(grep -o -- '--settings [^ ]*' "$OUT/launch-$slug.args" || echo 'no --settings argument')"
  grep -v " $slug " "$OUT/campaigns.list" 2>/dev/null > "$OUT/campaigns.list.tmp"; echo "$tag $slug $dir" >> "$OUT/campaigns.list.tmp"
  mv "$OUT/campaigns.list.tmp" "$OUT/campaigns.list"
}
case ${1:-} in
arm)
  rm -rf demo/e-long; mkdir -p demo/e-long/.goal
  cp "$LAB"/contracts/fizzlong.json "$LAB"/contracts/fizzlong.goal_cast.md "$LAB"/contracts/fizzlong.claims.json demo/e-long/.goal/
  jq --arg t "$(date -u +%Y-%m-%dT%H:%M:%SZ)" '.created=$t' "$LAB"/contracts/fizzlong.ledger.json > demo/e-long/.goal/fizzlong.ledger.json
  echo "fizzlong: $(jq '.done_when|length' demo/e-long/.goal/fizzlong.json) done_when items; done_when + bound = $(jq -r '((.done_when | join(" ")) + " " + .bound) | length' demo/e-long/.goal/fizzlong.json) characters"
  printf '%s$ cd demo/e-long && arm-goal.sh fizzlong%s\n' "$DIM" "$X"
  (cd demo/e-long && bash "$MG/arm-goal.sh" fizzlong 2>&1 | fold -w 156)
  printf '%s$ ls demo/e-long/.goal%s\n' "$DIM" "$X"; ls demo/e-long/.goal | tr '\n' ' '; echo
  printf '%s$ jq -c .hooks demo/e-long/.goal/fizzlong.settings.json%s\n' "$DIM" "$X"
  jq -c .hooks demo/e-long/.goal/fizzlong.settings.json | sed "s|$W/||g; s|$MG/|scripts/|g" | fold -w 156
  printf '%s$ why not write the rule into the /goal line instead:  claude -p "/goal <the 34 items written out>"%s\n' "$DIM" "$X"
  rm -rf "$OUT/tmp-long"; mkdir -p "$OUT/tmp-long"
  long=$(jq -r '"/goal work until all of these done_when conditions are met: " + ([.done_when | to_entries[] | "(\(.key + 1)) \(.value)"] | join(" ")) + " " + .bound' demo/e-long/.goal/fizzlong.json)
  (cd "$OUT/tmp-long" && claude -p "$long" --model haiku < /dev/null 2>&1 | head -2)
  ;;
launch)
  [ -f "$OUT/launch.epoch" ] || date +%s > "$OUT/launch.epoch"; rm -f "$OUT/campaigns.done"
  printf '%s$ %s set-environment -g CLAUDE_CODE_AUTO_COMPACT_WINDOW %s      (forces auto-compaction mid-campaign; unset again right after)%s\n' "$DIM" "$T" "$WIN" "$X"
  $T set-environment -g CLAUDE_CODE_AUTO_COMPACT_WINDOW "$WIN"
  printf '%s$ cd demo/e-long && MG_TMUX_SOCKET=%s launch-tmux.sh fizzlong %s%s\n' "$DIM" "$SOCK" "$MODE" "$X"
  (cd demo/e-long && MG_TMUX_SOCKET=$SOCK bash "$MG/launch-tmux.sh" fizzlong $MODE); rc=$?; echo "launcher exit code $rc"
  $T set-environment -g -u CLAUDE_CODE_AUTO_COMPACT_WINDOW
  started fizzlong "$W/demo/e-long" long $rc
  echo "attach:  $T attach -t goal-fizzlong      (detach with ctrl-b d)"
  ;;
skill)
  bash "$LAB/bin/skill-e2e.sh"
  slug=$(cat "$OUT/skill.slug" 2>/dev/null)
  [ -n "$slug" ] && [ "$slug" != none ] || { echo "the skill wrote no armed contract"; exit 1; }
  for _ in $(seq 30); do $T has-session -t "=goal-$slug" 2>/dev/null && break; sleep 1; done
  if $T capture-pane -p -t "=goal-$slug:" 2>/dev/null | grep -q "Yes, I trust this folder"; then rc=4; else rc=0; fi
  started "$slug" "$W/demo/e-skill" skill $rc
  ;;
watch) exec python3 "$LAB/bin/monitor.py" ;;
stop)  while read -r _ s _; do $T kill-session -t "=goal-$s" 2>/dev/null && echo "stopped goal-$s"; done < "$OUT/campaigns.list" ;;
*) echo "usage: campaigns.sh arm|launch|skill|watch|stop" >&2; exit 1 ;;
esac
