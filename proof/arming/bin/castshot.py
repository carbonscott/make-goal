#!/usr/bin/env python3
"""castshot.py <take.cast> <HH:MM:SS UTC> <out.ansi> — the screen as the recording shows it at that time.
Replays the asciinema cast through a terminal emulator (pyte) and writes the screen with its colours as
ANSI text, which render.py turns into an annotated picture. For moments no pane capture caught."""
import calendar, json, sys, time
import pyte

cast, hms, out = sys.argv[1:4]
lines = open(cast).read().split("\n"); head = json.loads(lines[0]); t0 = head["timestamp"]
day = time.strftime("%Y-%m-%d", time.gmtime(t0))
until = calendar.timegm(time.strptime(f"{day} {hms}", "%Y-%m-%d %H:%M:%S")) - t0
scr = pyte.Screen(head["width"], head["height"]); st = pyte.ByteStream(scr)
for ln in lines[1:]:
    if not ln.strip():
        continue
    ev = json.loads(ln)
    if ev[0] > until:
        break
    if ev[1] == "o":
        st.feed(ev[2].encode())
NAMES = {"black": 0, "red": 1, "green": 2, "brown": 3, "yellow": 3, "blue": 4, "magenta": 5, "cyan": 6, "white": 7}
def sgr(c):
    codes = ["0"]
    if c.bold: codes.append("1")
    if c.italics: codes.append("3")
    if c.underscore: codes.append("4")
    if c.reverse: codes.append("7")
    for col, base in ((c.fg, 30), (c.bg, 40)):
        if col == "default":
            continue
        if col in NAMES:
            codes.append(str(base + NAMES[col]))
        elif col.startswith("bright"):
            codes.append(str(base + 60 + NAMES.get(col[6:], 7)))
        elif len(col) == 6:
            codes.append(f"{base + 8};2;{int(col[0:2], 16)};{int(col[2:4], 16)};{int(col[4:6], 16)}")
    return "\x1b[" + ";".join(codes) + "m"
with open(out, "w") as f:
    for y in range(scr.lines):
        row = scr.buffer[y]; prev = None; s = []
        for x in range(scr.columns):
            ch = row[x]; key = (ch.fg, ch.bg, ch.bold, ch.italics, ch.underscore, ch.reverse)
            if key != prev:
                s.append(sgr(ch)); prev = key
            s.append(ch.data)
        f.write("".join(s).rstrip() + "\x1b[0m\n")
print("wrote", out, "at", hms, "UTC")
