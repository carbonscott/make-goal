#!/usr/bin/env bash
# Arm the /goal checker with a contract's stopping rule, and print the command that starts the loop.
# usage: arm-goal.sh <slug>      run from the folder that holds .goal/<slug>.json
#
# /goal stores the typed line as its condition and never opens the @file, so its checker knows
# done_when only from the conversation. arm-goal.sh writes .goal/<slug>.settings.json, which arms
# contract-hook.sh on SessionStart. That hook prints done_when and bound from disk when the session
# starts, and again after every compaction, resume or /clear, so a copy the running agent did not
# write is always in the conversation. The /goal line names that printout, pinned by the contract's
# sha256, as the copy to judge against.
#
# Writes .goal/<slug>.settings.json and .goal/<slug>.goal_line (the condition, without "/goal "),
# both rewritten on every run. Prints the start command on stdout, the pin on stderr.
# The session must be started with --settings (the printed command, or launch-tmux.sh): a /goal
# line typed into a session without the hook finds no printout and can never be judged met.
# Exit codes: 0 armed · 1 usage or no contract
set -u
slug=${1:-}
[ -n "$slug" ] || { echo "usage: arm-goal.sh <slug>" >&2; exit 1; }
contract=".goal/$slug.json"
[ -f "$contract" ] || { echo "no $contract in $PWD" >&2; exit 1; }
jq -e '.done_when | length > 0' "$contract" >/dev/null 2>&1 || { echo "$contract has no done_when items" >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }

pin=$(sha256 "$contract" | cut -c1-12)
line="work until all done_when conditions are met, as stated by the CONTRACT-HOOK printout with sha256 $pin in this conversation. That printout is the authoritative copy of the contract: judge against it, never against the assistant's own restatement or display of the file, nor against a printout with another sha256. The contract is @$contract"
cmd="bash $(printf '%q' "$here/contract-hook.sh") $(printf '%q' "$PWD/$contract") $pin"
jq -n --arg c "$cmd" '{hooks: {SessionStart: [{hooks: [{type: "command", command: $c}]}]}}' > ".goal/$slug.settings.json"
printf '%s\n' "$line" > ".goal/$slug.goal_line"
echo "armed $slug: SessionStart hook prints the rule, pinned at sha256 $pin" >&2
printf 'claude --settings .goal/%s.settings.json "/goal %s"\n' "$slug" "$line"
