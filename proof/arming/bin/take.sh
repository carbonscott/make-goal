#!/usr/bin/env bash
# The recorded take: runs in the top pane of `tmux -L proof`, session proof, window matrix. One pass, no retries.
# start-take.sh sets it up. PROOF_SCEN="A4 B1" limits the matrix; PROOF_SKIP_CAMPAIGNS=1 leaves the campaigns out.
set -u
LAB=$(cd "$(dirname "$0")/.." && pwd); BIN=$LAB/bin; W=${PROOF_W:-$HOME/make-goal-lab}; OUT=$W/out
MG=${MG_SCRIPTS:-$(cd "$LAB/../../scripts" && pwd)}; T="tmux -L proof"; export PROOF_W=$W MG_SCRIPTS=$MG PROOF_TMUX=proof
SK=${MG_SKILL_DIR:-$(cd "$MG/.." && pwd)}; export MG_SKILL_DIR=$SK
IDS=${PROOF_SCEN:-$(jq -r '.scenarios[].id' "$LAB/matrix.json" | tr '\n' ' ')}
cd "$W" || exit 1; mkdir -p "$OUT/shots/periodic"
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
chap()  { printf '%s\t%s\n' "$(date +%s)" "$1" >> "$OUT/chapters.tsv"; }
snap()  { $T capture-pane -p -e -S - -E - -t proof:matrix.0 > "$OUT/shots/$1.top.ansi"; $T capture-pane -p -e -t proof:matrix.1 > "$OUT/shots/$1.raw.ansi"; date -u +%H:%M:%S > "$OUT/shots/$1.time"; }
fresh() { clear; $T clear-history -t proof:matrix.0; }
hd()    { printf '\033[1;37;44m %s \033[0m\n' "$1"; }
title() { jq -r --arg i "$1" '.scenarios[] | select(.id==$i) | .title' "$LAB/matrix.json"; }

fresh; chap "Provenance, and the expectations written before the run"
hd "Proof take · SessionStart-only arming of /goal's checker · one pass, no retries"
echo "host $(hostname) · user $(whoami) · $(date -u '+%Y-%m-%d %H:%M:%S UTC') · Claude Code $(claude --version | cut -d' ' -f1) · python3 $(python3 --version | cut -d' ' -f2) with $(python3 -m pytest --version 2>&1 | head -1)"
echo "make-goal @ $(git -C "$SK" log -1 --format='%h  %s' | cut -c1-90)   $(git -C "$SK" status --short | wc -l | tr -d ' ') uncommitted file(s)"
(cd "$MG" && sha256 arm-goal.sh contract-hook.sh launch-tmux.sh ../SKILL.md | awk '{sub(/^\.\.\//, "", $2); print "   sha256 " substr($1,1,16) "  " ($2 == "SKILL.md" ? "" : "scripts/") $2}')
echo "expectations: sha256 $(sha256 "$LAB/matrix.json" | cut -c1-16)  matrix.json, committed $(git -C "$LAB" log -1 --format='%h at %ad' --date=format:'%H:%M UTC' -- matrix.json) · $(jq '.scenarios|length' "$LAB/matrix.json") scenarios · $(jq '[.scenarios[].repeats]|add' "$LAB/matrix.json") headless runs · then 2 campaigns"
jq -r '.scenarios[] | "  \(.id)  \(.title)  →  \(.expect_text)"' "$LAB/matrix.json" | cut -c1-158
snap 00-provenance; sleep 6

fresh; chap "Basics: three facts about /goal everything rests on"
hd "Basics: three facts about /goal that everything else rests on"
bash "$BIN/basics.sh"
sleep 1; snap 01-basics; sleep 4

for id in $IDS; do
  fresh; chap "$id · $(title $id)"
  python3 "$BIN/scenario.py" $id
  sleep 1; snap $id; sleep 3
done

if [ -z "${PROOF_SKIP_CAMPAIGNS:-}" ]; then
  date +%s > "$OUT/launch.epoch"
  fresh; chap "E · the skill end to end: draft, approval, files, arming, launch"
  hd "E · /make-goal from this branch, headless: draft → approval → files → arm-goal.sh → launch auto"
  bash "$BIN/campaigns.sh" skill
  sleep 1; snap E0-skill; sleep 4

  fresh; chap "E · arm-goal.sh arms the 34-item contract"
  hd "E · the 34-item contract: arm-goal.sh, then launch-tmux.sh with auto-compaction forced"
  bash "$BIN/campaigns.sh" arm
  sleep 1; snap E1-arming; sleep 4
  chap "E · launch-tmux.sh starts it with auto-compaction forced"
  bash "$BIN/campaigns.sh" launch
  sleep 1; snap E2-launch; sleep 4

  slug=$(cat "$OUT/skill.slug")
  chap "E · both campaigns live (left: skill-written · right: 34 items, compaction forced · bottom: outside monitor)"
  for s in "goal-$slug:SKILL-WRITTEN CONTRACT" "goal-fizzlong:34 ITEMS · COMPACTION FORCED"; do
    n=${s%%:*}; $T set -t "$n" status-left "[$n · ${s#*:}] "; $T set -t "$n" status-left-length 60; $T set -t "$n" status-right ""
  done
  $T new-window -d -n campaigns -t proof: "TMUX= tmux -L proof attach -t goal-$slug"
  $T split-window -d -h -t proof:campaigns "TMUX= tmux -L proof attach -t goal-fizzlong"
  $T split-window -d -v -f -l 11 -t proof:campaigns "PROOF_W=$W PROOF_TMUX=proof PROOF_CAMPAIGNS=2 LANG=C.UTF-8 python3 $BIN/monitor.py | tee $OUT/shots/E-monitor.log"
  $T select-window -t proof:campaigns
  while [ ! -f "$OUT/campaigns.done" ]; do sleep 3; done
  $T capture-pane -p -e -S - -t proof:campaigns.2 > "$OUT/shots/E-monitor.ansi"
  sleep 5; $T select-window -t proof:matrix
fi

fresh; chap "Read-back by an independent script"
hd "Independent read-back: jq, grep, sha256sum, pytest against Claude Code's own files"
bash "$BIN/readback.sh"
sleep 1; snap R-readback; sleep 8

fresh; chap "Summary · expected versus measured"
hd "Summary · expected versus measured"
python3 "$BIN/summary.py"
sleep 1; snap S-summary; sleep 8
echo done > "$OUT/take.done"
