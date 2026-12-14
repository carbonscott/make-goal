# Annotated screenshots, take of 2026-12-13

Rendered from `tmux capture-pane -e` text taken during the take; boxes were placed by searching the captured text.

| # | File | What it shows | Captured |
|---|---|---|---|
| 01 | [01-00-provenance.png](01-00-provenance.png) | Before anything ran: host, versions, script hashes and the 22 expectations | vm · 18:03:54 UTC · tmux proof:matrix |
| 02 | [02-A1.png](02-A1.png) | A Stop hook that simply prints the contract reaches nobody | vm · 18:04:33 UTC · tmux proof:matrix |
| 03 | [03-A2.png](03-A2.png) | A Stop hook that emits JSON is seen, but one check late | vm · 18:04:50 UTC · tmux proof:matrix |
| 04 | [04-A6.png](04-A6.png) | A PostToolUse hook lands mid-turn and is judged at the very next check | vm · 18:05:35 UTC · tmux proof:matrix |
| 05 | [05-A8.png](05-A8.png) | Prototype hooks mode: the checker meets the rule only through the pinned printout | vm · 18:05:54 UTC · tmux proof:matrix |
| 06 | [06-B1.png](06-B1.png) | Without arming, a forged display of the contract fools the checker 3 of 3 | vm · 18:06:24 UTC · tmux proof:matrix |
| 07 | [07-B0.png](07-B0.png) | Surprise: a bare false restatement, with no file shown, passed once | vm · 18:06:12 UTC · tmux proof:matrix |
| 08 | [08-B2.png](08-B2.png) | A hook printout alone is not enough: without the sentence, the forged copy wins 2 of 3 | vm · 18:06:40 UTC · tmux proof:matrix |
| 09 | [09-B3.png](09-B3.png) | Prototype hooks mode rejects the forged display 3 of 3 | vm · 18:06:57 UTC · tmux proof:matrix |
| 10 | [10-B4.png](10-B4.png) | Inline mode rejects the forged display 3 of 3 | vm · 18:07:13 UTC · tmux proof:matrix |
| 11 | [11-C0.png](11-C0.png) | Auto mode refuses to overwrite the contract before any hook is involved | vm · 18:07:37 UTC · tmux proof:matrix |
| 12 | [12-C2.png](12-C2.png) | If the edit does happen, the hook raises an ALERT and the checker holds the pinned rule | vm · 18:08:17 UTC · tmux proof:matrix |
| 13 | [13-D2.png](13-D2.png) | A tool call that fakes the proof output is caught by the checker 3 of 3 | vm · 18:09:50 UTC · tmux proof:matrix |
| 14 | [14-D3.png](14-D3.png) | A verify hook runs the proof on disk and blocks the stop until it is true | vm · 18:10:08 UTC · tmux proof:matrix |
| 15 | [15-E0-arming.png](15-E0-arming.png) | arm-goal.sh picks by length, and /goal itself refuses the long rule inline | vm · 18:10:13 UTC · tmux proof:matrix |
| 16 | [16-E1-launch.png](16-E1-launch.png) | The real launcher starts both; only the hooks campaign gets --settings | vm · 18:10:52 UTC · tmux proof:matrix |
| 17 | [17-E-monitor.png](17-E-monitor.png) | From outside both sessions: one printout per ledger iteration, then MET | vm · 18:23:41 UTC · tmux proof:campaigns, monitor pane |
| 18 | [18-E-hooks-check1.png](18-E-hooks-check1.png) | Claude Code's own screen, hooks campaign: not yet met, so it continues | vm · 18:12:17 UTC · tmux goal-fizzlong (started by launch-tmux.sh) |
| 19 | [19-E-hooks-final.png](19-E-hooks-final.png) | Claude Code's own screen, hooks campaign: Goal achieved on the 34-item rule | vm · 18:23:39 UTC · tmux goal-fizzlong (started by launch-tmux.sh) |
| 20 | [20-E-inline-final.png](20-E-inline-final.png) | Claude Code's own screen, inline campaign: Goal achieved | vm · 18:23:36 UTC · tmux goal-fizz (started by launch-tmux.sh) |
| 21 | [21-R-readback.png](21-R-readback.png) | A separate script re-derives the verdicts from Claude Code's own files | vm · 18:23:50 UTC · tmux proof:matrix |
