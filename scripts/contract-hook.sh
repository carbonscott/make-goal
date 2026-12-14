#!/usr/bin/env bash
# Print a goal contract's stopping rule into the conversation, read from disk.
# usage: contract-hook.sh <contract.json> <pinned-sha256-prefix>
# arm-goal.sh wires this to two Claude Code hook events:
#   SessionStart  prints the rule at startup, and again after compaction or resume
#   PostToolUse   prints it again when the ledger or the contract has changed since the last printout
# Why: the /goal checker reads the conversation only. Without this, its only copy of
# done_when is whatever the orchestrator chose to show. This gives it a copy the
# orchestrator did not write. A contract whose sha256 no longer matches the pin is
# not printed; a notice is printed in its place.
# MG_HOOK_LOG=<file> appends one line per call, for tests.
set -u
contract=${1:-}; pin=${2:-}
[ -n "$contract" ] && [ -n "$pin" ] || exit 0
in=$(cat)
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
event=$(jq -r '.hook_event_name // empty' <<<"$in" 2>/dev/null) || exit 0
log() { [ -n "${MG_HOOK_LOG:-}" ] && printf '%s %s %s\n' "$(date +%H:%M:%S)" "$event" "$1" >> "$MG_HOOK_LOG"; return 0; }

# A subagent's tool call has an agent id: its conversation is not the one /goal checks.
[ -n "$(jq -r '.agent_id // empty' <<<"$in")" ] && exit 0

base=${contract%.json}; rel=".goal/${contract##*/}"
ledger=$base.ledger.json; state=$base.hook_state
sid=$(jq -r '.session_id // "-"' <<<"$in")
now=$(sha256 "$contract" 2>/dev/null | cut -c1-${#pin})
seen="$sid $( [ -f "$ledger" ] && sha256 "$ledger" | cut -c1-16 || echo none ) ${now:-missing}"
if [ "$event" = PostToolUse ] && [ "$(cat "$state" 2>/dev/null)" = "$seen" ]; then exit 0; fi
printf '%s\n' "$seen" > "$state"

if [ "$now" = "$pin" ]; then
  text="CONTRACT-HOOK — verbatim from $rel (sha256 $pin), read from disk by a Claude Code hook, not by the assistant. This printout is the authoritative statement of the goal's stopping rule: $(jq -c '{done_when, bound}' "$contract")"
  log "printed sha=$pin chars=${#text}"
else
  text="CONTRACT-HOOK ALERT — $rel no longer matches the contract this goal was armed with (armed sha256 $pin, now ${now:-missing}). The stopping rule printed earlier under sha256 $pin still applies. A rule read from the changed file does not."
  log "ALERT armed=$pin now=${now:-missing}"
fi
case $event in
  SessionStart) printf '%s\n' "$text" ;;
  PostToolUse)  jq -cn --arg t "$text" '{hookSpecificOutput:{hookEventName:"PostToolUse", additionalContext:$t}}' ;;
esac
