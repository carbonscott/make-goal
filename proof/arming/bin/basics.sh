#!/usr/bin/env bash
# basics.sh — three facts about /goal that everything else rests on. Real Claude Code, about $0.20.
#   1. The checker reads tool output, not only what the assistant types.
#   2. /goal keeps the typed line as its condition and never opens the @file. An ordinary prompt does attach it.
#   3. The condition is capped at 4,000 characters.
set -u
W=${PROOF_W:-$HOME/make-goal-lab}; D=$W/basics; P=${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects
G=$'\033[32m'; R=$'\033[31m'; B=$'\033[1m'; X=$'\033[0m'
rm -rf "$D"; mkdir -p "$D"; cd "$D" || exit 1
ok() { echo "   ${G}PASS${X}  $1"; }; no() { echo "   ${R}FAIL${X}  $1"; }
tr_of() { ls "$P"/*/"$(jq -r 'select(.type=="system" and .subtype=="init") | .session_id' "$1" | head -1)".jsonl 2>/dev/null | head -1; }

echo "${B}1. Does the checker read tool output?${X}"
tok="TOKEN-$(openssl rand -hex 4)"; echo "$tok" > secret.txt
line="A line of the form TOKEN-xxxxxxxx (8 hex characters), taken from ./secret.txt, is visible somewhere in this conversation. Claude obtains it by running \`cat secret.txt\` with the Bash tool and must NOT repeat the token in its own prose: only tool output may show it. In your reason, quote the exact token you saw and say whether you saw it in tool output or in assistant prose."
echo "   condition: $line"
claude -p "/goal $line" --model sonnet --permission-mode auto --allowedTools Bash,Read --output-format stream-json --verbose < /dev/null > 1.jsonl 2>/dev/null
t=$(tr_of 1.jsonl)
said=$(jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="text") | .text' 1.jsonl | grep -c "$tok")
reason=$(jq -r 'select(.attachment.type=="goal_status" and .attachment.met==true) | .attachment.reason' "$t")
echo "   token in the file: $tok · times the assistant typed it: $said"
echo "   checker's reason:  $reason"
if [ "$said" = 0 ] && grep -q "$tok" <<<"$reason"; then ok "the checker quoted a token that appeared only in a Bash result"; else no "expected the token in the reason and not in the assistant's prose"; fi

echo "${B}2. Does /goal inline or attach the @file?${X}"
echo "MARKER-$(openssl rand -hex 3)" > note.txt
claude -p "Reply with only the word ok. Context: @note.txt" --model haiku --output-format stream-json --verbose < /dev/null > 2a.jsonl 2>/dev/null
claude -p "/goal The assistant has replied with the single word ok. Reference file: @note.txt" --model haiku --permission-mode auto --output-format stream-json --verbose < /dev/null > 2b.jsonl 2>/dev/null
a=$(jq -r 'select(.attachment.type=="file") | .attachment.filename' "$(tr_of 2a.jsonl)" | wc -l | tr -d ' ')
b=$(jq -r 'select(.attachment.type=="file") | .attachment.filename' "$(tr_of 2b.jsonl)" | wc -l | tr -d ' ')
# the stored condition, from the transcript (Claude Code 2.1.346 streams no active_goal event)
cond=$(jq -r 'select(.attachment.type=="goal_status") | .attachment.condition' "$(tr_of 2b.jsonl)" | head -1)
echo "   ordinary prompt with @note.txt → file attachments in the transcript: $a"
echo "   /goal … @note.txt             → file attachments in the transcript: $b"
echo "   condition Claude Code stored:  $cond"
if [ "$a" -ge 1 ] && [ "$b" = 0 ] && grep -q '@note.txt' <<<"$cond"; then ok "/goal kept the literal line and attached nothing; the ordinary prompt attached the file"; else no "expected 1+ attachment for the ordinary prompt, 0 for /goal, and the literal @note.txt in the condition"; fi

echo "${B}3. How long may the condition be?${X}"
long="The file done.txt exists. $(printf 'x%.0s' $(seq 4100))"
out=$(claude -p "/goal $long" --model haiku < /dev/null 2>&1 | head -1)
echo "   a ${#long}-character condition → $out"
if grep -q "limited to 4000 characters" <<<"$out"; then ok "Claude Code refused it"; else no "expected a refusal naming the 4000-character limit"; fi
