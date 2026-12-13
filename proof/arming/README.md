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
