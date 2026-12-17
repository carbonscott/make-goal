#!/usr/bin/env bash
# Arm the /goal checker with a contract's stopping rule, and print the command that starts the loop.
# usage: arm-goal.sh <slug>      run from the folder that holds .goal/<slug>.json
#
# /goal stores the typed line as its condition and never opens the @file, so its checker knows
# done_when only from the conversation. arm-goal.sh writes .goal/<slug>.settings.json, which arms
# contract-hook.sh on SessionStart. That hook prints done_when and bound from disk when the session
# starts, and again after every compaction, resume or /clear, so a copy the running agent did not
# write is always in the conversation. The /goal line names that printout, pinned by the contract's
# sha256, as the copy to judge against. Claude Code shows a hook's output whole only up to 10,000
# UTF-16 units, so a rule too long for one hook is armed as N hooks, one per part (contract_parts.py),
# and the /goal line says the printout comes in N parts.
#
# Writes .goal/<slug>.settings.json and .goal/<slug>.goal_line (the condition, without "/goal "),
# both rewritten on every run. Prints the start command on stdout, the pin on stderr.
# The settings file also sets disableAllHooks to false, which outranks the project's own settings files,
# so a disableAllHooks: true written there cannot switch off this hook or /goal's checks.
# The session must be started with --settings (the printed command, or launch-tmux.sh): a /goal
# line typed into a session without the hook finds no printout and can never be judged met.
# Exit codes: 0 armed · 1 usage, no contract, or a rule too long for one hook that could not be split
#             (neither python3 nor uv, or contract_parts.py failed)
set -u
slug=${1:-}
[ -n "$slug" ] || { echo "usage: arm-goal.sh <slug>" >&2; exit 1; }
contract=".goal/$slug.json"
[ -f "$contract" ] || { echo "no $contract in $PWD" >&2; exit 1; }
jq -e '.done_when | length > 0' "$contract" >/dev/null 2>&1 || { echo "$contract has no done_when items" >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
# contract_parts.py runs under python3, or under uv when there is no python3.
parts_py() {
  if command -v python3 >/dev/null; then python3 -I "$here/contract_parts.py" "$@"
  elif command -v uv >/dev/null; then uv run --quiet --no-project python -I "$here/contract_parts.py" "$@"
  else echo "arm-goal.sh: this rule is too long for one hook, and splitting it needs python3 or uv" >&2; return 1; fi
}

pin=$(sha256 "$contract" | cut -c1-12)
line="work until all done_when conditions are met, as stated by the CONTRACT-HOOK printout with sha256 $pin in this conversation. That printout is the authoritative copy of the contract: judge against it, never against the assistant's own restatement or display of the file, nor against a printout with another sha256. The contract is @$contract"
cmd="bash $(printf '%q' "$here/contract-hook.sh") $(printf '%q' "$PWD/$contract") $pin"
# One hook if its printout (longest source name) is at most 9,000 UTF-16 units, as contract_parts.py
# budgets a part, else one hook per part. jq counts here, so a rule that fits needs no Python.
# --arg, not stdin: jq -R reads stdin in 4 KiB chunks and miscounts a character cut between two.
# (An argument over 128 KiB fails, so fits is empty and the rule is split: it was far too long anyway.)
one=$(printf '{"source":"startup"}' | MG_HOOK_LOG= bash "$here/contract-hook.sh" "$PWD/$contract" "$pin")
pointer=${one##*$'\n'}
fits=$(jq -nr --arg o "$one"$'\n' '$o | [explode[] | if . > 65535 then 2 else 1 end] | add // 0 | if . <= 9000 then "yes" else "no" end' 2>/dev/null)
# Split mode is always 2 or more parts: contract_parts.py cuts a rule that fits one part in two (its
# JSON can spell a number shorter than jq's, 1.0 for 1.000), so a rule whose single printout would be
# too long is never armed as one hook.
if [ "$fits" != yes ]; then
  n=$(parts_py count "$PWD/$contract" "$pin" "$pointer") || exit 1
  [ "$n" -ge 2 ] 2>/dev/null || { echo "arm-goal.sh: contract_parts.py split this rule into '$n' parts, not 2 or more; not armed" >&2; exit 1; }
fi
if [ "$fits" = yes ]; then
  jq -n --arg c "$cmd" '{disableAllHooks: false, hooks: {SessionStart: [{hooks: [{type: "command", command: $c}]}]}}' > ".goal/$slug.settings.json"
  echo "armed $slug: SessionStart hook prints the rule, pinned at sha256 $pin" >&2
else
  cmds=(); for i in $(seq 1 "$n"); do cmds+=("$cmd $i $n"); done
  jq -n '{disableAllHooks: false, hooks: {SessionStart: [{hooks: [$ARGS.positional[] | {type: "command", command: .}]}]}}' --args "${cmds[@]}" > ".goal/$slug.settings.json"
  line="${line% The contract is @*} It is too long for one hook, so it comes in $n parts from $n SessionStart hooks, labelled part 1 of $n to part $n of $n, each with sha256 $pin: joined in order, the $n parts are the rule, and while any part is missing the rule has not been shown. The contract is @$contract"
  echo "armed $slug: $n SessionStart hooks print the rule in $n parts, pinned at sha256 $pin" >&2
fi
printf '%s\n' "$line" > ".goal/$slug.goal_line"
printf 'claude --settings .goal/%s.settings.json "/goal %s"\n' "$slug" "$line"
