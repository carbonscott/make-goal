# Proof for "Ask through served pages in rounds"

- `matrix.sh` → `matrix.out`: `scripts/serve.py` run through its real entry point: banner and links, guards, port fallback, `--local`, `--until-sent`, a missing index.html, a host with no public route.
- `drive.py` → `drive.out`: a headless Chromium driving `pages/round1.html` and `pages/round2.html`, two minimal pages built around the exact protocol script in `references/pages.md` (extracted between its `protocol-script` markers).
- `screenshots/`: the test page on a phone (`phone.png`), after Send (`sent.png`), and one card of a page made under these rules (`example-card.png`, from the interview that shaped this design).

Paths in the scripts point at the machine they ran on; change `P`, `SRV` and `CH` to rerun.
