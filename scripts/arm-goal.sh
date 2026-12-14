#!/usr/bin/env bash
# Decide how the /goal checker gets a contract's stopping rule, and print the /goal line.
# usage: arm-goal.sh <slug> [auto|inline|hooks]     run from the folder that holds .goal/
#
# /goal stores the typed line as its condition and never opens the @file, so the checker
# knows done_when only from the conversation. Two ways to hand it an honest copy:
#   inline  the rule (done_when + bound) is written into the line itself. The harness
#           gives the checker that line on every check, and only the user can change it.
#           Needs the line to fit /goal's 4,000-character limit.
#   hooks   .goal/<slug>.settings.json arms contract-hook.sh, which prints the rule from
#           disk at session start and after each ledger change. The line names that
#           printout, pinned by sha256, as the authoritative copy. For rules too long
#           to inline; needs the session started with --settings (launch-tmux.sh does).
# auto (default) picks inline when it fits, hooks when it does not.
#
# Writes .goal/<slug>.goal_line (the condition, without "/goal ") and, in hooks mode,
# .goal/<slug>.settings.json. Prints the full /goal line on stdout, the choice on stderr.
# Exit codes: 0 armed · 1 usage, no contract, or inline asked for a rule that is too long
set -u
LIMIT=${MG_ARM_LIMIT:-4000}   # /goal's own cap; MG_ARM_LIMIT overrides it, for tests
slug=${1:-}; want=${2:-auto}
[ -n "$slug" ] || { echo "usage: arm-goal.sh <slug> [auto|inline|hooks]" >&2; exit 1; }
contract=".goal/$slug.json"
[ -f "$contract" ] || { echo "no $contract in $PWD" >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }

inline=$(jq -r --arg c "$contract" '
  "work until all of these done_when conditions are met: "
  + ([.done_when | to_entries[] | "(\(.key + 1)) \(.value)"] | join(" "))
  + " " + (.bound // "")
  + " These conditions are authoritative: judge against them, never against the assistant'"'"'s own restatement or display of the contract. The full contract, with the operating mode to follow, is @\($c)"' "$contract")
chars=$(jq -rn --arg s "$inline" '$s | length')

mode=$want
if [ "$want" = auto ]; then [ "$chars" -le "$LIMIT" ] && mode=inline || mode=hooks; fi
case $mode in
  inline)
    [ "$chars" -le "$LIMIT" ] || { echo "inline line is $chars characters, over /goal's $LIMIT; use hooks" >&2; exit 1; }
    line=$inline; rm -f ".goal/$slug.settings.json" ;;
  hooks)
    pin=$(sha256 "$contract" | cut -c1-12)
    line="work until all done_when conditions are met, as stated by the CONTRACT-HOOK printout with sha256 $pin in this conversation. That printout is the authoritative copy of the contract: judge against it, never against the assistant's own restatement or display of the file, nor against a printout with another sha256. The contract is @$contract"
    cmd="bash $(printf '%q' "$here/contract-hook.sh") $(printf '%q' "$PWD/$contract") $pin"
    jq -n --arg c "$cmd" '{hooks: {
        SessionStart: [{hooks: [{type: "command", command: $c}]}],
        PostToolUse:  [{matcher: "Bash|Write|Edit", hooks: [{type: "command", command: $c}]}]}}' \
      > ".goal/$slug.settings.json" ;;
  *) echo "unknown mode: $want" >&2; exit 1 ;;
esac
printf '%s\n' "$line" > ".goal/$slug.goal_line"
echo "armed $slug: $mode (inline form is $chars characters; limit $LIMIT)" >&2
printf '/goal %s\n' "$line"
