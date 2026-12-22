#!/usr/bin/env bash
# Start a make-goal campaign in its own tmux session, with Remote Control on.
# usage: launch-tmux.sh <slug> [permission-mode]
# Run from the folder that holds .goal/<slug>.json. The session is named
# goal-<slug>; attach with `tmux attach -t goal-<slug>`, or open the
# Remote Control session of the same name from claude.ai or the app.
# /goal mode (a .goal/<slug>.goal_line, or no line file): the first message is the /goal line, started
# once Claude shows "Goal set:". gate-only and timebox (a .goal/<slug>.start_line and no goal_line): the
# first message is the start line, started once the session's own hook has recorded its first turn in
# .goal/<slug>.turns.jsonl. There watchdog.py runs as hooks of the session, armed by arm-goal.sh, and logs to
# .goal/<slug>.watchdog.log. MG_WATCHDOG_IDLE_S, _STALE_S and _CLOSE_WAIT_S, when set here, are passed on to it.
# MG_TMUX_SOCKET=<name> uses a private tmux server (tmux -L), for tests.
# Claude Code's folder-trust prompt is answered with Yes, once; MG_TRUST=ask leaves it to the user (exit 4).
# Exit codes: 0 started · 1 usage, or not armed · 2 no tmux or claude · 3 session exists
#             4 waiting at the folder-trust prompt · 5 not confirmed in time
set -u
slug=${1:-}; mode=${2:-}
[ -n "$slug" ] || { echo "usage: launch-tmux.sh <slug> [permission-mode]" >&2; exit 1; }
contract=".goal/$slug.json"
goal="/goal work until all done_when conditions are met in @$contract"
[ -f "$contract" ] || { echo "no $contract in $PWD" >&2; exit 1; }
# Armed contract (arm-goal.sh has run): use its /goal line, and start Claude with its settings
# file so the SessionStart hook prints the rule. Unarmed contracts keep the plain line.
settings=".goal/$slug.settings.json"; [ -f "$settings" ] || settings=""
if [ -f ".goal/$slug.goal_line" ]; then
  [ -n "$settings" ] || { echo "$settings is missing: re-run arm-goal.sh $slug" >&2; exit 1; }
  goal="/goal $(cat ".goal/$slug.goal_line")"
fi
fallback() { echo "Start it yourself instead: run claude${settings:+ --settings $settings} in $PWD and enter"; echo "  $goal"; }
wd=""; turns=".goal/$slug.turns.jsonl"; envs=()
if [ ! -f ".goal/$slug.goal_line" ] && [ -f ".goal/$slug.start_line" ]; then   # gate-only or timebox
  grep -q "watchdog.py" "$settings" 2>/dev/null ||
    { echo ".goal/$slug.settings.json is missing or has no watchdog hooks: re-run arm-goal.sh $slug" >&2; exit 1; }
  goal=$(cat ".goal/$slug.start_line"); wd=1; before=$(cat "$turns" 2>/dev/null | wc -l)
  # env -u: tmux would hand on a value from the environment its server was first started in.
  for v in MG_WATCHDOG_IDLE_S MG_WATCHDOG_STALE_S MG_WATCHDOG_CLOSE_WAIT_S; do envs+=(-u "$v"); done
  for v in MG_WATCHDOG_IDLE_S MG_WATCHDOG_STALE_S MG_WATCHDOG_CLOSE_WAIT_S; do [ -z "${!v:-}" ] || envs+=("$v=${!v}"); done
  fallback() { echo "Start it yourself instead: in $PWD run"; echo "  claude --settings $settings \"$goal\""; }
fi
# The first message has started its first turn.
started() {
  if [ -n "$wd" ]; then tail -n +$((before + 1)) "$turns" 2>/dev/null | grep -q '"event": "UserPromptSubmit"'
  else grep -q "Goal set:" <<<"$pane"; fi
}
for bin in tmux claude; do
  command -v "$bin" >/dev/null || { echo "$bin not found on PATH."; fallback; exit 2; }
done

S="goal-$slug"
T=(tmux); [ -n "${MG_TMUX_SOCKET:-}" ] && T=(tmux -L "$MG_TMUX_SOCKET")
if "${T[@]}" has-session -t "=$S" 2>/dev/null; then
  echo "tmux session $S already exists; not starting a second campaign."
  echo "  attach: ${T[*]} attach -t $S"; fallback; exit 3
fi

args=(claude --name "$S" --remote-control "$S")
[ -n "$mode" ] && args+=(--permission-mode "$mode")
[ -n "$settings" ] && args+=(--settings "$settings")
args+=(-- "$goal")
[ ${#envs[@]} -eq 0 ] || args=(env "${envs[@]}" "${args[@]}")
cmd="$(printf '%q ' "${args[@]}"); echo '[claude exited; shell kept open]'; exec bash"
TMUX= LANG=${LANG:-C.UTF-8} "${T[@]}" new-session -d -s "$S" -x 160 -y 45 -c "$PWD" "$cmd" || exit 2

# The /goal line (or the start line) is Claude's first message. Wait until it has
# started. The folder-trust prompt comes first in a folder Claude Code has not seen: its
# cursor starts on "No, exit", so move down, press Enter only once the cursor is seen on Yes, and go on
# waiting. With MG_TRUST=ask, or when that does not clear the prompt, report it and leave it to the user.
trusted=""
for _ in $(seq 60); do
  sleep 1
  pane=$("${T[@]}" capture-pane -p -t "=$S:" 2>/dev/null) || break
  if grep -q "Yes, I trust this folder" <<<"$pane"; then
    if [ "${MG_TRUST:-yes}" != ask ] && [ -z "$trusted" ]; then
      trusted=1; "${T[@]}" send-keys -t "=$S:" Down; yes=""
      for _ in $(seq 20); do   # a busy machine can take seconds to redraw
        sleep 0.5; "${T[@]}" capture-pane -p -t "=$S:" 2>/dev/null | grep -q "❯ *Yes, I trust this folder" && { yes=1; break; }
      done
      if [ -n "$yes" ]; then
        "${T[@]}" send-keys -t "=$S:" Enter
        echo "Answered Claude Code's folder-trust prompt for $PWD with Yes (MG_TRUST=ask leaves it to you)."
        for _ in $(seq 20); do
          sleep 0.5; "${T[@]}" capture-pane -p -t "=$S:" 2>/dev/null | grep -q "Yes, I trust this folder" || break
        done
        continue
      fi
    fi
    echo "$S is waiting at Claude Code's folder-trust prompt for $PWD."
    echo "Attach (${T[*]} attach -t $S) and choose whether to trust it;"
    echo "if you trust it, the campaign starts on its own."
    exit 4
  fi
  if started; then
    echo "Started $S in $PWD${mode:+ (permission mode: $mode)}."
    echo "  attach:         ${T[*]} attach -t $S"
    [ -z "$wd" ] || echo "  watchdog:       runs as hooks of the session; log $PWD/.goal/$slug.watchdog.log"
    rc=""
    for _ in $(seq 15); do   # the Remote Control line follows "Goal set:"
      "${T[@]}" capture-pane -p -t "=$S:" 2>/dev/null | grep -q "remote-control is active" && { rc=1; break; }
      sleep 1
    done
    if [ -n "$rc" ]; then
      echo "  Remote Control: $S (active)"
    else
      echo "  Remote Control: not confirmed on screen; run /remote-control in the session"
    fi
    exit 0
  fi
done
echo "Could not confirm that $S started the campaign. Last screen:"
"${T[@]}" capture-pane -p -t "=$S:" 2>/dev/null | grep -v '^\s*$' | tail -8
exit 5
