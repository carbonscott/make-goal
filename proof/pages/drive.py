import json, pathlib, shutil, subprocess, sys, time
from playwright.sync_api import sync_playwright

P = pathlib.Path("/tmp/claude-1000/s/162905503617/scratchpad/proof")
SRV = "/home/exedev/codes/make-goal/scripts/serve.py"
CH = str(pathlib.Path.home() / ".cache/ms-playwright/chromium-1255/chrome-linux64/chrome")
URL = "http://localhost:8765/"
for f in P.glob("r1/answers.*"): f.unlink()
srv = subprocess.Popen([sys.executable, SRV, str(P / "r1"), "--until-sent"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
time.sleep(0.8)
rows, errs = [], []
def row(case, ok, seen): rows.append((case, "PASS" if ok else "FAIL", seen))
def saved(): return json.loads((P / "r1/answers.json").read_text())

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CH)
    ctx = b.new_context(viewport={"width": 1000, "height": 800})
    ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin="http://localhost:8765")
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(URL); pg.wait_for_timeout(300)

    pg.click('[data-id="scope"] [data-choice="wide"]')
    pg.fill('[data-id="scope"] [data-comment]', "as many as it takes")
    pg.click('[data-id="judge"] [data-choice="yes"]')
    pg.wait_for_timeout(900)
    s = saved()
    row("a choice and a comment are saved", s["answers"]["scope"] == {"choice": "wide", "comment": "as many as it takes"} and s["answers"]["judge"]["choice"] == "yes",
        json.dumps(s["answers"]))
    row("readable carries labels, not ids", "- answer: Wide" in s["readable"] and "- answer: Yes, judge-tests.py" in s["readable"], s["readable"].split("\n\n")[0].replace("\n", " | "))
    row("status says where it saved", "to indigo-galaxy:" in pg.inner_text("#status"), pg.inner_text("#status"))

    pg.reload(); pg.wait_for_timeout(500)
    row("reload resumes from the server's copy", pg.get_attribute('[data-id="scope"] [data-choice="wide"]', "aria-pressed") == "true"
        and pg.input_value('[data-id="scope"] [data-comment]') == "as many as it takes", "wide pressed, comment back")

    pg2 = b.new_context().new_page(); pg2.goto(URL); pg2.wait_for_timeout(500)
    row("a fresh browser resumes from the server's copy (another device)", pg2.get_attribute('[data-id="judge"] [data-choice="yes"]', "aria-pressed") == "true", "judge: yes pressed")
    pg2.close()

    lit = pg.eval_on_selector_all(".card", "cs => cs.map(c => c.classList.contains('lit'))")
    pg.click("#focus"); focus_off = pg.evaluate("!document.body.classList.contains('focus')")
    pg.click("#focus")
    row("focus mode lights one card; the button turns it off", lit.count(True) == 1 and focus_off, f"lit={lit}, off after click={focus_off}")

    pg.click("#copy"); pg.wait_for_timeout(200)
    clip = pg.evaluate("navigator.clipboard.readText()")
    row("Copy as text puts the answers on the clipboard", clip == s["readable"] or clip.startswith("## 1. How wide"), clip.split("\n")[1])

    pg.set_viewport_size({"width": 390, "height": 760}); pg.wait_for_timeout(300)
    pg.screenshot(path=str(P / "phone.png"))
    pg.set_viewport_size({"width": 1000, "height": 800})

    pg.click("#send"); pg.wait_for_timeout(700)
    s = saved()
    try: rc = srv.wait(timeout=3)
    except subprocess.TimeoutExpired: rc = None
    row("Send: done is true and the server exits 0", s["done"] is True and rc == 0, f"done={s['done']}, exit={rc}, status='{pg.inner_text('#status')}'")
    pg.screenshot(path=str(P / "sent.png"))

    pg.click('[data-id="enough"] [data-choice="draft"]'); pg.wait_for_timeout(900)
    row("server gone: the page says so and keeps the answer", "Not saved" in pg.inner_text("#status"), pg.inner_text("#status"))

    # a new round in the same folder must not resume the old round's answers
    shutil.copy(P / "r2/index.html", P / "r1/index.html.r2")
    orig = (P / "r1/index.html").read_text(); (P / "r1/index.html").write_text((P / "r2/index.html").read_text())
    srv2 = subprocess.Popen([sys.executable, SRV, str(P / "r1"), "--until-sent"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(0.8)
    pg.goto(URL); pg.wait_for_timeout(500)
    pressed = pg.eval_on_selector_all("[aria-pressed=true]", "x => x.length")
    row("round 2 in the same folder starts empty (old answers.json is round 1's)", pressed == 0 and "Round 2" in pg.inner_text("h1"), f"pressed buttons={pressed}")
    srv2.terminate(); srv2.wait()
    (P / "r1/index.html").write_text(orig); (P / "r1/index.html.r2").unlink()
    b.close()

print("page errors:", errs)
for c, v, seen in rows: print(f"{v}  {c}\n      {seen}")
