#!/usr/bin/env python3
"""Attribute every in-sample accepted pair to the tier that accepted it, so a
leak can be traced to one rule rather than guessed at."""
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

tier = {}          # (a,b) -> first tier that accepted it
counts = Counter()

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
        if conflict:
            continue
        tb = B.core[j]
        key_ = (a, B.ids[j])
        t = None
        if A.ref[i] and B.ref[j] and A.ref[i] == B.ref[j]:
            t = "T0 ref"
        elif ta and ta == tb:
            t = "T1 same name"
        elif dq and aq:
            t = "T2 date+addr"
        elif (not ta or not tb) and n >= 2:
            t = "T3 noname n>=2"
        elif ta and tb and n >= 3 and (ta < tb or tb < ta):
            if not A.suf[i] or not B.suf[j] or not A.suf[i].isdisjoint(B.suf[j]):
                t = "T4 subset n>=3"
        if t and key_ not in tier:
            tier[key_] = t

for (a, b), t in tier.items():
    counts[(t, b in truth[a])] += 1

print(f"{'tier':20s} {'true':>6s} {'false':>6s} {'precision':>10s}")
tot_t = tot_f = 0
for t in ("T0 ref", "T1 same name", "T2 date+addr", "T3 noname n>=2",
          "T4 subset n>=3"):
    tv, fv = counts[(t, True)], counts[(t, False)]
    tot_t += tv
    tot_f += fv
    print(f"{t:20s} {tv:6d} {fv:6d} "
          f"{tv/(tv+fv) if tv+fv else 0:10.3f}")
print(f"{'TOTAL':20s} {tot_t:6d} {tot_f:6d} {tot_t/(tot_t+tot_f):10.3f}")
P = tot_t / (tot_t + tot_f)
R = tot_t / NPAIRS
print(f"\nP {P:.4f} R {R:.4f} F1 {2*P*R/(P+R):.4f}")

print("\n=== the T3 false positives (nameless rows) ===")
shown = 0
for (a, b), t in tier.items():
    if t == "T3 noname n>=2" and b not in truth[a] and shown < 10:
        i = aidx[a]
        j = B.ids.index(b)
        print(f"  {a}|{b} truth={sorted(truth[a]) or 'NO MATCH'}")
        print(f"     A core={sorted(A.core[i])} jur={A.jur[i]} "
              f"place={sorted(A.place[i])} yr={A.year[i]} addr={A.addr[i]!r}")
        print(f"     B core={sorted(B.core[j])} jur={B.jur[j]} "
              f"place={sorted(B.place[j])} yr={B.year[j]} addr={B.addr[j]!r}")
        shown += 1

print("\n=== how many nameless A rows are there, and how many candidates do "
      "they pull in? ===")
nn = [i for i in range(len(A.ids)) if not A.core[i]]
print(f"A rows with no core name tokens: {len(nn)}")
tot = 0
for i in nn:
    c = set()
    if A.year[i]:
        for p in (A.place[i] or (None,)):
            c.update(by_place_year.get((p, A.year[i]), ()))
    tot += len(c)
print(f"  place+year candidates they generate: {tot} "
      f"({tot/max(1,len(nn)):.1f} each)")
