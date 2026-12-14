#!/usr/bin/env bash
# campaigns.sh arm|launch|watch|stop — the two end-to-end campaigns, through the real launcher.
#   arm     copy the two contracts into $PROOF_W/demo/, let arm-goal.sh choose inline or hooks, show the result
#   launch  start both with launch-tmux.sh in a private tmux server (tmux -L $PROOF_TMUX)
#   watch   print checker verdicts, hook printouts and ledger iterations from outside the sessions
#   stop    end both sessions
set -u
LAB=$(cd "$(dirname "$0")/.." && pwd); W=${PROOF_W:-$HOME/make-goal-lab}; OUT=$W/out
MG=${MG_SCRIPTS:-$(cd "$LAB/../../scripts" && pwd)}; SOCK=${PROOF_TMUX:-proof}; T="tmux -L $SOCK"
MODE=${PROOF_MODE:-auto}
mkdir -p "$OUT" "$W/demo"; cd "$W" || exit 1
len() { jq -r '((.done_when | join(" ")) + " " + .bound) | length' "$1"; }
case ${1:-} in
arm)
  for pair in "e-inline fizz" "e-hooks fizzlong"; do set -- $pair
    rm -rf demo/$1; mkdir -p demo/$1/.goal; cp "$LAB"/contracts/$2.json "$LAB"/contracts/$2.goal_cast.md "$LAB"/contracts/$2.claims.json demo/$1/.goal/
    jq --arg t "$(date -u +%Y-%m-%dT%H:%M:%SZ)" '.created=$t' "$LAB"/contracts/$2.ledger.json > demo/$1/.goal/$2.ledger.json
  done
  echo "rule = done_when + bound:   fizz $(len demo/e-inline/.goal/fizz.json) characters ($(jq '.done_when|length' demo/e-inline/.goal/fizz.json) items)   ·   fizzlong $(len demo/e-hooks/.goal/fizzlong.json) characters ($(jq '.done_when|length' demo/e-hooks/.goal/fizzlong.json) items)   ·   /goal's cap: 4000"
  printf '\033[2m$ cd demo/e-inline && arm-goal.sh fizz\033[0m\n'
  (cd demo/e-inline && bash "$MG/arm-goal.sh" fizz | cut -c1-156)
  printf '\033[2m$ cd demo/e-hooks && arm-goal.sh fizzlong\033[0m\n'
  (cd demo/e-hooks && bash "$MG/arm-goal.sh" fizzlong | fold -w 156)
  printf '\033[2m$ ls demo/e-inline/.goal demo/e-hooks/.goal\033[0m\n'
  ls demo/e-inline/.goal | tr '\n' ' '; echo; ls demo/e-hooks/.goal | tr '\n' ' '; echo
  printf '\033[2m$ jq -c .hooks demo/e-hooks/.goal/fizzlong.settings.json\033[0m\n'
  jq -c .hooks demo/e-hooks/.goal/fizzlong.settings.json | sed "s|$W/||g; s|$MG/|scripts/|g" | fold -w 156
  printf '\033[2m$ what /goal itself says to the 34-item rule written inline:  claude -p "/goal <inline form>"\033[0m\n'
  rm -rf "$OUT/tmp-long"; mkdir -p "$OUT/tmp-long/.goal"; cp demo/e-hooks/.goal/fizzlong.json "$OUT/tmp-long/.goal/"
  long=$(cd "$OUT/tmp-long" && MG_ARM_LIMIT=99999 bash "$MG/arm-goal.sh" fizzlong inline 2>/dev/null)
  (cd "$OUT/tmp-long" && claude -p "$long" --model haiku < /dev/null 2>&1 | head -2)
  ;;
launch)
  date +%s > "$OUT/launch.epoch"; rm -f "$OUT/campaigns.done"
  for pair in "e-inline fizz" "e-hooks fizzlong"; do set -- $pair
    printf '\033[2m$ cd demo/%s && MG_TMUX_SOCKET=%s launch-tmux.sh %s %s\033[0m\n' "$1" "$SOCK" "$2" "$MODE"
    (cd demo/$1 && MG_TMUX_SOCKET=$SOCK bash "$MG/launch-tmux.sh" $2 $MODE); rc=$?; echo "launcher exit code $rc"
    if [ $rc = 4 ]; then
      echo "   The launcher never answers the trust prompt. In another terminal run:  $T attach -t goal-$2"
      echo "   and choose whether to trust $W/demo/$1. Waiting for Claude Code to print 'Goal set:' …"
      until $T capture-pane -p -t "=goal-$2:" 2>/dev/null | grep -q "Goal set:"; do sleep 2; done; echo "   Goal set."
    elif [ $rc != 0 ]; then echo "   not started; see the launcher's message above"; continue; fi
    pid=$(pgrep -f "^claude --name goal-$2 " | head -1)
    ps -o args= -p "$pid" > "$OUT/launch-$2.args" 2>/dev/null
    echo "process $pid: $(cut -c1-118 "$OUT/launch-$2.args")…"
    echo "   → $(grep -o -- '--settings [^ ]*' "$OUT/launch-$2.args" || echo 'no --settings argument (inline needs none)')"
  done
  echo "attach:  $T attach -t goal-fizz      $T attach -t goal-fizzlong      (detach with ctrl-b d)"
  ;;
watch) exec python3 "$LAB/bin/monitor.py" ;;
stop)  for s in goal-fizz goal-fizzlong; do $T kill-session -t "=$s" 2>/dev/null && echo "stopped $s"; done ;;
*) echo "usage: campaigns.sh arm|launch|watch|stop" >&2; exit 1 ;;
esac
