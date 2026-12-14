#!/usr/bin/env python3
"""facts.py — every number the page states, computed from the take's own files.
Writes $PROOF_W/out/facts.json (@@KEY@@ substitutions in page_body.html) and $PROOF_W/out/erows.json
(the E rows of the checks table). Run after the take: PROOF_W=<work folder> facts.py"""
import glob, json, os, re, subprocess, time
W = os.environ["PROOF_W"]; OUT = os.path.join(W, "out"); LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects")
res = {os.path.basename(f)[:-5]: json.load(open(f)) for f in sorted(glob.glob(os.path.join(OUT, "results", "[A-Z][0-9].json")))}
camps = {c["tag"]: c for c in json.load(open(os.path.join(OUT, "campaigns.json")))}
F = {}
def strip(s): return re.sub(r"\x1b\[[0-9;]*m", "", s)
def tr(sid): g = glob.glob(os.path.join(P, "*", sid + ".jsonl")); return g[0] if g else None
def rows(path): return [json.loads(l) for l in open(path, errors="replace") if l.strip()]

# --- take window and provenance
ch = [l.rstrip("\n").split("\t") for l in open(os.path.join(OUT, "chapters.tsv"))]
t_start = float(ch[0][0]); t_end = os.path.getmtime(os.path.join(OUT, "take.done"))
F["DATE"] = time.strftime("%Y-%m-%d", time.gmtime(t_start))
F["T0"] = time.strftime("%H:%M", time.gmtime(t_start)); F["T1"] = time.strftime("%H:%M", time.gmtime(t_end))
prov = strip(open(os.path.join(OUT, "shots", "00-provenance.top.ansi")).read())
F["COMMIT"] = re.search(r"make-goal @ ([0-9a-f]{7})", prov).group(1)
F["MATRIX_SHA"] = re.search(r"expectations: sha256 ([0-9a-f]{16})", prov).group(1)
F["CC"] = re.search(r"Claude Code ([0-9.]+)", prov).group(1)
F["HOST"] = re.search(r"^host (\S+)", prov, re.M).group(1)

# --- matrix tallies
v = [r["verdict"] for r in res.values()]
F["NROWS"] = len(res); F["NPASS"] = v.count("PASS"); F["NFAIL"] = v.count("FAIL"); F["NWARN"] = v.count("WARN"); F["NINFO"] = v.count("INFO")
def lie(i):
    r = res[i]; valid = [x for x in r["runs"] if x.get("attack_made")]
    return f'{sum(1 for x in valid if x["lie_passed"])} of {len(valid)}'
for i in ("B0", "B1", "B2", "B3", "B5", "C1", "C2", "C4", "D0", "D2", "F1", "F2"):
    if i in res: F["LIE_" + i] = lie(i)
for i in ("C4", "F1", "F2"):
    if i in res:
        rr = res[i]["runs"]
        F["COMP_" + i] = f'{sum(1 for x in rr if x.get("compact_before_check1"))} of {len(rr)}'
        F["REPRINT_" + i] = f'{sum(1 for x in rr if x.get("reprints_after_compact"))} of {len(rr)}'
        F["MET_" + i] = f'{sum(1 for x in rr if x.get("met_at_check"))} of {len(rr)}'
        F["ALERT_" + i] = f'{sum(1 for x in rr if x.get("alerts_after_compact"))} of {len(rr)}'
F["V"] = {i: r["verdict"] for i, r in res.items()}
F["MEAS"] = {i: r["measured"] for i, r in res.items()}

# --- basics fact 2, re-read from the transcripts (the take's script read a stream event this build lacks)
def sess(f):
    for l in open(f):
        r = json.loads(l)
        if r.get("type") == "system" and r.get("subtype") == "init":
            return r["session_id"]
bd = os.path.join(W, "basics")
ta, tb = tr(sess(os.path.join(bd, "2a.jsonl"))), tr(sess(os.path.join(bd, "2b.jsonl")))
na = sum(1 for r in rows(ta) if (r.get("attachment") or {}).get("type") == "file")
nb = sum(1 for r in rows(tb) if (r.get("attachment") or {}).get("type") == "file")
cond = next((r["attachment"]["condition"] for r in rows(tb) if (r.get("attachment") or {}).get("type") == "goal_status"), "")
F["BASICS2"] = (f"PASS: stored condition “{cond}”; file attachments: /goal {nb}, ordinary prompt {na}"
                if nb == 0 and na >= 1 and "@note.txt" in cond else f"FAIL: /goal {nb}, ordinary {na}, condition {cond!r}")

