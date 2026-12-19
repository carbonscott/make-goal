#!/usr/bin/env python3
"""make-goal's built-in ledger and claims judge. Stdlib only; runs under python3 -I; writes nothing.
usage: python3 .goal/<slug>.judges/judge-ledger.py    the copy make-goal writes: slug and root from its own path
       python3 judge_ledger.py <slug>                   in the folder that holds .goal/ (root = that folder)

make-goal copies this file to .goal/<slug>.judges/judge-ledger.py, so a campaign is pinned to its own frozen
copy (arming pins the sha256 of the judge file its command names; a later make-goal update leaves it alone).
The done_when item reads "... proven by printing the output of `python3 .goal/<slug>.judges/judge-ledger.py`,
which ends in PASS." When its own folder is <slug>.judges inside a folder named .goal, the slug is <slug> and
the root is the folder holding .goal (arguments are ignored); else argv[1] is the slug and the root is the cwd.

Reads <root>/.goal/<slug>.ledger.json, <slug>.json (the contract) and <slug>.claims.json, and checks:
  ledger  a JSON object; 'iterations' a list of at least limits.min_iterations entries (default 1); each entry
          an object with n, thought, delegated (a list), integrated, new (non-empty text), remaining, none
          null; n runs 1, 2, ... N in file order.
  claims  only when the contract's operating_mode has a "claims" key: a JSON object with non-empty goal and
          slug and at least 1 claim; each claim's provenance one of verified, inherited, inferred; non-empty
          evidence on each verified or inherited claim. It cannot check that verified evidence cites an
          identifier from the conversation (it cannot read it); one output line says so.
Output: first a note line (claims not required, or the citation check it cannot make) once the contract is read;
then one line per failed check (at most 30) naming the file, the entry (1-based, then its 0-based JSON index) and
the field, and how to fix it: in gate-only mode an agent learns the format from these lines and the contract
alone. Last line "PASS (<k> checks)" or "FAIL (<j> of <k> checks failed)"; never a STATE line.
Exit 0 on PASS, 1 on FAIL. A file missing or not valid JSON is a failed check; any crash prints a FAIL line, exit 1.
No STATE line: it reads only .goal/, which the gate's fingerprint leaves out, so a STATE line could never go
stale. The gate counts every run of it until a later run of it: run it again after each ledger or claims edit.
"""
import json, os, sys

SHAPE = "{n, thought, delegated, integrated, new, remaining}"
CLAIM = "{id, provenance, evidence, claim}"
PROVENANCE = ("verified", "inherited", "inferred")
EVIDENCE = {"verified": "a verified claim cites the checkable artifact you surfaced (job id, PR#, SHA, output you printed)",
            "inherited": "an inherited claim names its source (the external source, or the subagent and its task)"}
NOTE_CITES = ("note: not checked: that each verified claim's evidence cites an identifier that appeared "
              "in the conversation (a judge cannot read the conversation)")
SHOWN = 30


def kind(v):
    for t, name in ((bool, "true/false"), (str, "text"), ((int, float), "a number"), (list, "a list"), (dict, "an object")):
        if isinstance(v, t):
            return name
    return "null"


def show(v):
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= 40 else s[:37] + "..."


def load(root, rel):
    """(object, None), or (None, what is wrong with the file)."""
    try:
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            v = json.load(f)
    except FileNotFoundError:
        return None, "is missing"
    except json.JSONDecodeError as e:
        return None, "is not valid JSON (line %d column %d: %s)" % (e.lineno, e.colno, e.msg)
    except UnicodeDecodeError:
        return None, "is not UTF-8 text"
    except (OSError, ValueError, RecursionError) as e:
        return None, "cannot be read (%s)" % type(e).__name__
    return (v, None) if isinstance(v, dict) else (None, "is %s, not a JSON object" % kind(v))


def text(d, key):
    """None when d[key] is non-empty text, else what is wrong with it."""
    if key not in d:
        return "has no field '%s'" % key
    if not isinstance(d[key], str):
        return "field '%s' is %s, not text" % (key, kind(d[key]))
    return None if d[key].strip() else "field '%s' is empty" % key


