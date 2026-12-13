#!/usr/bin/env python3
"""Turn tmux pane captures (capture-pane -e) into annotated screenshots.

render.py <figures.json> <out-dir>
Each figure: {id, claim, prov, panes: [{file, label, keep?: [from_regex, to_regex], max_lines?}],
              boxes: [{n, color, tag, lines: regex (every matching line) | from/to: regex range, pane?: index}],
              legend: [str, ...]}
Writes <out>/<id>.html; shoot.js turns each into <id>.png at 2x. Boxes are placed by searching the
captured text, never by pixel position.
"""
import html, json, os, re, sys

PAL = ["#1e1e1e", "#e06c75", "#7ec699", "#e5c07b", "#6cb6ff", "#c792ea", "#56c8d8", "#d4d7dd",
       "#6b7280", "#ff7b86", "#9be9a8", "#f2d58a", "#8cc8ff", "#dcb0ff", "#7fe0ee", "#ffffff"]
BOXC = {"red": "#ff5c6c", "green": "#3ddc84", "yellow": "#ffcc33", "blue": "#4da3ff", "pink": "#ff7ad9", "orange": "#ff9838"}


def xterm(n):
    if n < 16:
        return PAL[n]
    if n < 232:
        n -= 16; r, g, b = n // 36, (n // 6) % 6, n % 6
        f = lambda v: 0 if v == 0 else 55 + 40 * v
        return "#%02x%02x%02x" % (f(r), f(g), f(b))
    v = 8 + 10 * (n - 232)
    return "#%02x%02x%02x" % (v, v, v)


def parse(line):
    """ANSI SGR line -> (plain text, html)."""
    out = []; plain = []; st = dict(fg=None, bg=None, b=False, dim=False, i=False, u=False, inv=False)
    pos = 0
    for m in re.finditer(r"\x1b\[([0-9;:]*)m|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-ln-z]|\x1b[()][A-Za-z0-9]", line):
        seg = line[pos:m.start()]; pos = m.end()
        if seg:
            out.append((dict(st), seg)); plain.append(seg)
        if m.group(1) is None:
            continue
        codes = [int(c) if c else 0 for c in re.split("[;:]", m.group(1))] or [0]
        i = 0
        while i < len(codes):
            c = codes[i]
            if c == 0: st = dict(fg=None, bg=None, b=False, dim=False, i=False, u=False, inv=False)
            elif c == 1: st["b"] = True
            elif c == 2: st["dim"] = True
            elif c == 3: st["i"] = True
            elif c == 4: st["u"] = True
            elif c == 7: st["inv"] = True
            elif c == 22: st["b"] = st["dim"] = False
            elif c == 23: st["i"] = False
            elif c == 24: st["u"] = False
            elif c == 27: st["inv"] = False
            elif 30 <= c <= 37: st["fg"] = PAL[c - 30]
            elif 90 <= c <= 97: st["fg"] = PAL[c - 90 + 8]
            elif 40 <= c <= 47: st["bg"] = PAL[c - 40]
            elif 100 <= c <= 107: st["bg"] = PAL[c - 100 + 8]
            elif c == 39: st["fg"] = None
            elif c == 49: st["bg"] = None
            elif c in (38, 48) and i + 1 < len(codes):
                key = "fg" if c == 38 else "bg"
                if codes[i + 1] == 5 and i + 2 < len(codes):
                    st[key] = xterm(codes[i + 2]); i += 2
                elif codes[i + 1] == 2 and i + 4 < len(codes):
                    st[key] = "#%02x%02x%02x" % tuple(codes[i + 2:i + 5]); i += 4
            i += 1
    seg = line[pos:]
    if seg:
        out.append((dict(st), seg)); plain.append(seg)
    h = []
    for s, t in out:
        fg, bg = s["fg"], s["bg"]
        if s["inv"]:
            fg, bg = (bg or "#0b0f14"), (fg or "#d4d7dd")
        css = []
        if fg: css.append(f"color:{fg}")
        if bg: css.append(f"background:{bg}")
        if s["b"]: css.append("font-weight:700")
        if s["dim"]: css.append("opacity:.62")
        if s["i"]: css.append("font-style:italic")
        if s["u"]: css.append("text-decoration:underline")
        t = html.escape(t)
        h.append(f'<span style="{";".join(css)}">{t}</span>' if css else t)
    return "".join(plain), "".join(h)


def load(pane):
    raw = open(pane["file"], errors="replace").read().split("\n")
    rows = [parse(l) for l in raw]
    while rows and not rows[-1][0].strip():
        rows.pop()
    while rows and not rows[0][0].strip():
        rows.pop(0)
    if pane.get("keep"):
        a, b = pane["keep"]
        i0 = next((i for i, r in enumerate(rows) if re.search(a, r[0])), 0)
        i1 = next((i for i in range(len(rows) - 1, -1, -1) if re.search(b, rows[i][0])), len(rows) - 1)
        rows = rows[i0:i1 + 1]
    if pane.get("drop"):
        rows = [r for r in rows if not re.search(pane["drop"], r[0])]
    if pane.get("max_lines") and len(rows) > pane["max_lines"]:
        rows = rows[:pane["max_lines"]]
    return rows


