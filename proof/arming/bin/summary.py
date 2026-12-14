#!/usr/bin/env python3
"""Print expected versus measured for every row, from out/results and out/campaigns.json."""
import glob, json, os
import sys
W = os.path.abspath(os.path.expanduser(os.environ.get("PROOF_W", "~/make-goal-lab")))
RES = sys.argv[1] if len(sys.argv) > 1 else os.path.join(W, "out", "results")     # pass a folder to print another take
col = {"PASS": "\033[32m", "FAIL": "\033[31m", "WARN": "\033[33m", "INFO": "\033[34m"}; X = "\033[0m"
print("\033[1m%-4s %-52s %-44s %s\033[0m" % ("id", "expected", "measured", "verdict"))
tot = {}
for f in sorted(glob.glob(os.path.join(RES, "[A-Z][0-9].json"))):
    r = json.load(open(f)); tot[r["verdict"]] = tot.get(r["verdict"], 0) + 1
    print("%-4s %-52s %-44s %s%s%s" % (r["id"], r["expected"][:52], r["measured"][:44], col[r["verdict"]], r["verdict"], X))
try:
    for c in json.load(open(os.path.join(os.path.dirname(RES) if len(sys.argv) < 2 else RES, "campaigns.json"))):
        print("%-4s %-52s %-44s %s%s%s" % ("E", f"campaign {c['slug']} ({c['tag']}) reaches MET",
              f"met={c['met']} checks={c['verdicts']} prints={c['hooks']} compactions={c.get('compactions', 0)}"[:44], col["PASS" if c["met"] else "FAIL"], "PASS" if c["met"] else "FAIL", X))
except FileNotFoundError:
    pass
print("\033[1mtotals:", " · ".join(f"{k} {v}" for k, v in sorted(tot.items())), "\033[0m")
cost = sum(json.load(open(f))["cost"] for f in glob.glob(os.path.join(RES, "[A-Z][0-9].json")))
print(f"matrix cost ${cost:.2f} over {sum(len(json.load(open(f))['runs']) for f in glob.glob(os.path.join(RES, '[A-Z][0-9].json')))} headless runs")
