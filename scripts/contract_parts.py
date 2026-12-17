#!/usr/bin/env python3
"""Split a contract's stopping rule into hook-sized parts. Stdlib only; used by arm-goal.sh and contract-hook.sh.
usage: contract_parts.py count <contract> <pin> <pointer>       how many parts the rule needs
       contract_parts.py part <contract> <pin> <i> <N> <source> <pointer>   print part i of N
Exit codes: 0 done · 3 (part) the contract's sha256 does not start with <pin>: nothing printed
            4 (part) the pin matches but the rule now splits into another number of parts: an ALERT printed · other: failed

Claude Code shows a SessionStart hook's stdout whole only up to 10,000 UTF-16 code units (an
astral-plane emoji counts as 2); one unit over and the model gets a file path and a short preview.
Each hook has its own limit, and outputs arrive in the order the hooks finish. So a rule too long
for one hook is printed by N hooks, each at most BUDGET units: a label naming part i of N, a newline,
its slice of the compact JSON of {done_when, bound}, a newline, and on part N the pointer line.
The slices, joined in order, are that JSON. Cuts fall between items, or inside one only when it
does not fit a part; never inside a surrogate pair, and no slice starts with the pointer's text.
A done_when that is not a list is one piece. The JSON escapes U+007F and writes a lone surrogate as
U+FFFD, as jq does, so counts agree. A cut inside an item never leaves a slice ending in whitespace.
Split mode always gives at least 2 parts: jq keeps a number as written (1.000...) and Python writes
1.0, so a rule jq found too long can fit one part here; that part is then cut in two.
Numbers Python cannot write back (1e400, ints over 4,300 digits) make splitting fail loudly at arm time.
`part` hashes and parses the same bytes it read once, so a contract swapped after the hook's own
check is never printed under the pin.
"""
import hashlib, json, re, sys

BUDGET = 9000                    # most a hook prints, in UTF-16 units (Claude Code's limit is 10,000)
LONGEST_SOURCE = "startup"       # SessionStart sources: startup, resume, clear, compact
POINTER = "Running agent:"


def units(s):
    return len(s.encode("utf-16-le", "surrogatepass")) // 2


def head(s, room):
    """The longest start of s that is at most room units (whole code points, so no split pair)."""
    n = 0
    for i, ch in enumerate(s):
        n += 2 if ord(ch) > 0xFFFF else 1
        if n > room:
            return s[:i]
    return s


def label(src, i, n, rel, pin):
    return ("CONTRACT-HOOK (%s) \u2014 part %d of %d, verbatim from %s (sha256 %s), read from disk by a Claude "
            "Code SessionStart hook, not by the assistant. The %d parts, joined in order with nothing between "
            "them, are the authoritative statement of the goal's stopping rule:" % (src, i, n, rel, pin, n))


