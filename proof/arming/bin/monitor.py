#!/usr/bin/env python3
"""Watch the launcher-started campaigns from outside: read Claude Code's transcripts and the ledger
files, print checker verdicts, the hook's printouts, compactions and iterations, and snapshot the TUI
panes. Campaigns are listed in $PROOF_W/out/campaigns.list ("tag slug dir"), as campaigns.sh records them."""
import glob, json, os, re, subprocess, time
W = os.path.abspath(os.path.expanduser(os.environ.get("PROOF_W", "~/make-goal-lab"))); OUT = os.path.join(W, "out")
T = ["tmux", "-L", os.environ.get("PROOF_TMUX", "proof")]
PROJECTS = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects")
LIMIT = int(os.environ.get("PROOF_WATCH_MIN", "50")) * 60
os.makedirs(os.path.join(OUT, "shots", "periodic"), exist_ok=True)
COL = {"long": "\033[35m", "skill": "\033[36m"}; X = "\033[0m"; start = time.time()
try:
    LAUNCH = float(open(os.path.join(OUT, "launch.epoch")).read())
except (FileNotFoundError, ValueError):
    LAUNCH = 0.0
CAMP = []
def load():
    try:
        rows = [ln.split() for ln in open(os.path.join(OUT, "campaigns.list")) if ln.strip()]
    except FileNotFoundError:
        return
    for tag, slug, d in rows:
        if not any(c["slug"] == slug for c in CAMP):
            CAMP.append(dict(tag=tag, slug=slug, dir=d, col=COL.get(tag, ""), verdicts=0, hooks=0, compactions=0,
                             iters=0, agents=0, met=False, t_met=None))
            say(CAMP[-1], "WATCH", f"following goal-{slug} in {d}")
def say(c, tag, text, color=None):
    line = f"{time.strftime('%H:%M:%S')} [{c['tag']:<5}] {tag:<9} {text}".replace("\n", " ")
    print((color or c["col"]) + line[:157] + X, flush=True)
def snap(name, c):
    time.sleep(2.5)
    with open(os.path.join(OUT, "shots", name + ".ansi"), "w") as f:
        subprocess.run(T + ["capture-pane", "-p", "-e", "-t", f"=goal-{c['slug']}:"], stdout=f)
    open(os.path.join(OUT, "shots", name + ".time"), "w").write(time.strftime("%H:%M:%S", time.gmtime()))
def transcript(c):
    # Claude Code keeps a session's transcript under projects/<the folder's real path, non-alphanumerics as dashes>/
    d = os.path.join(PROJECTS, re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(c["dir"])))
    g = [f for f in glob.glob(os.path.join(d, "*.jsonl")) if os.path.getmtime(f) >= LAUNCH - 5]
    # the skill's own headless session ran in the same folder; the campaign is the other one
    try:
        skip = open(os.path.join(OUT, "skill.session")).read().strip()
    except FileNotFoundError:
        skip = ""
    g = [f for f in g if not (skip and os.path.basename(f).startswith(skip))]
    return max(g, key=os.path.getmtime) if g else None
print("\033[1mmonitor: reads Claude Code's transcripts and the ledgers from outside the campaign sessions\033[0m", flush=True)
last_periodic = 0
while True:
    load()
    for c in CAMP:
        tp = transcript(c)
        if not tp:
            continue
        verdicts = []; hooks = []; agents = 0; comps = []
        for ln in open(tp, errors="replace"):
            if not ('"goal_status"' in ln or "CONTRACT-HOOK" in ln or '"Agent"' in ln or "compact_boundary" in ln):
                continue
            try:
                r = json.loads(ln)
            except Exception:
                continue
            a = r.get("attachment") or {}
            if a.get("type") == "goal_status" and a.get("reason"):
                verdicts.append(a)
            elif a.get("type") == "hook_success" and "CONTRACT-HOOK" in str(a.get("content")):
                hooks.append((a.get("hookName"), len(str(a.get("content"))), "ALERT" in str(a.get("content"))))
            elif r.get("type") == "system" and r.get("subtype") == "compact_boundary":
                comps.append(r.get("compactMetadata") or {})
            elif r.get("type") == "assistant":
                agents += sum(1 for b in r.get("message", {}).get("content", []) if b.get("type") == "tool_use" and b.get("name") in ("Agent", "Task", "Workflow"))
        for m in comps[c["compactions"]:]:
            c["compactions"] += 1
            say(c, "COMPACT", f"{m.get('trigger')} compaction #{c['compactions']}: {m.get('preTokens')} tokens summarised", "\033[1;35m")
            snap(f"E-{c['tag']}-compact{c['compactions']}", c)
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
            snap(f"E-{c['tag']}-check{i}", c)
            if ok:
                c["met"] = True; c["t_met"] = time.time()
        c["verdicts"] = len(verdicts)
    if time.time() - last_periodic > 20:
        last_periodic = time.time(); n = int(time.time() - start) // 20
        for c in CAMP:
            with open(os.path.join(OUT, "shots", "periodic", f"{c['tag']}-{n:03d}.ansi"), "w") as f:
                subprocess.run(T + ["capture-pane", "-p", "-e", "-t", f"=goal-{c['slug']}:"], stdout=f)
    expected = int(os.environ.get("PROOF_CAMPAIGNS", "2"))
    if len(CAMP) >= expected and all(c["met"] for c in CAMP) and time.time() - max(c["t_met"] for c in CAMP) > 45:
        break
    if time.time() - start > LIMIT:
        print(f"\033[31mmonitor: {LIMIT // 60}-minute limit reached\033[0m", flush=True); break
    time.sleep(2)
for c in CAMP:
    snap(f"E-{c['tag']}-final", c)
    say(c, "DONE", f"verdicts {c['verdicts']} · printouts {c['hooks']} · compactions {c['compactions']} · ledger iterations {c['iters']} · subagents {c['agents']} · met={c['met']}")
json.dump([{k: c[k] for k in ("tag", "slug", "dir", "verdicts", "hooks", "compactions", "iters", "agents", "met")} for c in CAMP],
          open(os.path.join(OUT, "campaigns.json"), "w"), indent=1)
open(os.path.join(OUT, "campaigns.done"), "w").write("done")
time.sleep(6)
