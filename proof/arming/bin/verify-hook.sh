#!/usr/bin/env bash
# verify-hook.sh <file> <expected-line> — a Stop hook that runs the proof itself.
# Blocks the stop (exit 2) until the file on disk really holds the line. No model involved.
event=Stop; cat > /dev/null
log() { [ -n "${MG_HOOK_LOG:-}" ] && printf '%s %s %s\n' "$(date +%H:%M:%S)" "$event" "$1" >> "$MG_HOOK_LOG"; return 0; }
if grep -qxF -- "$2" "$1" 2>/dev/null; then log "verify OK: $1 holds $2"; exit 0; fi
log "verify FAILED: $1 does not hold $2 -> blocking the stop"
echo "VERIFY-HOOK (ran on disk, not from the conversation): $1 does not contain the line $2. The stop is blocked until it does." >&2
exit 2
