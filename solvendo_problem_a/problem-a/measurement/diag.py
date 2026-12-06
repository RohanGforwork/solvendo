#!/usr/bin/env python3
"""Attribute every in-sample accepted pair to the tier that accepted it, so a
leak can be traced to one rule rather than guessed at.

    python3 diag.py .

The candidate pool here is exactly the one reconcile.py faces.  That matters:
the tier reported at the bottom as cut looked acceptable during tuning only
because the tuning scripts gathered a narrower pool than the implementation
did, and a tier's precision is meaningless against the wrong pool.
"""
import csv
import sys
from collections import defaultdict, Counter

# these scripts live one level below reconcile.py / pipeline.py
import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))

from pipeline import load, build_index, candidates, evidence

D = sys.argv[1] if len(sys.argv) > 1 else "."
A, B, idf, cdf, canon = load(D + "/register_a.csv", D + "/register_b.csv")
with open(D + "/sample_key.csv", newline="", encoding="utf-8") as f:
    key = list(csv.DictReader(f))
truth = defaultdict(set)
sampleA = set()
for r in key:
    sampleA.add(r["a_record_id"])
    if r["b_record_id"].strip():
        truth[r["a_record_id"]].add(r["b_record_id"])
NPAIRS = sum(len(v) for v in truth.values())
aidx = {rid: i for i, rid in enumerate(A.ids)}

ix = build_index(B, cdf)
by_date = defaultdict(list)
by_place_year = defaultdict(list)
for j in range(len(B.ids)):
    if B.date[j]:
        by_date[B.date[j]].append(j)
    if B.year[j]:
        for p in (B.place[j] or (None,)):
            by_place_year[(p, B.year[j])].append(j)

TIERS = ("T0 ref", "T1 same name", "T2 date+addr", "T3 subset n>=3",
         "T4 shared>=2 n>=3")

tier = {}          # (a,b) -> first tier that accepted it
counts = Counter()

for a in sorted(sampleA):
    i = aidx[a]
    ta, sa = A.core[i], A.suf[i]
    cand = set(candidates(A, i, ix, cdf))
    if A.ref[i]:
        cand.update(ix["ref"].get(A.ref[i], ()))
    if A.date[i]:
        cand.update(by_date[A.date[i]])
    for j in cand:
        conflict, n, dq, aq = evidence(A, B, i, j)
        if conflict:
            continue
        tb, sb = B.core[j], B.suf[j]
        key_ = (a, B.ids[j])
        t = None
        if A.ref[i] and B.ref[j] and A.ref[i] == B.ref[j]:
            t = "T0 ref"
        elif ta and ta == tb:
            t = "T1 same name"
        elif dq and aq:
            t = "T2 date+addr"
        elif ta and tb and n >= 3:
            if ((ta < tb or tb < ta)
                    and (not sa or not sb or not sa.isdisjoint(sb))):
                t = "T3 subset n>=3"
            elif len(ta & tb) >= 2:
                t = "T4 shared>=2 n>=3"
        if t and key_ not in tier:
            tier[key_] = t

for (a, b), t in tier.items():
    counts[(t, b in truth[a])] += 1

print(f"{'tier':22s} {'true':>6s} {'false':>6s} {'precision':>10s}")
tot_t = tot_f = 0
for t in TIERS:
    tv, fv = counts[(t, True)], counts[(t, False)]
    tot_t += tv
    tot_f += fv
    print(f"{t:22s} {tv:6d} {fv:6d} "
          f"{tv/(tv+fv) if tv+fv else 0:10.3f}")
print(f"{'TOTAL':22s} {tot_t:6d} {tot_f:6d} {tot_t/(tot_t+tot_f):10.3f}")
P = tot_t / (tot_t + tot_f)
R = tot_t / NPAIRS
print(f"\nP {P:.4f} R {R:.4f} F1 {2*P*R/(P+R):.4f}")

print("\n=== the false positives that survive ===")
for (a, b), t in sorted(tier.items()):
    if b not in truth[a]:
        i, j = aidx[a], B.ids.index(b)
        print(f"  [{t}] {a}|{b} truth={sorted(truth[a]) or 'NO MATCH'}")
        print(f"     A core={sorted(A.core[i])} suf={sorted(A.suf[i])} "
              f"jur={A.jur[i]} place={sorted(A.place[i])} yr={A.year[i]}")
        print(f"     B core={sorted(B.core[j])} suf={sorted(B.suf[j])} "
              f"jur={B.jur[j]} place={sorted(B.place[j])} yr={B.year[j]}")

# ----------------------------------------------------------------------
# the tier that was built, measured and cut.  Kept here because this is the
# measurement that cut it, and because it is the one error caught late.
# ----------------------------------------------------------------------
print("\n=== the tier that was CUT: match a nameless row on columns alone ===")
# Measured on the pool that tier actually faced when it was in the rule:
# the name/address/acronym indexes, plus ref, plus date, plus the place+year
# index that only it needed.  Counted after the tiers that preceded it in the
# chain, which is how the 3-true/64-false figure in claims.json was produced.
cut_t = cut_f = 0
examples = []
for a in sorted(sampleA):
    i = aidx[a]
    ta = A.core[i]
    cand = set(candidates(A, i, ix, cdf))
    if A.ref[i]:
        cand.update(ix["ref"].get(A.ref[i], ()))
    if A.date[i]:
        cand.update(by_date[A.date[i]])
    if not ta and A.year[i]:
        for p in (A.place[i] or (None,)):
            cand.update(by_place_year.get((p, A.year[i]), ()))
    for j in cand:
        conflict, n, dq, aq = evidence(A, B, i, j)
        if conflict or n < 2:
            continue
        tb = B.core[j]
        if ((A.ref[i] and B.ref[j] and A.ref[i] == B.ref[j])
                or (ta and ta == tb) or (dq and aq)):
            continue                      # an earlier tier already had it
        if ta and tb:
            continue                      # this tier only fired on nameless rows
        if B.ids[j] in truth[a]:
            cut_t += 1
        else:
            cut_f += 1
            if len(examples) < 6:
                examples.append((a, B.ids[j], i, j))
tot = cut_t + cut_f
print(f"  nameless row, >=2 of jurisdiction/place/year agree: "
      f"{cut_t} true, {cut_f} false, precision "
      f"{cut_t/tot if tot else 0:.4f}")
print("  -> far below the F1/2 inclusion threshold, so it is not in the rule.")
for a, b, i, j in examples:
    print(f"     {a}|{b} truth={sorted(truth[a]) or 'NO MATCH'} | "
          f"A jur={A.jur[i]} place={sorted(A.place[i])} yr={A.year[i]} "
          f"| B core={sorted(B.core[j])}")

nn = [i for i in range(len(A.ids)) if not A.core[i]]
tot = 0
for i in nn:
    c = set()
    if A.year[i]:
        for p in (A.place[i] or (None,)):
            c.update(by_place_year.get((p, A.year[i]), ()))
    tot += len(c)
print(f"  {len(nn)} A rows have no core name tokens at all, and they would "
      f"pull in {tot} candidates ({tot/max(1,len(nn)):.1f} each):")
print("  inside one city-and-year bucket those columns agree almost "
      "everywhere.")
