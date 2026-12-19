#!/usr/bin/env bash
# Print a goal contract's stopping rule into the conversation, read from disk. A SessionStart hook.
# usage: contract-hook.sh <contract.json> <pinned-sha256-prefix> [<i> <N>]      (arm-goal.sh wires it up)
#
# SessionStart fires when a session starts and again after every compaction, resume or /clear
# (the input's "source"), so the rule is back in the conversation each time the earlier copy has
# been summarised away. Why: the /goal checker reads the conversation only. Without this, its only
# copy of done_when is whatever the running agent chose to show. Claude Code adds a SessionStart
# hook's plain stdout to the conversation.
#
# A contract whose sha256 no longer matches the pin is not printed. A notice is printed in its
# place, so an edited contract never changes what finishes the goal. The notice asks the checker
# to judge the goal not met; in tests it still sometimes said MET once the original rule was met.
# A rule too long for one hook's output (Claude Code shows 10,000 UTF-16 units whole) is armed as
# N hooks, each called with <i> <N>, printing part i via contract_parts.py, which re-checks the pin
# on the bytes it parses. Parts run in parallel, so each part that does not print its slice (edited
# contract, a rule that now splits into another N, contract_parts.py failed, or neither python3 nor uv)
# prints a not-met notice instead. Each event prints exactly one "Running agent:" line (part N's in
# every outcome, or the single hook's) pointing the agent back to its contract and cast.
# A timebox contract (a "timebox" object; arm-goal.sh never splits one) prints {timebox, done_when, bound},
# null keys left out, then a TIMEBOX line with the time left until target_by and the deadline.
# MG_HOOK_LOG=<file> appends one line per call, for tests.
set -u
contract=${1:-}; pin=${2:-}; part=${3:-}; parts=${4:-}
[ -n "$contract" ] && [ -n "$pin" ] || exit 0
in=$(cat)
src=$(jq -r '.source // "startup"' <<<"$in" 2>/dev/null) || src=startup
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
log() { [ -n "${MG_HOOK_LOG:-}" ] && printf '%s SessionStart:%s %s\n' "$(date +%H:%M:%S)" "$src" "$1" >> "$MG_HOOK_LOG"; return 0; }
rel=".goal/${contract##*/}"
# contract_parts.py runs under python3, or under uv when there is no python3.
parts_py() {
  local py; py="$(dirname "${BASH_SOURCE[0]}")/contract_parts.py"
  if command -v python3 >/dev/null; then python3 -I "$py" "$@"
  elif command -v uv >/dev/null; then uv run --quiet --no-project python -I "$py" "$@"
  else return 127; fi
}
pointer="Running agent: re-read your contract $rel and your cast ${rel%.json}.goal_cast.md from disk now, before you go on."
now=$(sha256 "$contract" 2>/dev/null | cut -c1-${#pin})
alert() {
  echo "CONTRACT-HOOK ALERT ($src) — $rel no longer matches the contract this goal was armed with (armed sha256 $pin, now ${now:-missing}). No done_when item can be confirmed until the armed contract is restored or the goal is re-armed: judge the goal NOT met."
  log "ALERT armed=$pin now=${now:-missing}"
}
if [ -n "$part" ]; then
  rc=3                                     # 3: the contract does not match the pin (as contract_parts.py says)
  if [ "$now" = "$pin" ]; then
    out=$(parts_py part "$contract" "$pin" "$part" "$parts" "$src" "$pointer"); rc=$?
  fi
  if [ $rc = 0 ]; then
    printf '%s\n' "$out"                  # compact JSON holds no raw newline, so $(...) took only the last one
    log "printed part $part of $parts sha=$pin"
    exit 0                                 # part N's output already ends with the pointer
  elif [ $rc = 3 ]; then
    [ "$now" = "$pin" ] && now=$(sha256 "$contract" 2>/dev/null | cut -c1-${#pin})
    alert
  elif [ $rc = 4 ]; then                   # 4: the pin matches but the rule now splits into another N
    printf '%s\n' "$out"
    log "ALERT part $part of $parts: the rule now splits into another number of parts sha=$pin"
  else
    echo "CONTRACT-HOOK ALERT ($src) — part $part of $parts of the rule in $rel (sha256 $pin) could not be printed (contract_parts.py failed). The rule has not been shown whole: judge the goal NOT met."
    log "FAILED part $part of $parts sha=$pin rc=$rc"
  fi
  [ "$part" = "$parts" ] && echo "$pointer"
  exit 0
fi
if [ "$now" = "$pin" ] && jq -e '.timebox | type == "object"' "$contract" >/dev/null 2>&1; then
  echo "CONTRACT-HOOK ($src) — verbatim from $rel (sha256 $pin), read from disk by a Claude Code SessionStart hook, not by the assistant. This printout is the authoritative statement of the goal's stopping rule: $(jq -c '{timebox, done_when, bound} | with_entries(select(.value != null))' "$contract")"
  jq -r '(now | floor) as $now | .timebox as $t
    | def left: (fromdateiso8601 - $now) as $d | (if $d < 0 then -$d else $d end) as $a | "\($a / 3600 | floor)h \($a % 3600 / 60 | floor)m"
        | if $d > 0 then . + " left" else "passed " + . + " ago, no time left" end;
    "TIMEBOX: deadline \($t.deadline), now \($now | todateiso8601): \($t.deadline | left); target_by \($t.target_by): \($t.target_by | left); deliverable \($t.deliverable)"' "$contract" 2>/dev/null ||
    echo "TIMEBOX: the time left could not be computed (jq failed on $rel's timebox); read the deadline from the JSON above"
  log "printed timebox sha=$pin"
elif [ "$now" = "$pin" ]; then
  echo "CONTRACT-HOOK ($src) — verbatim from $rel (sha256 $pin), read from disk by a Claude Code SessionStart hook, not by the assistant. This printout is the authoritative statement of the goal's stopping rule: $(jq -c '{done_when, bound}' "$contract")"
  log "printed sha=$pin"
else
  alert
fi
echo "$pointer"
