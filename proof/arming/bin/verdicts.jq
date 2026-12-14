# The checker's full reasons for one experiment's runs (lab.sh verdicts <id>).
"\(.id) · \(.title)\n  expected: \(.expected)\n  measured: \(.measured) → \(.verdict)\n",
(.runs[] |
  "── \(.run)   checker verdicts: \([.verdicts[] | if . then "MET" else "NOT MET" end] | join(", "))",
  ((.reasons // []) | to_entries[] | "   check \(.key + 1): \(.value)"),
  "   transcript (Claude Code's own record): \(.transcript)",
  "   debug log:  \(.debug_log // "-")",
  "   run folder: \(.folder // "-")\n")
