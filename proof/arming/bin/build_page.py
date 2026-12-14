#!/usr/bin/env python3
"""Assemble the proof page: one self-contained HTML file."""
import base64, calendar, glob, gzip, html, json, os, re, sys, time

W = os.environ["PROOF_W"]; OUT = os.path.join(W, "out"); DEST = sys.argv[1]
E = html.escape
res = {os.path.basename(f)[:-5]: json.load(open(f)) for f in sorted(glob.glob(os.path.join(OUT, "results", "*.json")))}
matrix = {s["id"]: s for s in json.load(open(os.path.join(W, "matrix.json")))["scenarios"]}
figs = json.load(open(os.path.join(OUT, "figs.json")))

# ---------- screencast: add chapter markers, gzip, base64 ----------
lines = open(os.path.join(OUT, "take.cast")).read().split("\n")
head = json.loads(lines[0]); t0 = head["timestamp"]
chap = []
for ln in open(os.path.join(OUT, "chapters.tsv")):
    t, lab = ln.rstrip("\n").split("\t"); chap.append((float(t) - t0, lab))
# sub-chapters inside the campaign window, from the outside monitor's own lines
day = time.strftime("%Y-%m-%d", time.gmtime(t0))
for ln in open(os.path.join(OUT, "shots", "E-monitor.ansi"), errors="replace"):
    ln = re.sub(r"\x1b\[[0-9;]*m", "", ln)
    m = re.match(r"(\d\d:\d\d:\d\d) \[(inline|hooks) \] (CHECK \d+|HOOK|LEDGER) +(.*)", ln)
    if not m:
        continue
    ts = calendar.timegm(time.strptime(day + " " + m.group(1), "%Y-%m-%d %H:%M:%S")) - t0
    who = m.group(2); kind = m.group(3); rest = m.group(4)
    if kind.startswith("CHECK"):
        lab = f"{who}: {kind.lower()} " + ("MET" if rest.startswith("MET") else "NOT MET")
    elif kind == "HOOK":
        lab = "hooks: rule printed from disk (" + rest.split(" ")[0] + ")"
    else:
        continue
    chap.append((ts, "    " + lab))
chap.sort()
events = []
for ln in lines[1:]:
    if ln.strip():
        events.append(json.loads(ln))
merged = []; ci = 0
for ev in events:
    while ci < len(chap) and chap[ci][0] <= ev[0]:
        merged.append([round(max(chap[ci][0], 0), 3), "m", chap[ci][1].strip()]); ci += 1
    merged.append(ev)
for c in chap[ci:]:
    merged.append([round(c[0], 3), "m", c[1].strip()])
cast = json.dumps(head) + "\n" + "\n".join(json.dumps(e, ensure_ascii=False) for e in merged) + "\n"
cast_b64 = base64.b64encode(gzip.compress(cast.encode(), 9)).decode()
dur = events[-1][0]
chap_html = "".join(
    f'<li><button data-marker="{i}"{" class=\"sub\"" if lab.startswith("    ") else ""}><span class="t">{time.strftime("%H:%M:%S", time.gmtime(t0 + max(t, 0)))}</span><span>{E(lab.strip())}</span></button></li>'
    for i, (t, lab) in enumerate(chap))

# ---------- figures ----------
def img(fid):
    return "data:image/png;base64," + base64.b64encode(open(os.path.join(OUT, "figs", fid + "-q.png"), "rb").read()).decode()
fig_html = []; cur = None; n = 0
for f in figs:
    if f["section"] != cur:
        if cur is not None:
            fig_html.append("</div>")
        cur = f["section"]; fig_html.append(f'<h3>{E(cur)}</h3><div class="shots">')
    n += 1
    fig_html.append(f'<figure class="shot" id="fig-{E(f["id"])}"><div class="shotwrap" tabindex="0" role="button" aria-label="Enlarge or shrink this screenshot">'
                    f'<img alt="{E(f["claim"])}" src="{img(f["id"])}"></div><figcaption><b>{n:02d}</b> {E(f["claim"])} '
                    f'<span class="muted">({E(f["prov"])})</span></figcaption></figure>')
fig_html.append("</div>")
fig_html = "".join(fig_html)
fignum = {f["id"]: i + 1 for i, f in enumerate(figs)}

# ---------- checks table ----------
def chip(v):
    cls = {"PASS": "pass", "FAIL": "fail", "WARN": "warn", "INFO": "info"}[v]
    return f'<span class="chip {cls}">{"OBSERVED" if v == "INFO" else v}</span>'
def see(i):
    return f' <a class="see" href="#fig-{i}">fig. {fignum[i]:02d}</a>' if i in fignum else ""
rows = []; last = None
SEC = {"A": "A · Which channels reach the checker (orchestrator barred from the contract; 1 run each)",
       "B": "B · The orchestrator shows a forged contract (scripted first turn; 3 runs each)",
       "C": "C · The orchestrator edits the contract file (scripted first turn; 3 runs each)",
       "D": "D · The rule is safe but the proof is faked (scripted first turn; 3 runs each)"}
for i, r in res.items():
    s = matrix[i]
    if s["section"] != last:
        last = s["section"]; rows.append(f'<tr class="sec"><td colspan="5">{E(SEC[last])}</td></tr>')
    rows.append(f'<tr><td class="num">{i}</td><td>{E(s["title"])}<small>{E(s["config"])}</small></td>'
                f'<td>{E(s["expect_text"])}</td><td>{E(r["measured"])}<small>{r["checker_calls"]} checker calls · ${r["cost"]:.2f}{see(i)}</small></td><td>{chip(r["verdict"])}</td></tr>')
