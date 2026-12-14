#!/usr/bin/env python3
"""Follow Claude Code's own debug logs and print the goal-checker lines, unformatted, with the run id."""
import glob, os, sys, time
W = os.path.abspath(os.path.expanduser(os.environ.get("PROOF_W", "~/make-goal-lab"))); pos = {}
KEEP = ("Hooks: Querying model", "Hooks: Prompt hook condition", "source=hook_prompt")
print("\033[1mClaude Code's own debug log, filtered to the goal checker (raw lines; the prefix is the run id)\033[0m", flush=True)
while True:
    for f in sorted(glob.glob(os.path.join(W, "out", "debug", "*.log"))):
        try:
            with open(f, errors="replace") as fh:
                fh.seek(pos.get(f, 0))
                for ln in fh:
                    if any(k in ln for k in KEEP):
                        ln = ln.strip()
                        t = ln[11:19]; body = ln.split("Z ", 1)[-1]
                        if "source=hook_prompt" in body:
                            body = "[DEBUG] [API REQUEST] /v1/messages … source=hook_prompt   (the checker's own model call)"
                        print(f"{t} {os.path.basename(f)[:-4]:<6} │ {body}"[:158], flush=True)
                pos[f] = fh.tell()
        except FileNotFoundError:
            pass
    time.sleep(0.5)
