#!/usr/bin/env python3
"""
Score matches.csv against sample_key.csv, and check how much of that score is
an artefact of having tuned on the same 2,500 A rows.

    python3 score.py . matches.csv

Precision can only be measured on predictions whose A row is in the sample,
because those are the only rows for which the key lists every correct match
(including "no match at all").  Recall is over the key's 1,649 true pairs.
"""
import csv
import random
import sys
from collections import defaultdict

# these scripts live one level below reconcile.py / pipeline.py
import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))

from pipeline import load, build_index, candidates, evidence

D = sys.argv[1] if len(sys.argv) > 1 else "."
MATCHES = sys.argv[2] if len(sys.argv) > 2 else "matches.csv"

with open(D + "/sample_key.csv", newline="", encoding="utf-8") as f:
    key = list(csv.DictReader(f))
truth = defaultdict(set)
sampleA = set()
for r in key:
    sampleA.add(r["a_record_id"])
    if r["b_record_id"].strip():
        truth[r["a_record_id"]].add(r["b_record_id"])
NPAIRS = sum(len(v) for v in truth.values())

with open(MATCHES, newline="", encoding="utf-8") as f:
    preds = [(r[0], r[1]) for r in csv.reader(f) if len(r) == 2]

print(f"predictions: {len(preds):,}")
ins = [(a, b) for a, b in preds if a in sampleA]
tp = sum(1 for a, b in ins if b in truth[a])
fp = len(ins) - tp
P = tp / len(ins)
R = tp / NPAIRS
F1 = 2 * P * R / (P + R)
print(f"in-sample predictions: {len(ins)}  (tp {tp}, fp {fp})")
print(f"\n  precision {P:.4f}   recall {R:.4f}   F1 {F1:.4f}\n")

# Wilson interval on precision, to show how much the sample can actually say
n = len(ins)
z = 1.96
c = P + z * z / (2 * n)
d = z * ((P * (1 - P) / n + z * z / (4 * n * n)) ** 0.5)
den = 1 + z * z / n
print(f"  95% interval on precision: [{(c-d)/den:.4f}, {(c+d)/den:.4f}]")
rl = R - z * ((R * (1 - R) / NPAIRS) ** 0.5)
rh = R + z * ((R * (1 - R) / NPAIRS) ** 0.5)
print(f"  95% interval on recall   : [{rl:.4f}, {rh:.4f}]")
print(f"  -> F1 between {2*((c-d)/den)*rl/(((c-d)/den)+rl):.4f} and "
      f"{2*((c+d)/den)*rh/(((c+d)/den)+rh):.4f}")

# ----------------------------------------------------------------------
# grouped 5-fold check of the tier thresholds
# ----------------------------------------------------------------------
print("\n=== 5-fold check, grouped by A row ===")
print("Re-pick every tier threshold on 4 folds, score the held-out fold.")
A, B, idf, cdf, canon = load(D + "/register_a.csv", D + "/register_b.csv")
aidx = {rid: i for i, rid in enumerate(A.ids)}
bidx = {rid: j for j, rid in enumerate(B.ids)}
ix = build_index(B, cdf)
by_date = defaultdict(list)
for j in range(len(B.ids)):
    if B.date[j]:
        by_date[B.date[j]].append(j)

# the candidate pool reconcile.py actually faces -- no wider, or a tier's
# measured precision here would not be the precision it gets in deployment
rows = []
for a in sorted(sampleA):
    i = aidx[a]
    cand = set(candidates(A, i, ix, cdf))
    if A.ref[i]:
        cand.update(ix["ref"].get(A.ref[i], ()))
    if A.date[i]:
        cand.update(by_date[A.date[i]])
    for j in cand:
        cf, n, dq, aq = evidence(A, B, i, j)
        if cf:
            continue
        ta, tb = A.core[i], B.core[j]
        rows.append((a, B.ids[j],
                     bool(A.ref[i] and B.ref[j] and A.ref[i] == B.ref[j]),
                     bool(ta) and ta == tb,
                     dq and aq,
                     len(ta & tb) if (ta and tb) else 0,
                     bool(ta) and bool(tb) and (ta < tb or tb < ta),
                     (not A.suf[i] or not B.suf[j]
                      or not A.suf[i].isdisjoint(B.suf[j])),
                     n,
                     B.ids[j] in truth[a]))


def apply_rule(sub, n_subset=3, shared_min=2, n_shared=3):
    """Exactly the rule reconcile.py ships: T0 ref, T1 identical canonical
    core name, T2 exact date + exact address, T3 strict subset with
    n_subset agreeing columns and compatible suffixes, T4 at least
    shared_min shared core tokens with n_shared agreeing columns.
    shared_min=99 switches T4 off, which is how the folds can reject it."""
    out = set()
    for a, b, ref, same, t2, shared, subset, sufok, n, y in sub:
        if ref or same or t2:
            out.add((a, b))
        elif subset and sufok and n >= n_subset:
            out.add((a, b))
        elif shared >= shared_min and n >= n_shared:
            out.add((a, b))
    return out


def f1_on(pred, As):
    tp = sum(1 for a, b in pred if a in As and b in truth[a])
    fp = sum(1 for a, b in pred if a in As and b not in truth[a])
    np_ = sum(len(truth[a]) for a in As)
    if not (tp + fp) or not np_:
        return 0.0, 0.0, 0.0
    p, r = tp / (tp + fp), tp / np_
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


rnd = random.Random(0)
order = sorted(sampleA)
rnd.shuffle(order)
folds = [set(order[k::5]) for k in range(5)]
picks = []
scores = []
for k in range(5):
    test = folds[k]
    train = sampleA - test
    bestcfg, bestf1 = None, -1
    for ns in (2, 3, 4, 9):
        for sm in (2, 3, 99):
            for nsh in (2, 3, 4):
                cfg = (ns, sm, nsh)
                pred = apply_rule([r for r in rows if r[0] in train], *cfg)
                _, _, f = f1_on(pred, train)
                if f > bestf1:
                    bestcfg, bestf1 = cfg, f
    pred = apply_rule([r for r in rows if r[0] in test], *bestcfg)
    p, r, f = f1_on(pred, test)
    picks.append(bestcfg)
    scores.append(f)
    print(f"  fold {k}: subset n>={bestcfg[0]}, shared>={bestcfg[1]} "
          f"& n>={bestcfg[2]} | held-out P {p:.4f} R {r:.4f} F1 {f:.4f}")
print(f"\n  mean held-out F1 {sum(scores)/5:.4f}  "
       f"(min {min(scores):.4f}, max {max(scores):.4f})")
print(f"  thresholds picked: {picks}")
print(f"  full-sample F1 was {F1:.4f} -> optimism "
      f"{F1 - sum(scores)/5:+.4f}")
