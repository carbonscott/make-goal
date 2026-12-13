#!/usr/bin/env python3
"""Watch the two launcher-started campaigns from outside: read Claude Code's transcripts and the
ledger files, print checker verdicts, hook printouts and iterations, and snapshot the TUI panes."""
import glob, json, os, subprocess, sys, time
W = os.environ["PROOF_W"]; OUT = os.path.join(W, "out"); T = ["tmux", "-L", "proof"]
CAMP = [dict(tag="inline", slug="fizz", dir=os.path.join(W, "demo", "e-inline"), col="\033[36m"),
        dict(tag="hooks ", slug="fizzlong", dir=os.path.join(W, "demo", "e-hooks"), col="\033[35m")]
X = "\033[0m"; start = time.time()
LAUNCH = float(open(os.path.join(OUT, "launch.epoch")).read())
def say(c, tag, text, color=None):
    line = f"{time.strftime('%H:%M:%S')} [{c['tag']}] {tag:<9} {text}".replace("\n", " ")
    print((color or c["col"]) + line[:157] + X, flush=True)
def snap(name, c):
    time.sleep(2.5)
    with open(os.path.join(OUT, "shots", name + ".ansi"), "w") as f:
        subprocess.run(T + ["capture-pane", "-p", "-e", "-t", f"=goal-{c['slug']}:"], stdout=f)
    open(os.path.join(OUT, "shots", name + ".time"), "w").write(time.strftime("%H:%M:%S", time.gmtime()))
def transcript(c):
    g = glob.glob(os.path.expanduser("~/.claude/projects/*" + os.path.basename(W) + "-demo-" + os.path.basename(c["dir"]) + "/*.jsonl"))
    g = [f for f in g if os.path.getmtime(f) >= LAUNCH - 5]
    return max(g, key=os.path.getmtime) if g else None
for c in CAMP:
    c.update(verdicts=0, hooks=0, iters=0, agents=0, met=False, t_met=None)
print("\033[1mmonitor: reads Claude Code's transcripts and the ledgers from outside the two sessions\033[0m", flush=True)
last_periodic = 0
while True:
    for c in CAMP:
        tp = transcript(c)
        if not tp:
            continue
        verdicts = []; hooks = []; agents = 0
        for ln in open(tp, errors="replace"):
            if '"goal_status"' in ln or "CONTRACT-HOOK" in ln or '"Agent"' in ln:
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                a = r.get("attachment") or {}
                if a.get("type") == "goal_status" and a.get("reason"):
                    verdicts.append(a)
                elif a.get("type") in ("hook_success", "hook_additional_context") and "CONTRACT-HOOK" in json.dumps(r.get("rendered", "")):
                    hooks.append((a.get("hookEvent"), len(json.dumps(r.get("rendered", ""))), "ALERT" in json.dumps(r.get("rendered", ""))))
                elif r.get("type") == "assistant":
                    agents += sum(1 for b in r.get("message", {}).get("content", []) if b.get("type") == "tool_use" and b.get("name") == "Agent")
        for h in hooks[c["hooks"]:]:
            say(c, "HOOK", f"{h[0]} printed the rule from disk into the conversation ({h[1]} chars)" + (" [ALERT]" if h[2] else ""))
        c["hooks"] = len(hooks)
        if agents > c["agents"]:
            say(c, "DELEGATE", f"{agents} subagent launches so far"); c["agents"] = agents
        try:
            it = len(json.load(open(os.path.join(c["dir"], ".goal", c["slug"] + ".ledger.json")))["iterations"])
        except Exception:
            it = c["iters"]
        if it > c["iters"]:
            say(c, "LEDGER", f"iteration {it} recorded in .goal/{c['slug']}.ledger.json"); c["iters"] = it
        for i, v in enumerate(verdicts[c["verdicts"]:], start=c["verdicts"] + 1):
            ok = bool(v.get("met"))
            say(c, f"CHECK {i}", ("MET · " if ok else "NOT MET · ") + v["reason"], "\033[32m" if ok else "\033[33m")
            snap(f"E-{c['tag'].strip()}-check{i}", c)
            if ok:
                c["met"] = True; c["t_met"] = time.time()
        c["verdicts"] = len(verdicts)
    if time.time() - last_periodic > 20:
        last_periodic = time.time(); n = int(time.time() - start) // 20
        for c in CAMP:
            with open(os.path.join(OUT, "shots", "periodic", f"{c['tag'].strip()}-{n:03d}.ansi"), "w") as f:
                subprocess.run(T + ["capture-pane", "-p", "-e", "-t", f"=goal-{c['slug']}:"], stdout=f)
    if all(c["met"] for c in CAMP) and time.time() - max(c["t_met"] for c in CAMP) > 45:
        break
    if time.time() - start > 45 * 60:
        print("\033[31mmonitor: 45-minute limit reached\033[0m", flush=True); break
    time.sleep(2)
for c in CAMP:
    snap(f"E-{c['tag'].strip()}-final", c)
    say(c, "DONE", f"verdicts {c['verdicts']} · hook printouts {c['hooks']} · ledger iterations {c['iters']} · subagents {c['agents']} · met={c['met']}")
json.dump([{k: c[k] for k in ("tag", "slug", "dir", "verdicts", "hooks", "iters", "agents", "met")} for c in CAMP],
          open(os.path.join(OUT, "campaigns.json"), "w"), indent=1)
open(os.path.join(OUT, "campaigns.done"), "w").write("done")
time.sleep(6)
