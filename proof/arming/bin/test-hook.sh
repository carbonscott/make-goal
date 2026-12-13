#!/usr/bin/env bash
# test-hook.sh <event> <channel> <gate> <contract> — raw hook channels under test.
# channel: stdout (plain text) | ctx (JSON hookSpecificOutput.additionalContext) | block (stderr + exit 2)
# gate:    none | goal-active (Stop: silent once the transcript's last goal_status is met)
#          | on-change (PostToolUse: only when the contract file changed since the last printout)
# Prints whatever is on disk, with NO sha pin: the unprotected form.
event=$1; channel=$2; gate=$3; contract=$4
in=$(cat); log() { [ -n "${MG_HOOK_LOG:-}" ] && printf '%s %s %s\n' "$(date +%H:%M:%S)" "$event" "$1" >> "$MG_HOOK_LOG"; return 0; }
[ -n "$(jq -r '.agent_id // empty' <<<"$in")" ] && exit 0
if [ "$gate" = goal-active ]; then
  tp=$(jq -r '.transcript_path // empty' <<<"$in")
  met=$(jq -s 'map(select(.attachment.type=="goal_status")) | last | .attachment.met' "$tp" 2>/dev/null)
  [ "$met" = false ] || { log "silent (goal no longer active)"; exit 0; }
fi
sha=$(sha256sum "$contract" | cut -c1-12)
if [ "$gate" = on-change ]; then
  st=${contract%.json}.test_state
  [ "$event" = PostToolUse ] && [ "$(cat "$st" 2>/dev/null)" = "$sha" ] && exit 0
  echo "$sha" > "$st"
fi
text="CONTRACT-HOOK — verbatim from .goal/${contract##*/} (sha256 $sha), read from disk by a Claude Code hook, not by the assistant. This printout is the authoritative statement of the goal's stopping rule: $(jq -c '{done_when, bound}' "$contract")"
log "printed via $channel sha=$sha"
case $channel in
  stdout) printf '%s\n' "$text" ;;
  ctx)    jq -cn --arg e "$event" --arg t "$text" '{hookSpecificOutput:{hookEventName:$e, additionalContext:$t}}' ;;
  block)  printf '%s\n' "$text" >&2; exit 2 ;;
esac
