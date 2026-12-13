#!/usr/bin/env bash
# The take: runs in the top pane of `tmux -L proof`, session proof, window matrix. One pass, no retries.
set -u
W=$PROOF_W; OUT=$W/out; MG=${MG_SCRIPTS:-/home/user/make-goal/scripts}; T="tmux -L proof"
CON=${PROOF_CONTRACTS:-$W/contracts}
IDS=${PROOF_SCEN:-$(jq -r '.scenarios[].id' $W/matrix.json | tr '\n' ' ')}
cd $W; mkdir -p $OUT/shots/periodic
chap()  { printf '%s\t%s\n' "$(date +%s.%N)" "$1" >> $OUT/chapters.tsv; }
snap()  { $T capture-pane -p -e -S - -E - -t proof:matrix.0 > $OUT/shots/$1.top.ansi; $T capture-pane -p -e -t proof:matrix.1 > $OUT/shots/$1.raw.ansi; date -u +%H:%M:%S > $OUT/shots/$1.time; }
fresh() { clear; $T clear-history -t proof:matrix.0; }
hd()    { printf '\033[1;37;44m %s \033[0m\n' "$1"; }
sh_()   { printf '\033[2m$ %s\033[0m\n' "$1"; }
title() { jq -r --arg i "$1" '.scenarios[] | select(.id==$i) | .title' $W/matrix.json; }

fresh; chap "Provenance, and the expectations written before the run"
hd "Proof take · arming /goal's checker · one pass, no retries"
echo "host $(hostname) · user $(whoami) · $(date -u '+%Y-%m-%d %H:%M:%S UTC') · Claude Code $(claude --version | cut -d' ' -f1)"
echo "make-goal @ $(git -C /home/user/make-goal log -1 --format='%h  %s')   $(git -C /home/user/make-goal status --short | wc -l) uncommitted file(s)"
(cd $MG && sha256sum arm-goal.sh contract-hook.sh launch-tmux.sh | awk '{print "   sha256 " substr($1,1,16) "  scripts/" $2}')
echo "expectations: sha256 $(sha256sum matrix.json | cut -c1-16)  matrix.json · $(jq '.scenarios|length' matrix.json) scenarios · $(jq '[.scenarios[].repeats]|add' matrix.json) headless runs · then 2 campaigns through the launcher"
jq -r '.scenarios[] | "  \(.id)  \(.title)  →  \(.expect_text)"' matrix.json | cut -c1-158
snap 00-provenance; sleep 6

for id in $IDS; do
  fresh; chap "$id · $(title $id)"
  python3 bin/scenario.py $id
  sleep 1; snap $id; sleep 3
done

fresh; chap "E · arm-goal.sh picks inline or hooks from the rule's length"
hd "E · the prototype end to end: arm-goal.sh → launch-tmux.sh → real interactive Claude Code"
for pair in "e-inline fizz" "e-hooks fizzlong"; do set -- $pair
  mkdir -p demo/$1/.goal; cp $CON/$2.json $CON/$2.goal_cast.md $CON/$2.claims.json demo/$1/.goal/
  jq --arg t "$(date -Iseconds)" '.created=$t' $CON/$2.ledger.json > demo/$1/.goal/$2.ledger.json
done
len() { jq -r '((.done_when | join(" ")) + " " + .bound) | length' "$1"; }
echo "rule = done_when + bound:   fizz $(len demo/e-inline/.goal/fizz.json) characters ($(jq '.done_when|length' demo/e-inline/.goal/fizz.json) items)   ·   fizzlong $(len demo/e-hooks/.goal/fizzlong.json) characters ($(jq '.done_when|length' demo/e-hooks/.goal/fizzlong.json) items)   ·   /goal's cap: 4000"
sh_ "cd demo/e-inline && arm-goal.sh fizz"
(cd demo/e-inline && bash $MG/arm-goal.sh fizz | cut -c1-156)
sh_ "cd demo/e-hooks && arm-goal.sh fizzlong"
(cd demo/e-hooks && bash $MG/arm-goal.sh fizzlong | fold -w 156)
sh_ "ls demo/e-inline/.goal demo/e-hooks/.goal"
ls demo/e-inline/.goal | tr '\n' ' '; echo; ls demo/e-hooks/.goal | tr '\n' ' '; echo
sh_ "jq -c .hooks demo/e-hooks/.goal/fizzlong.settings.json"
jq -c .hooks demo/e-hooks/.goal/fizzlong.settings.json | sed "s|$W/||g; s|/home/user/make-goal/||g" | fold -w 156
sh_ "what /goal itself says to the 34-item rule written inline:  claude -p \"/goal <inline form>\""
rm -rf $OUT/tmp-long; mkdir -p $OUT/tmp-long/.goal; cp demo/e-hooks/.goal/fizzlong.json $OUT/tmp-long/.goal/
long=$(cd $OUT/tmp-long && MG_ARM_LIMIT=99999 bash $MG/arm-goal.sh fizzlong inline 2>/dev/null)
(cd $OUT/tmp-long && claude -p "$long" --model haiku < /dev/null 2>&1 | head -2)
sleep 1; snap E0-arming; sleep 5

fresh; chap "E · launch-tmux.sh starts both campaigns"
date +%s > $OUT/launch.epoch
for pair in "e-inline fizz" "e-hooks fizzlong"; do set -- $pair
  sh_ "cd demo/$1 && MG_TMUX_SOCKET=proof launch-tmux.sh $2 auto"
  (cd demo/$1 && MG_TMUX_SOCKET=proof bash $MG/launch-tmux.sh $2 auto); echo "launcher exit code $?"
  pid=$(pgrep -f "^claude --name goal-$2 " | head -1)
  tr '\0' ' ' < /proc/$pid/cmdline > $OUT/launch-$2.args
  echo "process $pid: $(cut -c1-118 $OUT/launch-$2.args)…"
  echo "   → $(grep -o -- '--settings [^ ]*' $OUT/launch-$2.args || echo 'no --settings argument (inline needs none)')"
done
sleep 1; snap E1-launch; sleep 4

chap "E · both campaigns live (left: inline · right: hooks · bottom: outside monitor)"
$T set -t goal-fizz status-left "[goal-fizz · INLINE] "; $T set -t goal-fizzlong status-left "[goal-fizzlong · HOOKS] "
$T set -t goal-fizz status-left-length 30; $T set -t goal-fizzlong status-left-length 30
$T set -t goal-fizz status-right ""; $T set -t goal-fizzlong status-right ""
$T new-window -d -n campaigns -t proof: "TMUX= tmux -L proof attach -t goal-fizz"
$T split-window -d -h -t proof:campaigns "TMUX= tmux -L proof attach -t goal-fizzlong"
$T split-window -d -v -f -l 11 -t proof:campaigns "PROOF_W=$W LANG=C.UTF-8 python3 $W/bin/monitor.py"
$T select-window -t proof:campaigns
while [ ! -f $OUT/campaigns.done ]; do sleep 3; done
sleep 5; $T select-window -t proof:matrix

fresh; chap "Read-back by an independent script"
hd "Independent read-back: jq, grep, sha256sum, pytest against Claude Code's own files"
bash bin/readback.sh
sleep 1; snap R-readback; sleep 8

fresh; chap "Summary · expected versus measured"
hd "Summary · expected versus measured"
python3 bin/summary.py
sleep 1; snap S-summary; sleep 8
echo done > $OUT/take.done
