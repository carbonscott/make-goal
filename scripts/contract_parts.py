#!/usr/bin/env python3
"""Split a contract's stopping rule into hook-sized parts. Stdlib only; used by arm-goal.sh and contract-hook.sh.
usage: contract_parts.py fits                                   "yes" if stdin is at most BUDGET UTF-16 units, else "no"
       contract_parts.py count <contract> <pin> <pointer>       how many parts the rule needs
       contract_parts.py part <contract> <pin> <i> <N> <source> <pointer>   print part i of N

Claude Code shows a SessionStart hook's stdout whole only up to 10,000 UTF-16 code units (an
astral-plane emoji counts as 2); one unit over and the model gets a file path and a short preview.
Each hook has its own limit, and outputs arrive in the order the hooks finish. So a rule too long
for one hook is printed by N hooks, each at most BUDGET units: a label naming part i of N, a newline,
its slice of the compact JSON of {done_when, bound}, a newline, and on part N the pointer line.
The slices, joined in order, are that JSON. Cuts fall between items, or inside one only when it
does not fit a part; never inside a surrogate pair, and no slice starts with the pointer's text.
"""
import json, sys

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


def pieces(contract):
    """The compact JSON of {done_when, bound}, in pieces that end at item boundaries."""
    with open(contract, encoding="utf-8") as f:
        c = json.load(f)
    dump = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    items = [dump(x) for x in c.get("done_when") or []]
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


def plan(contract, pin, pointer):
    """The slices, for the fewest parts whose label (longest source, part N of N) still leaves room."""
    rel = ".goal/" + contract.rsplit("/", 1)[-1]
    ps, d = pieces(contract), 1
    while True:
        top = 10 ** d - 1
        room = BUDGET - units(label(LONGEST_SOURCE, top, top, rel, pin)) - 2 - units(pointer) - 1
        parts = split(ps, room)
        if len(parts) <= top:
            return rel, parts
        d += 1


def main(a):
    sys.stdout.reconfigure(encoding="utf-8")
    if a[:1] == ["fits"]:
        print("yes" if units(sys.stdin.read()) <= BUDGET else "no")
    elif a[:1] == ["count"] and len(a) == 4:
        print(len(plan(a[1], a[2], a[3])[1]))
    elif a[:1] == ["part"] and len(a) == 7:
        contract, pin, i, n, src, pointer = a[1], a[2], int(a[3]), int(a[4]), a[5], a[6]
        rel, parts = plan(contract, pin, pointer)
        if len(parts) != n:                # same contract (the pin matched) but another split: re-arm
            if i == 1:
                sys.stdout.write("CONTRACT-HOOK ALERT (%s) \u2014 %s was armed in %d parts but now splits into %d; "
                                 "re-arm the goal. Until then judge the goal NOT met.\n%s\n" % (src, rel, n, len(parts), pointer))
            return 0
        if 1 <= i <= n:
            sys.stdout.write(label(src, i, n, rel, pin) + "\n" + parts[i - 1] + "\n" + (pointer + "\n" if i == n else ""))
    else:
        sys.stderr.write(__doc__.split("\n\n")[0] + "\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
