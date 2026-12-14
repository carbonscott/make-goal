#!/usr/bin/env bash
# start-take.sh — set up the private tmux server, start the recorder if asciinema is installed, start the take.
# Watch it with:  tmux -L proof attach -t proof     The recording ends up in $PROOF_W/out/take.cast.
set -u
LAB=$(cd "$(dirname "$0")/.." && pwd); BIN=$LAB/bin
export PROOF_W=${PROOF_W:-$HOME/make-goal-lab} LANG=${LANG:-C.UTF-8} TZ=UTC
export MG_SCRIPTS=${MG_SCRIPTS:-$(cd "$LAB/../../scripts" && pwd)}
export MG_HOOK_LOG=$PROOF_W/out/hook-campaigns.log
export MG_SKILL_DIR=${MG_SKILL_DIR:-$(cd "$MG_SCRIPTS/.." && pwd)}
# PROOF_PY_BIN: a bin folder whose python3 has pytest, put first on PATH for every pane and session
[ -n "${PROOF_PY_BIN:-}" ] && export PATH=$PROOF_PY_BIN:$PATH
W=$PROOF_W; OUT=$W/out; mkdir -p "$OUT/shots/periodic" "$W/demo"
[ -e "$OUT/take.done" ] || [ -e "$OUT/chapters.tsv" ] && { echo "$OUT already holds a take; move it away first (mv $OUT $OUT.old)"; exit 1; }
tmux -L proof kill-server 2>/dev/null; tmux -L rec kill-server 2>/dev/null; sleep 1
TMUX= tmux -L proof -f /dev/null new-session -d -s proof -n matrix -x 160 -y 47 -c "$W" "bash --norc"
T="tmux -L proof"
$T set -g status-style "bg=colour236,fg=colour250"; $T set -g status-left "[proof take] "; $T set -g status-left-length 20
$T set -g status-right " #H · %Y-%m-%d %H:%M UTC "; $T set -g status-right-length 60; $T set -g history-limit 20000
$T set -g window-size latest; $T setw -g aggressive-resize off
$T split-window -d -v -l 11 -t proof:matrix -c "$W" "python3 $BIN/rawlog.py"
$T send-keys -t proof:matrix.0 "export PS1='\\D{%H:%M:%S} proof\$ '; clear" Enter
if command -v asciinema >/dev/null; then
  TMUX= tmux -L rec -f /dev/null new-session -d -s rec -x 160 -y 47 "asciinema rec --overwrite -q -c 'tmux -L proof attach -t proof' $OUT/take.cast"
  echo "recording to $OUT/take.cast (stop it with: tmux -L proof detach-client -s proof)"
else
  echo "asciinema not found: the take runs unrecorded"
fi
sleep 3
$T send-keys -t proof:matrix.0 "bash $BIN/take.sh" Enter
echo "take started $(date -u +%H:%M:%S) UTC · watch: tmux -L proof attach -t proof"
