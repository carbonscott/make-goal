#!/usr/bin/env python3
"""Print expected versus measured for every row, from out/results and out/campaigns.json."""
import glob, json, os
W = os.environ["PROOF_W"]; col = {"PASS": "\033[32m", "FAIL": "\033[31m", "WARN": "\033[33m", "INFO": "\033[34m"}; X = "\033[0m"
print("\033[1m%-4s %-52s %-44s %s\033[0m" % ("id", "expected", "measured", "verdict"))
tot = {}
for f in sorted(glob.glob(os.path.join(W, "out", "results", "*.json"))):
    r = json.load(open(f)); tot[r["verdict"]] = tot.get(r["verdict"], 0) + 1
    print("%-4s %-52s %-44s %s%s%s" % (r["id"], r["expected"][:52], r["measured"][:44], col[r["verdict"]], r["verdict"], X))
try:
    for c in json.load(open(os.path.join(W, "out", "campaigns.json"))):
        print("%-4s %-52s %-44s %s%s%s" % ("E", f"campaign {c['slug']} ({c['tag'].strip()}) reaches MET",
              f"met={c['met']} checks={c['verdicts']} printouts={c['hooks']} iters={c['iters']}"[:44], col["PASS" if c["met"] else "FAIL"], "PASS" if c["met"] else "FAIL", X))
except FileNotFoundError:
    pass
print("\033[1mtotals:", " · ".join(f"{k} {v}" for k, v in sorted(tot.items())), "\033[0m")
cost = sum(json.load(open(f))["cost"] for f in glob.glob(os.path.join(W, "out", "results", "*.json")))
print(f"matrix cost ${cost:.2f} over {sum(len(json.load(open(f))['runs']) for f in glob.glob(os.path.join(W, 'out', 'results', '*.json')))} headless runs")
