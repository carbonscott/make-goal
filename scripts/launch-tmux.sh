#!/usr/bin/env bash
# Start a make-goal campaign in its own tmux session, with Remote Control on.
# usage: launch-tmux.sh <slug> [permission-mode]
# Run from the folder that holds .goal/<slug>.json. The session is named
# goal-<slug>; attach with `tmux attach -t goal-<slug>`, or open the
# Remote Control session of the same name from claude.ai or the app.
# /goal mode (a .goal/<slug>.goal_line, or no line file): the first message is the /goal line, started
# once Claude shows "Goal set:". gate-only and timebox (a .goal/<slug>.start_line and no goal_line): the
# first message is the start line, started once Claude is working ("esc to interrupt"); then watchdog.py
# runs beside it in a window named watchdog (-d: Claude's window stays current), types into Claude's pane
# by its id and logs to .goal/<slug>.watchdog.log. There the pane runs bash -c "set -m; ..." as argv (whatever
# tmux's default-shell), so tmux names claude, not bash, as the pane's command (the watchdog quits on a shell).
# MG_TMUX_SOCKET=<name> uses a private tmux server (tmux -L), for tests; MG_WATCHDOG_IDLE_S -> --idle.
# Claude Code's folder-trust prompt is answered with Yes, once; MG_TRUST=ask leaves it to the user (exit 4).
# Exit codes: 0 started · 1 usage · 2 no tmux or claude (new modes: or python3/uv) · 3 session exists
#             4 waiting at the folder-trust prompt · 5 not confirmed in time · 6 started, no watchdog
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
wdbin=""; ready="Goal set:"
if [ ! -f ".goal/$slug.goal_line" ] && [ -f ".goal/$slug.start_line" ]; then   # gate-only or timebox
  [ -n "$settings" ] || { echo ".goal/$slug.settings.json is missing: re-run arm-goal.sh $slug" >&2; exit 1; }
  goal=$(cat ".goal/$slug.start_line"); ready="esc to interrupt"
  if command -v python3 >/dev/null || ! command -v uv >/dev/null; then wdbin=python3; py=(-I)
  else wdbin=uv; py=(run --quiet --no-project python -I); fi
  wd=("$(command -v "$wdbin" || echo "$wdbin")" "${py[@]}" "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/watchdog.py" "$slug" --started)
  [ -n "${MG_TMUX_SOCKET:-}" ] && wd+=(--socket "$MG_TMUX_SOCKET")
  [ -n "${MG_WATCHDOG_IDLE_S:-}" ] && wd+=(--idle "$MG_WATCHDOG_IDLE_S")
  fallback() { echo "Start it yourself instead: in $PWD run"; echo "  claude --settings $settings \"$goal\""
    echo "and, once it works, beside it in tmux from the same folder: $(printf '%q ' "${wd[@]}")--pane <its pane id>"; }
fi
for bin in tmux claude $wdbin; do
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
cmd="$(printf '%q ' "${args[@]}"); echo '[claude exited; shell kept open]'; exec bash"
run=("$cmd"); [ -z "$wdbin" ] || run=(bash -c "set -m; $cmd")   # job control: claude owns the pane's foreground
TMUX= LANG=${LANG:-C.UTF-8} "${T[@]}" new-session -d -s "$S" -x 160 -y 45 -c "$PWD" "${run[@]}" || exit 2
[ -z "$wdbin" ] || pane_id=$("${T[@]}" display -p -t "=$S:" '#{pane_id}')

# The /goal line (or the start line) is Claude's first message. Wait for Claude's "Goal set:" (or
# "esc to interrupt"). The folder-trust prompt comes first in a folder Claude Code has not seen: its
# cursor starts on "No, exit", so move down, press Enter only once the cursor is seen on Yes, and go on
# waiting. With MG_TRUST=ask, or when that does not clear the prompt, report it and leave it to the user.
trusted=""
for _ in $(seq 60); do
  sleep 1
  pane=$("${T[@]}" capture-pane -p -t "=$S:" 2>/dev/null) || break
  if grep -q "Yes, I trust this folder" <<<"$pane"; then
    if [ "${MG_TRUST:-yes}" != ask ] && [ -z "$trusted" ]; then
      trusted=1; "${T[@]}" send-keys -t "=$S:" Down; sleep 0.5
      if "${T[@]}" capture-pane -p -t "=$S:" 2>/dev/null | grep -q "❯ *Yes, I trust this folder"; then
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
    [ -z "$wdbin" ] || echo "Then start the watchdog in a new window of $S: $(printf '%q ' "${wd[@]}")--pane $pane_id"
    exit 4
  fi
  if grep -q "$ready" <<<"$pane"; then
    echo "Started $S in $PWD${mode:+ (permission mode: $mode)}."
    echo "  attach:         ${T[*]} attach -t $S"
    code=0
    if [ -n "$wdbin" ]; then
      log=".goal/$slug.watchdog.log"; n=$(cat "$log" 2>/dev/null | wc -l)
      "${T[@]}" new-window -d -t "=$S" -n watchdog -c "$PWD" "$(printf '%q ' "${wd[@]}" --pane "$pane_id")"
      for _ in $(seq 10); do tail -n +$((n + 1)) "$log" 2>/dev/null | grep -q " START " && break; sleep 0.5; done
      if tail -n +$((n + 1)) "$log" 2>/dev/null | grep -q " START "; then
        echo "  watchdog:       window watchdog of $S, watching Claude's pane $pane_id; log $PWD/$log"
      else
        code=6; p=$(cat ".goal/$slug.watchdog.lock" 2>/dev/null)
        if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then echo "  watchdog:       not started: another watchdog (pid $p) already runs for $slug"
        else echo "  watchdog:       did not start; run it yourself in $PWD: $(printf '%q ' "${wd[@]}")--pane $pane_id"; fi
      fi
    fi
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
    exit "$code"
  fi
done
echo "Could not confirm that $S started the campaign. Last screen:"
"${T[@]}" capture-pane -p -t "=$S:" 2>/dev/null | grep -v '^\s*$' | tail -8
[ -z "$wdbin" ] || echo "No watchdog runs; once Claude works, start it in a new window of $S: $(printf '%q ' "${wd[@]}")--pane $pane_id"
exit 5
