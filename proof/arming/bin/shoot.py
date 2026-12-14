#!/usr/bin/env python3
"""shoot.py <dir> [prefix] — screenshot every <id>.html in <dir> (element #fig only) to <id>.png at 2x,
plus <id>-q.png, a 256-colour copy for the page. Needs Python Playwright and Pillow.
PROOF_CHROME=<path to a chrome binary> uses that Chromium instead of Playwright's own download."""
import os, sys
from PIL import Image
from playwright.sync_api import sync_playwright

d = os.path.abspath(sys.argv[1]); only = sys.argv[2] if len(sys.argv) > 2 else ""
with sync_playwright() as p:
    kw = {"executable_path": os.environ["PROOF_CHROME"]} if os.environ.get("PROOF_CHROME") else {}
    b = p.chromium.launch(**kw)
    pg = b.new_context(device_scale_factor=2, viewport={"width": 1500, "height": 900}).new_page()
    for f in sorted(os.listdir(d)):
        if not f.endswith(".html") or not f.startswith(only):
            continue
        pg.goto("file://" + os.path.join(d, f))
        png = os.path.join(d, f[:-5] + ".png")
        pg.locator("#fig").screenshot(path=png)
        Image.open(png).convert("RGB").quantize(colors=256).save(png[:-4] + "-q.png", optimize=True)
        print("shot", f, os.path.getsize(png[:-4] + "-q.png") // 1024, "KB")
    b.close()
