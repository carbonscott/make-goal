#!/usr/bin/env bash
# lab.sh — run the checker-arming experiments yourself, against the real Claude Code.
#
#   lab.sh doctor                 check what is installed and where things will be written
#   lab.sh list                   every experiment: what it asks, what was predicted, what the take measured
#   lab.sh explain <id>           the contract, the exact /goal line, the hooks and the orchestrator's script; runs nothing
#   lab.sh basics                 three facts about /goal everything else rests on (about $0.20)
#   lab.sh run <id|A|B|C|D|all>…  run experiments with a live timeline (A4 costs about $0.06, all about $4)
#   lab.sh verdicts <id>          the checker's full reasons from your last run of <id>, and where the raw files are
#   lab.sh summary [take]         expected versus measured for your runs, or for the recorded take
#   lab.sh readback               re-derive your results from Claude Code's own files with jq and grep
#   lab.sh campaigns arm|launch|watch|stop    the two end-to-end campaigns through launch-tmux.sh (Opus, a few dollars)
#   lab.sh take                   the whole thing as one recorded take in tmux (about 20 minutes)
#
# Work folder: $PROOF_W (default ~/make-goal-lab). Nothing is written into this repository.
set -u
LAB=$(cd "$(dirname "$0")" && pwd); BIN=$LAB/bin
export PROOF_W=${PROOF_W:-$HOME/make-goal-lab}
export MG_SCRIPTS=${MG_SCRIPTS:-$(cd "$LAB/../../scripts" 2>/dev/null && pwd)}
export LANG=${LANG:-C.UTF-8}
mkdir -p "$PROOF_W"
ids()    { jq -r '.scenarios[].id' "$LAB/matrix.json"; }
expand() { for a in "$@"; do case $a in all) ids ;; [A-D]) ids | grep "^$a" ;; *) echo "$a" ;; esac; done; }
known()  { ids | grep -qx "$1" || { echo "no experiment called $1; see: lab.sh list" >&2; exit 1; }; }

cmd=${1:-help}; [ $# -gt 0 ] && shift
case $cmd in
doctor)
  note() { case $1 in (tmux) echo " (needed for campaigns and take)" ;; (asciinema) echo " (only for recording a take)" ;; (node) echo " (only for rebuilding the proof page)" ;; (*) echo " (required)" ;; esac; }
  for b in claude jq python3 tmux asciinema node; do
    if command -v $b >/dev/null; then printf '  %-10s %s\n' $b "$( { [ $b = tmux ] && tmux -V || $b --version; } 2>&1 | head -1 | cut -c1-50)"
    else printf '  %-10s missing%s\n' $b "$(note $b)"; fi
  done
  echo "  scripts    ${MG_SCRIPTS:-NOT FOUND, set MG_SCRIPTS to the scripts folder of make-goal}"
  for f in arm-goal.sh contract-hook.sh launch-tmux.sh; do [ -f "$MG_SCRIPTS/$f" ] || echo "             missing $f: check out the branch that has the prototype"; done
  echo "  work dir   $PROOF_W"
  echo "  The recorded take used Claude Code 2.1.346 on Linux. Other versions and macOS are untested."
  echo "  Headless runs pass --permission-mode and --allowedTools themselves, so your own settings do not matter."
  echo "  Campaigns start interactive sessions in $PROOF_W/demo: Claude Code will ask you to trust that folder once."
  ;;
list)
  jq -r '.scenarios[] | "\(.id)\t\(.repeats)\t\(.title)\t\(.expect_text)"' "$LAB/matrix.json" | while IFS=$'\t' read -r id n title exp; do
    printf '\033[1m%s\033[0m  %s  (%s run%s)\n      predicted: %s\n' "$id" "$title" "$n" "$([ "$n" = 1 ] || echo s)" "$exp"
    [ -f "$LAB/results/$id.json" ] && printf '      take:      %s → %s\n' "$(jq -r .measured "$LAB/results/$id.json")" "$(jq -r .verdict "$LAB/results/$id.json")"
  done
  echo "E   two real campaigns through launch-tmux.sh: lab.sh campaigns arm, then launch, then watch"
  ;;
explain) [ $# -ge 1 ] || { echo "usage: lab.sh explain <id>" >&2; exit 1; }; known "$1"; python3 "$BIN/scenario.py" --explain "$1" ;;
basics)  bash "$BIN/basics.sh" ;;
run)
  [ $# -ge 1 ] || { echo "usage: lab.sh run <id|A|B|C|D|all>…" >&2; exit 1; }
  for id in $(expand "$@"); do known "$id"; python3 "$BIN/scenario.py" "$id" || exit 1; echo; done
  echo "full checker reasons: lab.sh verdicts <id> · table: lab.sh summary"
  ;;
verdicts)
  [ $# -ge 1 ] || { echo "usage: lab.sh verdicts <id>" >&2; exit 1; }
  f=$PROOF_W/out/results/$1.json; [ -f "$f" ] || { echo "no run of $1 yet: lab.sh run $1" >&2; exit 1; }
  jq -r -f "$BIN/verdicts.jq" "$f"
  ;;
summary)  if [ "${1:-}" = take ]; then python3 "$BIN/summary.py" "$LAB/results"; else python3 "$BIN/summary.py"; fi ;;
readback) bash "$BIN/readback.sh" ;;
campaigns) bash "$BIN/campaigns.sh" "${1:-}" ;;
take)     bash "$BIN/start-take.sh" ;;
*) sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//' ;;
esac