def locate(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    name = os.path.basename(here)
    if name.endswith(".judges") and len(name) > 7 and os.path.basename(os.path.dirname(here)) == ".goal":
        return name[:-7], os.path.dirname(os.path.dirname(here))
    return (argv[1], os.getcwd()) if len(argv) > 1 and argv[1] else (None, None)


def ledger_checks(check, root, lp):
    ledger, why = load(root, lp)
    if not check(ledger is not None, "%s %s; make-goal bootstraps it as {goal, slug, contract, created, limits, "
                 "iterations: []}" % (lp, why)):
        return
    lim = ledger.get("limits", {})
    floor = lim.get("min_iterations", 1) if isinstance(lim, dict) else None
    p = ("field 'limits' is %s, not an object" % kind(lim) if not isinstance(lim, dict) else
         "field 'limits.min_iterations' is %s, not a whole number" % show(floor))
    ok_floor = check(type(floor) is int and floor >= 0, "%s %s (make-goal writes limits from the contract's numbers)"
                     % (lp, p))
    its = ledger.get("iterations")
    p = "has no field 'iterations'" if "iterations" not in ledger else "field 'iterations' is %s, not a list" % kind(its)
    if not check(isinstance(its, list), "%s %s; it is a list of entries %s, one per iteration" % (lp, p, SHAPE)):
        return
    if ok_floor:
        check(len(its) >= floor, "%s has %d iteration%s, needs at least %d (limits.min_iterations): append one full "
              "entry %s per completed iteration" % (lp, len(its), "" if len(its) == 1 else "s", floor, SHAPE))
    for i, e in enumerate(its):
        where = "%s entry %d (iterations[%d])" % (lp, i + 1, i)
        if not check(isinstance(e, dict), "%s is %s, not an object %s" % (where, kind(e), SHAPE)):
            continue
        for f in ("n", "thought", "delegated", "integrated", "new", "remaining"):
            v = e.get(f)
            if v is None:
                p = ("has no field '%s'" if f not in e else "field '%s' is null") % f + "; each entry is " + SHAPE
            elif f == "n":
                p = None if type(v) is int and v == i + 1 else \
                    "field 'n' is %s, should be %d (n counts 1, 2, 3, ... in file order)" % (show(v), i + 1)
            elif f == "delegated":
                p = None if isinstance(v, list) else "field 'delegated' is %s, should be a list: one {agent, task, " \
                    "model, effort, rating} per subagent launched, [] for none" % kind(v)
            elif f == "new":
                p = text(e, f)
                p = p and p + "; name one decision or artifact that did not exist before this iteration"
            else:
                p = None
            check(p is None, "%s %s" % (where, p))


def claims_checks(check, root, clp, slug):
    cl, why = load(root, clp)
    if not check(cl is not None, "%s %s; the contract's operating_mode has a claims clause, so it is required: "
                 "{goal, slug, claims: [%s, ...]}" % (clp, why, CLAIM)):
        return
    for key, hint in (("goal", "the contract's goal"), ("slug", "the slug, " + slug)):
        p = text(cl, key)
        check(p is None, "%s %s; it holds %s" % (clp, p, hint))
    cs = cl.get("claims")
    p = ("has no field 'claims'" if "claims" not in cl else "field 'claims' is %s, not a list" % kind(cs)
         if not isinstance(cs, list) else "field 'claims' is empty")
    if not check(isinstance(cs, list) and cs, "%s %s; add at least 1 claim %s" % (clp, p, CLAIM)):
        return
    for i, c in enumerate(cs):
        where = "%s claim %d (claims[%d]%s)" % (clp, i + 1, i, ", id " + show(c["id"]) if isinstance(c, dict)
                                                and "id" in c else "")
        if not check(isinstance(c, dict), "%s is %s, not an object %s" % (where, kind(c), CLAIM)):
            continue
        pv = c.get("provenance")
        p = "has no field 'provenance'" if "provenance" not in c else "field 'provenance' is " + show(pv)
        if check(pv in PROVENANCE, "%s %s; use verified, inherited or inferred" % (where, p)) and pv in EVIDENCE:
            p = text(c, "evidence")
            check(p is None, "%s %s; %s" % (where, p, EVIDENCE[pv]))


def main(argv):
    slug, root = locate(argv)
    if not slug:
        print("FAIL (no slug: run the copy .goal/<slug>.judges/judge-ledger.py, or judge_ledger.py <slug> "
              "in the folder that holds .goal/)")
        return 1
    failed, count, notes = [], [0], []

    def check(ok, msg):
        count[0] += 1
        if not ok:
            failed.append(msg)
        return ok

    ledger_checks(check, root, ".goal/%s.ledger.json" % slug)
    cp = ".goal/%s.json" % slug
    contract, why = load(root, cp)
    if check(contract is not None, "%s (the contract) %s; without it the judge cannot tell whether a claims file "
             "is required" % (cp, why)):
        om = contract.get("operating_mode")
        if isinstance(om, dict) and "claims" in om:
            notes.append(NOTE_CITES)
            claims_checks(check, root, ".goal/%s.claims.json" % slug, slug)
        else:
            notes.append("note: claims not checked: the contract's operating_mode has no claims clause")
    for line in notes:
        print(line)
    for msg in failed[:SHOWN]:
        print("  failed: " + msg)
    if len(failed) > SHOWN:
        print("  ... and %d more failed checks: fix those above and run it again" % (len(failed) - SHOWN))
    if failed:
        print("FAIL (%d of %d checks failed)" % (len(failed), count[0]))
        return 1
    print("PASS (%d checks)" % count[0])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as e:
        print("FAIL (judge-ledger crashed: %s: %s)" % (type(e).__name__, " ".join(str(e).split())[:200]))
        sys.exit(1)
