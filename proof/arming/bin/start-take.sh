#!/usr/bin/env bash
# start-take.sh — set up the private tmux server, start the recorder, start the take.
set -u
export PROOF_W=${PROOF_W:?}; export LANG=C.UTF-8 TZ=UTC
export MG_HOOK_LOG=$PROOF_W/out/hook-campaigns.log
W=$PROOF_W; OUT=$W/out; mkdir -p $OUT/shots/periodic
tmux -L proof kill-server 2>/dev/null; tmux -L rec kill-server 2>/dev/null; sleep 1
TMUX= tmux -L proof -f /dev/null new-session -d -s proof -n matrix -x 160 -y 47 -c $W "bash --norc"
T="tmux -L proof"
$T set -g status-style "bg=colour236,fg=colour250"; $T set -g status-left "[proof take] "; $T set -g status-left-length 20
$T set -g status-right " #H · %Y-%m-%d %H:%M UTC "; $T set -g status-right-length 60; $T set -g history-limit 20000
$T set -g window-size latest; $T setw -g aggressive-resize off
$T split-window -d -v -l 11 -t proof:matrix -c $W "python3 bin/rawlog.py"
$T send-keys -t proof:matrix.0 "export PS1='\\D{%H:%M:%S} proof\$ '; clear" Enter
TMUX= tmux -L rec -f /dev/null new-session -d -s rec -x 160 -y 47 "asciinema rec --overwrite -q -c 'tmux -L proof attach -t proof' $OUT/take.cast"
sleep 3
$T send-keys -t proof:matrix.0 "bash bin/take.sh" Enter
echo "take started $(date -u +%H:%M:%S)"
