#!/usr/bin/env python3
"""
Problem A - The Reconciler.

    python3 reconcile.py register_a.csv register_b.csv matches.csv

Pure Python standard library: no numpy, no pandas, no scikit-learn, no
network access.  Single-threaded.

------------------------------------------------------------------------
How it decides
------------------------------------------------------------------------
Columns are treated as "filled or null", never as "wrong": a check fires only
when both sides carry a value.  After normalisation, filled values never
contradict each other across a true pair in the sample (1 of 1,649 does), so
a genuine contradiction is strong evidence of two different companies and is
used as a veto.

    VETO   jurisdiction differs, or the two place sets are disjoint, or the
           incorporation years differ  ->  never a match

    ACCEPT (any one of)
      T0   registry_ref digits match
      T1   canonical core-name token sets are identical
      T2   exact unambiguous incorporation date AND exact address
      T3   one core-name token set is a strict subset of the other
           AND >= 3 columns agree AND the legal suffixes are compatible
      T4   the two core-name token sets share >= 2 tokens
           AND >= 3 columns agree

Each tier was kept only because its measured precision on sample_key.csv beat
F1/2, the break-even point for adding pairs to a binary answer scored by F1:

    T0 ref              142 true,    0 false   P 1.000
    T1 same name      1,349 true,    5 false   P 0.996
    T2 date+addr          4 true,    0 false   P 1.000
    T3 subset            10 true,    0 false   P 1.000
    T4 shared tokens     16 true,    0 false   P 1.000

T4 is a conjunction and neither half survives alone.  Two shared tokens by
itself accepts 217 pairs at precision 0.161; it is the >= 3 agreeing columns
that turn the same test into 16 for 16.  Relaxing either side collapses it:
>= 2 shared tokens with n >= 2 is 35 true against 182 false.

One further tier was tried and dropped: matching a row whose name is empty or
suffix-only on its columns alone (>= 2 of jurisdiction/place/year agreeing)
scored 3 true against 64 false, because inside a single city-and-year bucket
those three columns agree almost everywhere.  There are 313 such rows per
register and no information in them to do better, so they are matched only by
registry_ref or by an exact date with an exact address.

Output is deliberately NOT one-to-one.  Both registers contain duplicate
records of the same company, so an A row may legitimately match several B
rows; among the sample's A rows with more than one accepted match, true pairs
outnumber false ones 152 to 24.  Tie-breaking to one best match per row was
measured and loses more recall than the precision it buys.
"""
import csv
import sys
from collections import defaultdict

from pipeline import build_index, candidates, evidence, load


def match(A, B, cdf):
    """-> sorted list of (a_record_id, b_record_id)."""
    out = set()

    # ---- indexes over B -------------------------------------------------
    ix = build_index(B, cdf)
    by_date = defaultdict(list)
    for j in range(len(B.ids)):
        if B.date[j]:
            by_date[B.date[j]].append(j)

    # ---- T0: registry_ref ----------------------------------------------
    for i, ref in enumerate(A.ref):
        if not ref:
            continue
        for j in ix["ref"].get(ref, ()):
            if not evidence(A, B, i, j)[0]:
                out.add((A.ids[i], B.ids[j]))

    # ---- T1-T3: everything else ----------------------------------------
    for i in range(len(A.ids)):
        ta = A.core[i]
        cand = candidates(A, i, ix, cdf)
        if A.date[i]:
            cand.update(by_date[A.date[i]])
        if not cand:
            continue

        sa = A.suf[i]
        aid = A.ids[i]
        for j in cand:
            conflict, n, date_agree, addr_agree = evidence(A, B, i, j)
            if conflict:
                continue
            tb = B.core[j]

            if ta and ta == tb:                                   # T1
                out.add((aid, B.ids[j]))
                continue
            if date_agree and addr_agree:                         # T2
                out.add((aid, B.ids[j]))
                continue
            if ta and tb and n >= 3:
                sb = B.suf[j]
                if ((ta < tb or tb < ta)                          # T3
                        and (not sa or not sb or not sa.isdisjoint(sb))):
                    out.add((aid, B.ids[j]))
                elif len(ta & tb) >= 2:                           # T4
                    out.add((aid, B.ids[j]))

    return sorted(out)


def main(argv):
    if len(argv) != 4:
        print(__doc__)
        return 2
    _, path_a, path_b, path_out = argv
    A, B, _idf, cdf, _canon = load(path_a, path_b)
    pairs = match(A, B, cdf)
    with open(path_out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerows(pairs)
    print(f"{len(pairs)} pairs -> {path_out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