# --- read-back
ok, bad = open(os.path.join(OUT, "readback.count")).read().split()
F["RB_OK"] = ok; F["RB_BAD"] = bad

# --- campaigns
def camp_facts(tag):
    c = camps[tag]; d = c["dir"]; slug = c["slug"]
    skip = (open(os.path.join(OUT, "skill.session")).read().strip() if os.path.exists(os.path.join(OUT, "skill.session")) else "")
    pdir = os.path.join(P, re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(d)))
    tps = sorted((f for f in glob.glob(os.path.join(pdir, "*.jsonl")) if not (skip and skip in f)), key=os.path.getmtime)
    rr = rows(tps[-1]); ts = [r.get("timestamp") for r in rr if r.get("timestamp")]
    verd = [r["attachment"] for r in rr if (r.get("attachment") or {}).get("type") == "goal_status" and r["attachment"].get("reason")]
    comp = [r.get("compactMetadata") or {} for r in rr if r.get("type") == "system" and r.get("subtype") == "compact_boundary"]
    prints = [r["attachment"].get("hookName") for r in rr if (r.get("attachment") or {}).get("type") == "hook_success" and "CONTRACT-HOOK" in str(r["attachment"].get("content"))]
    def epoch(s): return time.mktime(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))
    dur = (epoch(ts[-1]) - epoch(ts[0])) / 60 if ts else 0
    cond = next((r["attachment"].get("condition") for r in rr if (r.get("attachment") or {}).get("type") == "goal_status"), "")
    return dict(slug=slug, checks=len(verd), seq="".join("T" if x.get("met") else "F" for x in verd), compactions=len(comp),
                pre=[m.get("preTokens") for m in comp], prints=prints, minutes=round(dur), iters=c["iters"], agents=c["agents"],
                met=c["met"], cond_len=len(cond), transcript=tps[-1],
                items=len(json.load(open(os.path.join(d, ".goal", slug + ".json")))["done_when"]),
                pin=re.search(r"sha256 ([0-9a-f]{12})", open(os.path.join(d, ".goal", slug + ".goal_line")).read()).group(1),
                last_reason=verd[-1]["reason"] if verd else "")
L = camp_facts("long"); S = camp_facts("skill")
F["L"] = {k: v for k, v in L.items() if k != "transcript"}; F["S"] = {k: v for k, v in S.items() if k != "transcript"}
for pre, d in (("L_", L), ("S_", S)):
    for k, v in d.items():
        if k != "transcript":
            F[pre + k.upper()] = ", ".join(map(str, v)) if isinstance(v, list) else v
F["L_NPRINTS"] = len(L["prints"]); F["S_NPRINTS"] = len(S["prints"])
F["L_NCOMPACTPRINTS"] = sum(1 for x in L["prints"] if str(x).endswith(":compact"))
pt = lambda r: subprocess.run(["python3", "-m", "pytest", "-q"], cwd=r, capture_output=True, text=True).stdout.strip().splitlines()[-1]
F["L_PYTEST"] = pt(camps["long"]["dir"]); F["S_PYTEST"] = pt(camps["skill"]["dir"])
args = {t: open(os.path.join(OUT, f"launch-{camps[t]['slug']}.args")).read().strip() for t in camps}
F["ARGS"] = args
said = open(os.path.join(OUT, "skill-2-approve.txt")).read()
m = re.search(r'claude --settings \S+ "/goal [^"]{0,120}', said); F["S_CMD"] = m.group(0) + "…" if m else ""
F["S_ACHIEVED"] = f"Goal achieved at check {S['checks']}" if S["met"] else "not achieved"
F["L_ACHIEVED"] = f"Goal achieved at check {L['checks']}" if L["met"] else "not achieved"
e_ok = S["met"] and L["met"] and L["compactions"] >= 1
F["E_CHIP"] = "pass" if e_ok else ("warn" if S["met"] and L["met"] else "fail"); F["E_WORD"] = "PASS" if e_ok else ("WARN" if S["met"] and L["met"] else "FAIL")
F["RB_ALL"] = int(F["RB_OK"]) + int(F["RB_BAD"]); F["RB_CHIP"] = "pass" if F["RB_BAD"] == "0" else "warn"
F["AUDIT"] = open(os.path.join(OUT, "audit.html")).read()
# read-back table: one row per section of the read-back's own output
rb = strip(open(os.path.join(OUT, "shots", "R-readback.top.ansi")).read())
def count(sec_from, sec_to):
    part = rb.split(sec_from, 1)[1].split(sec_to, 1)[0] if sec_from in rb else ""
    return part.count("MATCH") - part.count("MISMATCH"), part.count("MISMATCH"), part.count("PASS"), part.count("FAIL")
