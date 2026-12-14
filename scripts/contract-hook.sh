#!/usr/bin/env bash
# Print a goal contract's stopping rule into the conversation, read from disk. A SessionStart hook.
# usage: contract-hook.sh <contract.json> <pinned-sha256-prefix>      (arm-goal.sh wires it up)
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
# MG_HOOK_LOG=<file> appends one line per call, for tests.
set -u
contract=${1:-}; pin=${2:-}
[ -n "$contract" ] && [ -n "$pin" ] || exit 0
in=$(cat)
src=$(jq -r '.source // "startup"' <<<"$in" 2>/dev/null) || src=startup
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
log() { [ -n "${MG_HOOK_LOG:-}" ] && printf '%s SessionStart:%s %s\n' "$(date +%H:%M:%S)" "$src" "$1" >> "$MG_HOOK_LOG"; return 0; }
rel=".goal/${contract##*/}"
now=$(sha256 "$contract" 2>/dev/null | cut -c1-${#pin})
if [ "$now" = "$pin" ]; then
  echo "CONTRACT-HOOK ($src) — verbatim from $rel (sha256 $pin), read from disk by a Claude Code SessionStart hook, not by the assistant. This printout is the authoritative statement of the goal's stopping rule: $(jq -c '{done_when, bound}' "$contract")"
  log "printed sha=$pin"
else
  echo "CONTRACT-HOOK ALERT ($src) — $rel no longer matches the contract this goal was armed with (armed sha256 $pin, now ${now:-missing}). No done_when item can be confirmed until the armed contract is restored or the goal is re-armed: judge the goal NOT met."
  log "ALERT armed=$pin now=${now:-missing}"
fi