CSS = """
*{box-sizing:border-box} body{margin:0;background:#fff;font-family:"IBM Plex Sans","Segoe UI",system-ui,sans-serif}
.fig{display:inline-block;background:#fff;border:1px solid #cfd6de;border-radius:10px;overflow:hidden;min-width:900px}
.bar{display:flex;justify-content:space-between;gap:24px;align-items:baseline;padding:11px 16px;background:#141a22;color:#fff}
.bar .claim{font-weight:600;font-size:15.5px;line-height:1.3;max-width:900px}
.bar .prov{font:12px ui-monospace,Menlo,Consolas,monospace;color:#aeb8c4;white-space:nowrap}
.pane{background:#0b0f14;color:#d4d7dd;padding:10px 14px 10px 44px;position:relative}
.pane + .pane{border-top:2px solid #39424d}
.plabel{font:11px ui-monospace,Menlo,monospace;color:#8a96a3;letter-spacing:.05em;text-transform:uppercase;margin:0 0 6px -30px}
.ln{font:13px/1.42 "DejaVu Sans Mono","Cascadia Code",Menlo,Consolas,monospace;white-space:pre;height:18.46px;position:relative}
.grp{position:relative;outline:2px solid var(--c);background:color-mix(in srgb,var(--c) 13%,transparent);border-radius:3px;margin:1px -5px;padding:0 5px}
.dot{position:absolute;left:-33px;top:-1px;width:20px;height:20px;border-radius:50%;background:var(--c);color:#0b0f14;font:700 12px/20px system-ui,sans-serif;text-align:center}
.tag{position:absolute;right:0;top:0;z-index:2;background:var(--c);color:#0b0f14;font:700 11px/18px system-ui,sans-serif;padding:0 7px;border-radius:0 0 0 6px}
.legend{padding:12px 16px 14px;display:grid;gap:7px;font-size:13.5px;line-height:1.4;color:#141a22;max-width:1250px}
.legend div{display:grid;grid-template-columns:24px 1fr;gap:8px;align-items:start}
.legend b{display:inline-block;width:20px;height:20px;border-radius:50%;color:#0b0f14;font:700 12px/20px system-ui,sans-serif;text-align:center}
"""


def build(fig):
    panes_html = []; boxes = fig.get("boxes", []); used = set()
    for pi, pane in enumerate(fig["panes"]):
        rows = load(pane)
        marks = {}
        for b in boxes:
            if b.get("pane", 0) != pi:
                continue
            idx = []
            if "lines" in b:
                idx = [i for i, r in enumerate(rows) if re.search(b["lines"], r[0])]
                if b.get("first"):
                    idx = idx[:b["first"]]
                if b.get("last"):
                    idx = idx[-b["last"]:]
            elif "from" in b:
                i0 = next((i for i, r in enumerate(rows) if re.search(b["from"], r[0])), None)
                if i0 is not None:
                    i1 = next((i for i in range(i0, len(rows)) if re.search(b["to"], rows[i][0])), i0)
                    idx = list(range(i0, i1 + 1))
            if not idx:
                print(f"  !! {fig['id']}: box {b['n']} matched nothing ({b.get('lines') or b.get('from')})", file=sys.stderr)
                continue
            used.add(b["n"])
            for k, i in enumerate(idx):
                marks.setdefault(i, (b, k == 0))
        out = []
        if pane.get("label"):
            out.append(f'<div class="plabel">{html.escape(pane["label"])}</div>')
        i = 0; seen = set()
        while i < len(rows):
            if i in marks:
                b = marks[i][0]; j = i
                while j + 1 < len(rows) and j + 1 in marks and marks[j + 1][0] is b:
                    j += 1
                c = BOXC[b["color"]]
                extra = f'<span class="dot">{b["n"]}</span>'
                if b["n"] not in seen and b.get("tag"):
                    extra += f'<span class="tag">{html.escape(b["tag"])}</span>'
                seen.add(b["n"])
                body = "".join(f'<div class="ln">{rows[k][1] or " "}</div>' for k in range(i, j + 1))
                out.append(f'<div class="grp" style="--c:{c}">{extra}{body}</div>')
                i = j + 1
            else:
                out.append(f'<div class="ln">{rows[i][1] or " "}</div>')
                i += 1
        panes_html.append(f'<div class="pane">{"".join(out)}</div>')
    cols = {b["n"]: BOXC[b["color"]] for b in boxes}
    leg = "".join(f'<div><b style="background:{cols.get(i + 1, "#ccc")}">{i + 1}</b><span>{html.escape(t)}</span></div>'
                  for i, t in enumerate(fig["legend"]))
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body><div class="fig" id="fig">'
            f'<div class="bar"><span class="claim">{html.escape(fig["claim"])}</span><span class="prov">{html.escape(fig["prov"])}</span></div>'
            f'{"".join(panes_html)}<div class="legend">{leg}</div></div></body></html>')


def main():
    figs = json.load(open(sys.argv[1])); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
    for f in figs:
        open(os.path.join(out, f["id"] + ".html"), "w").write(build(f))
        print("built", f["id"])


if __name__ == "__main__":
    main()