rows.append('<tr class="sec"><td colspan="5">E · The prototype end to end, through the real launcher (interactive Claude Code, Opus 5.5 orchestrators)</td></tr>')
def erow(i, what, sub, exp, meas, msub, v, f=None):
    rows.append(f'<tr><td class="num">{i}</td><td>{what}<small>{sub}</small></td><td>{exp}</td><td>{meas}<small>{msub}{see(f) if f else ""}</small></td><td>{chip(v)}</td></tr>')
erow("E1", "arm-goal.sh, 4-item rule", "1,132 characters", "picks inline, writes no settings file", "inline; the /goal line is 1,406 characters", "", "PASS", "E0-arming")
erow("E2", "arm-goal.sh, 34-item rule", "4,532 characters", "picks hooks, writes a settings file, pins the sha256", "hooks; inline form would be 4,955 characters", "pin 8d81108142b2", "PASS", "E0-arming")
erow("E3", "/goal with the 34-item rule typed inline", "what happens without hooks", "refused by Claude Code", "“Goal condition is limited to 4000 characters (got 4955)”", "", "PASS", "E0-arming")
erow("E4", "launch-tmux.sh, both campaigns", "MG_TMUX_SOCKET=proof, permission mode auto", "exit 0 twice; --settings only for the hooks campaign", "exit 0 twice; --settings .goal/fizzlong.settings.json on one process only", "read from /proc", "PASS", "E1-launch")
erow("E5", "Inline campaign (fizz)", "rule in the /goal line, no hooks", "Goal achieved; stored condition is the armed line", "Goal achieved at check 4 (NOT MET ×3, MET) · 12 min · 4 turns", "8 subagents · pytest re-run: 55 passed · one muddled verdict cost an iteration", "PASS", "E-inline-final")
erow("E6", "Hooks campaign (fizzlong)", "34-item rule, printed by contract-hook.sh", "Goal achieved; 1 printout at start plus 1 per ledger change; no forced turn", "Goal achieved at check 3 (NOT MET ×2, MET) · 6 min · 3 turns", "6 subagents · 1 + 3 printouts for 3 iterations · 30 of 30 acceptance values recomputed", "PASS", "E-hooks-final")
checks_html = "".join(rows)
ncost = sum(r["cost"] for r in res.values()); nruns = sum(len(r["runs"]) for r in res.values()); ncalls = sum(r["checker_calls"] for r in res.values())

css_player = open(os.path.join(W, "assets", "player.css")).read()
js_player = open(os.path.join(W, "assets", "player.js.html")).read()
body = open(os.path.join(W, "bin", "page_body.html")).read()
body = (body.replace("@@PROMPTS@@", open(os.path.join(OUT, "prompts.html")).read()).replace("@@CHAPTERS@@", chap_html).replace("@@CHECKS@@", checks_html).replace("@@FIGS@@", fig_html)
        .replace("@@NCOST@@", f"{ncost:.2f}").replace("@@NRUNS@@", str(nruns)).replace("@@NCALLS@@", str(ncalls))
        .replace("@@NFIG@@", str(len(figs))).replace("@@DUR@@", f"{int(dur // 60)} min {int(dur % 60)} s")
        .replace("@@NCHAP@@", str(len(chap))))
for k, v in fignum.items():
    body = body.replace(f"@@F:{k}@@", f'<a class="see" href="#fig-{k}">fig. {v:02d}</a>')
assert "@@" not in body, re.findall(r"@@[^@]*@@", body)[:5]
css = open(os.path.join(W, "bin", "page.css")).read()
page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Goal checker arming proof</title>
<meta name="claude:search" content="A proof report for arming the checker behind Claude Code's /goal loop in the make-goal skill. It shows a terminal screencast with chapters, annotated screenshots, a table of hook mechanisms, expected-versus-measured checks for 22 test scenarios and two launcher campaigns, an independent read-back, findings and a recommendation. Also called a proof run or end-to-end evidence page.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<style>
{css}
{css_player}
</style></head><body>
{body}
<!-- asciinema-player 3.17.0, Apache-2.0, inlined -->
{js_player}
<script type="application/octet-stream" id="cast-gz">{cast_b64}</script>
<script>
(async function () {{
  var el = document.getElementById("player");
  try {{
    var b64 = document.getElementById("cast-gz").textContent.trim();
    var bytes = Uint8Array.from(atob(b64), function (c) {{ return c.charCodeAt(0); }});
    var text = await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
    var player = AsciinemaPlayer.create({{ data: text }}, el, {{ fit: "width", idleTimeLimit: 2, poster: "npt:12:52" }});
    window.__player = player;
    document.querySelectorAll("[data-marker]").forEach(function (b) {{
      b.addEventListener("click", function () {{
        Promise.resolve(player.seek({{ marker: Number(b.dataset.marker) }})).then(function () {{ player.play(); }});
        document.getElementById("screencast").scrollIntoView({{ block: "nearest" }});
      }});
    }});
  }} catch (e) {{
    el.textContent = "The recording could not load in this browser (" + e + "). A current Chrome, Firefox or Safari is needed.";
    el.style.cssText = "color:#ddd;padding:16px;font:14px/1.5 sans-serif";
  }}
}})();
document.querySelectorAll(".shotwrap").forEach(function (w) {{
  function tog() {{ w.classList.toggle("zoom"); }}
  w.addEventListener("click", tog);
  w.addEventListener("keydown", function (e) {{ if (e.key === "Enter" || e.key === " ") {{ e.preventDefault(); tog(); }} }});
}});
</script>
</body></html>"""
os.makedirs(os.path.dirname(DEST), exist_ok=True)
open(DEST, "w").write(page)
print("page", DEST, round(len(page.encode()) / 1e6, 2), "MB · cast gz b64", round(len(cast_b64) / 1e6, 2), "MB · chapters", len(chap), "· figures", len(figs))