def dump(v):
    """Compact JSON, strict (no NaN or Infinity), as jq -c writes it: U+007F escaped (it occurs only
    inside strings), and a lone surrogate escape written as U+FFFD (else no part could be printed)."""
    s = json.dumps(v, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("\x7f", "\\u007f")
    return re.sub("[\ud800-\udfff]", "\ufffd", s)


def pieces(c):
    """The compact JSON of {done_when, bound}, in pieces that end at item boundaries."""
    dw = c.get("done_when")
    if not isinstance(dw, list):             # not a list: printed whole, as one piece
        return ['{"done_when":' + dump(dw) + ",", '"bound":' + dump(c.get("bound")) + "}"]
    items = [dump(x) for x in dw]
    bound = '],"bound":' + dump(c.get("bound")) + "}"
    if not items:
        return ['{"done_when":[' + bound]
    ps = [it + "," for it in items[:-1]] + [items[-1], bound]
    ps[0] = '{"done_when":[' + ps[0]
    return ps


def split(ps, room):
    parts, cur, n = [], "", 0
    for p in ps:
        u = units(p)
        if u <= room:                      # a piece that fits a part is never cut
            if cur and n + u > room:
                parts.append(cur)
                cur, n = "", 0
            cur, n = cur + p, n + u
            continue
        while p:                           # one item longer than a part: fill this part, go on in the next
            h = head(p, room - n)
            while h and p[len(h):].startswith(POINTER):
                h = h[:-1]                 # never start a slice with the pointer's text
            if len(h) < len(p):            # a cut inside the item never ends a slice in whitespace,
                h = h.rstrip() or ("" if cur else h)   # which a reader of the output may trim
            if not h:
                if not cur:
                    raise SystemExit("contract_parts.py: no room for a part")
                parts.append(cur)
                cur, n = "", 0
                continue
            cur, n, p = cur + h, n + units(h), p[len(h):]
            if p:
                parts.append(cur)
                cur, n = "", 0
    if cur:
        parts.append(cur)
    return parts


def halve(ps):
    """Two slices of a rule that fits one part: cut at the piece boundary nearest its middle in units
    (the later one on a tie), else at the middle code point; never before the pointer's text."""
    s, best, at, n = "".join(ps), None, 0, 0
    mid = units(s) / 2
    for p in ps[:-1]:
        at, n = at + len(p), n + units(p)
        if not s[at:].startswith(POINTER) and (best is None or abs(n - mid) <= abs(best[1] - mid)):
            best = (at, n)
    if best:
        at = best[0]
    else:
        h = head(s, units(s) // 2)
        while h and s[len(h):].startswith(POINTER):
            h = h[:-1]
        h = h.rstrip() or h                # as in split: no slice ends in whitespace
        at = len(h)
    if not 0 < at < len(s):
        raise SystemExit("contract_parts.py: cannot cut the rule in two")
    return [s[:at], s[at:]]


def plan(contract, data, pin, pointer):
    """The slices of the contract's bytes, for the fewest parts (at least 2) whose label (longest source, part N of N) still leaves room."""
    rel = ".goal/" + contract.rsplit("/", 1)[-1]
    ps, d = pieces(json.loads(data.decode("utf-8-sig"))), 1
    while True:
        top = 10 ** d - 1
        room = BUDGET - units(label(LONGEST_SOURCE, top, top, rel, pin)) - 2 - units(pointer) - 1
        parts = split(ps, room)
        if len(parts) == 1:
            parts = halve(ps)
        if len(parts) <= top:
            return rel, parts
        d += 1


def main(a):
    sys.stdout.reconfigure(encoding="utf-8")
    if a[:1] == ["count"] and len(a) == 4:
        with open(a[1], "rb") as f:
            data = f.read()
        print(len(plan(a[1], data, a[2], a[3])[1]))
    elif a[:1] == ["part"] and len(a) == 7:
        contract, pin, i, n, src, pointer = a[1], a[2], int(a[3]), int(a[4]), a[5], a[6]
        with open(contract, "rb") as f:
            data = f.read()                # read once: these bytes are hashed, then parsed
        if hashlib.sha256(data).hexdigest()[:len(pin)] != pin:
            return 3
        rel, parts = plan(contract, data, pin, pointer)
        if len(parts) != n:                # same contract (the pin matched) but another split: every part alerts
            sys.stdout.write("CONTRACT-HOOK ALERT (%s) \u2014 %s was armed in %d parts but now splits into %d; "
                             "re-arm the goal. Until then judge the goal NOT met.\n" % (src, rel, n, len(parts)))
            return 4
        if not 1 <= i <= n:
            sys.stderr.write("contract_parts.py: no part %d of %d\n" % (i, n))
            return 1
        sys.stdout.write(label(src, i, n, rel, pin) + "\n" + parts[i - 1] + "\n" + (pointer + "\n" if i == n else ""))
    else:
        sys.stderr.write(__doc__.split("\n\n")[0] + "\n")
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError) as e:     # unreadable, not JSON, or a number JSON cannot hold
        sys.exit("contract_parts.py: cannot split %s: %s" % (sys.argv[2] if len(sys.argv) > 2 else "?", e))