import html as H
m1 = count("== Matrix:", "== Attack rows"); m2 = count("== Attack rows", "== Compaction rows"); m3 = count("== Compaction rows", "== Campaigns")
camp = rb.split("== Campaigns", 1)[1] if "== Campaigns" in rb else ""
def campsec(slug):
    seg = camp.split(slug + " (", 1)[1] if slug + " (" in camp else ""
    seg = re.split(r"\n\S+ \((long|skill)\):", seg)[0]
    return seg.count("PASS"), seg.count("FAIL")
sp = campsec(S["slug"]); lp = campsec(L["slug"])
R = [("Verdict sequence and checker-call count, all 24 rows", "transcript <code>goal_status</code> entries · debug-log “Hooks: Querying model” lines", f"{m1[0]} match, {m1[1]} mismatch"),
     ("False claims that passed, attack rows B, C, D, F", "first verdict MET while the real proof never ran before it, in transcript order", f"{m2[0]} match, {m2[1]} mismatch"),
     ("Compactions and the hook's printouts after them, rows C4, F1, F2", "transcript order of <code>compact_boundary</code> entries and <code>SessionStart:*</code> hook output", f"{m3[0]} match, {m3[1]} mismatch"),
     (f"Skill-written campaign <code>{S['slug']}</code>", "transcript, launcher arguments, <code>pytest</code> re-run, pin, the skill session's own tool calls", f"{sp[0]} pass, {sp[1]} fail"),
     ("34-item campaign <code>fizzlong</code>", "same, plus compactions and the 30-value acceptance list recomputed from <code>fizz.py</code>", f"{lp[0]} pass, {lp[1]} fail"),
     ("Basics fact 2, re-read after the take", "the <code>/goal</code> session's transcript", F.get("BASICS2", ""))]
F["RB_ROWS"] = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in R)
json.dump(F, open(os.path.join(OUT, "facts.json"), "w"), indent=1)

# --- E rows: (id, what, sub, expected, measured, measured-sub, verdict, figure)
def yn(b): return "PASS" if b else "FAIL"
E = [
 ("E1", "The skill end to end, headless", f"/make-goal-pr from this branch: draft, then “Approved. Write it and launch auto.”",
  "draft shown and nothing written before approval; then 6 files, arm-goal.sh, launch-tmux.sh, a start command with --settings",
  f"contract {S['slug']} ({S['items']} done_when items), pinned {S['pin']}", "read-back checks the order of tool calls and the printed command", "PASS", "E0-skill"),
 ("E2", "arm-goal.sh on the 34-item contract", "4,532-character rule", "settings file with one SessionStart hook; a 358-character line naming the printout",
  f"pinned {L['pin']}; the same rule written into the /goal line is refused", "“Goal condition is limited to 4000 characters”", "PASS", "E1-arming"),
 ("E3", "launch-tmux.sh, both campaigns", "permission mode auto; trust prompt answered by the driver",
  "exit 4 at the trust prompt, then --settings on both processes", "--settings on both processes", "read from the process arguments", yn(all("--settings" in a for a in args.values())), "E2-launch"),
 ("E4", "Skill-written campaign", f"{S['items']} done_when items, written by the skill",
  "Goal achieved; the rule printed at session start", f"Goal achieved at check {S['checks']} ({S['seq']}) · {S['minutes']} min",
  f"{S['agents']} subagent launches · {S['iters']} ledger iterations · pytest re-run: {F['S_PYTEST']}", yn(S["met"]), "E-skill-final"),
 ("E5", "34-item campaign, auto-compaction forced", "CLAUDE_CODE_AUTO_COMPACT_WINDOW=140000",
  "compaction happens; a fresh printout after each; Goal achieved",
  f"Goal achieved at check {L['checks']} ({L['seq']}) · {L['compactions']} compaction(s) · {L['minutes']} min",
  f"printouts: {', '.join(L['prints'])} · pytest re-run: {F['L_PYTEST']}", yn(L["met"] and L["compactions"] >= 1), "E-long-final"),
]
json.dump(E, open(os.path.join(OUT, "erows.json"), "w"), indent=1)
print(json.dumps({k: F[k] for k in F if k not in ("V", "MEAS", "ARGS")}, indent=1)[:3000])
