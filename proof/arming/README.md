# Proof harness: arming the /goal checker

Runs the test matrix and the two launcher campaigns behind the proof page for
`scripts/arm-goal.sh` and `scripts/contract-hook.sh`. Everything here calls the real
Claude Code; nothing is mocked.

```sh
mkdir -p ~/proofrun && cp -r proof/arming/{bin,contracts,matrix.json} ~/proofrun/
export PROOF_W=~/proofrun MG_SCRIPTS=$PWD/scripts
python3 $PROOF_W/bin/scenario.py A4        # one scenario, headless, with a live timeline
bash $PROOF_W/bin/start-take.sh            # the whole take, recorded (needs tmux, asciinema, jq)
```

The work folder must be named `proofrun`, and `$PROOF_W/demo` must already be a folder
Claude Code trusts, because the campaigns start interactive sessions there.
`matrix.json` holds each scenario and the expectation written before the run.

## The take of 2026-12-13

`results/` holds what that take measured: one JSON per scenario, the chapter times, the
campaign summary, and the read-back and summary screens as recorded. The proof page built
from it is a claude.ai artifact, "Goal checker arming proof".

To rebuild the page from a take: `python3 bin/figs.py out/figs.json`, `python3 bin/render.py
out/figs.json out/figs`, `node bin/shoot.js out/figs`, then `python3 bin/build_page.py
<dest>/index.html`. `build_page.py` expects `assets/player.css` and `assets/player.js.html`,
the inlined asciinema-player from proof-report's example page.

After the take, `bin/readback.sh` was changed so its last line counts every comparison. In
the take it counted only the 14 campaign checks.
