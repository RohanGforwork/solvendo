# Prompt history — Problem A (The Reconciler)

## What is in this folder

| file | what it is |
|---|---|
| `session-claude-code-raw.zip` | **The actual transcript.** Full conversation from the Claude Code session that built Problem A, plus its subagent transcripts and session metadata. Unedited machine export. |
| `HANDOFF.md` | Notes I wrote at the end of an **earlier** chat session, before moving to Claude Code. This is where the Claude Code session started from, so it is part of the history. |
| `README.md` | This file — a reading guide, written after the fact. |

**Read the zip, not this file, if you want the untidy version.** This README is a
narrative I wrote at the end; it is accurate but it is a summary, and summaries
flatter. The zip is the real thing, including the bits where I was wrong for
several turns in a row.

Two gaps I should flag rather than let you discover:

- The **earlier chat session** that produced `HANDOFF.md` is not exported — that
  tool kept no usable export, so `HANDOFF.md` is all that survives of it. The
  brief says to say so in one line if that happens.
- Problem B was started in this session and then moved to a separate one, so its
  history lives with Problem B, not here.

---

## Where this session began

`HANDOFF.md` arrived with a lot already decided: the data had been characterised,
a registry_ref rule had been built and validated, and a plan for the name-matching
stage existed. The plan's headline idea was scikit-learn TF-IDF plus nearest
neighbours, with a logistic regression trained on `sample_key.csv`.

**None of that plan survived.** Not because it was wrong, but because measuring it
first made most of it unnecessary.

---

## The sequence, including the parts that went wrong

### 1. Re-measuring the handoff (nothing taken on trust)

I re-derived every number in `HANDOFF.md` from the CSVs. All of them held: row
counts, empty rates, the key's structure (2,500 A rows, 1,649 true pairs, 920 with
no match), jurisdiction agreeing in 100% of true pairs, registry_ref digits
matching 142/142.

Two things the handoff had slightly wrong or hadn't checked:

- "~4% of true pairs have completely different names (71/1,649)" — the real figure
  is 61, i.e. 3.7%.
- The sample's A-record ids are spread evenly across the id range (~250 per
  5,000-id band). Nobody had checked this, and it is what licenses extrapolating
  the 5% sample to the whole file at all.

I also found two things that mattered more than any of it:

- **scikit-learn and scipy were not installed**, and the target is a clean offline
  Linux box. The handoff's whole Stage 2 rested on them. Bundling wheels for an
  offline machine is the most likely way to score zero ("if we cannot run it, we
  cannot score it"), so I decided to try standard-library-only first and see how
  far it got. It got all the way; there is no numpy in the final answer.
- The PDF would not open with my file reader (`pdftoppm` missing). `pdftotext`
  worked. Trivial, but it is why the first tool call in the transcript fails.

**First real error, mine:** my first measurement of the exact-name baseline
returned precision 0.196 with 3,979 false positives, and I briefly believed that
name equality was near-worthless. It was a bug: 327 B rows have blank names, which
all normalise to the same empty key and collide with each other. Excluding them
gives precision 0.946. The empty-name bucket stayed a hazard for the rest of the
session and bit me again later.

### 2. The registry_ref rule — measuring a rule nobody could falsify

The handoff's Stage 1 rule had been through five revisions. I implemented it
verbatim and ablated it:

| variant | in-sample result |
|---|---|
| full rule as written | 142 right, 0 wrong |
| accept every ref match, no guards | 142 right, 0 wrong |
| conflict veto only | 142 right, 0 wrong |

All identical. The 17 pairs the guards reject contain **no sample A rows at all**,
so nothing in the data can say whether rejecting them is right. Five revisions had
been spent tuning an unfalsifiable branch.

Worth keeping anyway: a shared ref is ~1,300× more likely than chance (1.95
collisions expected at random, 2,580 observed), and the rule adds 59 true pairs the
name matching misses — F1 0.739 → 0.767.

But its "different names" branch was **actively harmful**. Applied to all known
true pairs with wildly different names, it would wrongly reject 18% of them. And
most of its deferrals were provably the same company once you noticed that the
locality leaks between the `city` and `address_line` columns — `city` of
`243 Phase II, Nantes` against a `city` of `Nantes`. Comparing city-to-city and
address-to-address only, the rule saw nothing.

That observation — **pool `city` and `address_line` into one "place" set** — came
out of debugging this rule and ended up mattering everywhere. It cut the conflict
veto's cost on true pairs from 3 to 1.

The branch was dropped. Stage 1 became: ref digits match and no filled column
conflicts.

### 3. The name stage — one measurement changed the whole design

Before writing any matcher I counted the name vocabulary. **About 3,000 distinct
core tokens across 100,000 rows**, and the misspellings are almost all singletons
(`chemicasl` ×4, `tehcnologies` ×2, `metaals` ×4) while the correct spelling
appears thousands of times.

That reframes the problem completely. Typo tolerance does not need fuzzy matching
over 2.5 billion pairs; it needs **repairing a 3,000-word vocabulary once**. Map
every rare token to the most frequent token within edit distance 1, via an index of
single-deletion variants (which catches substitutions, insertions, deletions and
transpositions alike). After that, matching is set comparison, which is fast enough
in pure Python that the 90-second budget stopped being a design constraint.

Recall on the identical-name tier went 0.586 → 0.873 from that one change.

**Second real error, mine:** my first threshold sweep (`tune.py`) was
contaminated. I had stacked the sweeps on top of a base that already included an
exact-address tier carrying 153 false positives, so every threshold looked bad and
I nearly concluded that fuzzy name scoring could not pay. Re-running on a clean
base reversed it. The script is not in the submission — `measurement/` holds
only `score.py` and `diag.py` — but the mistake is recorded here rather than
quietly dropped.

### 4. Things I built, measured, and threw away

This is most of the work.

- **Per-row tie-breaking.** Obvious idea: when one A row has several accepted
  matches, keep the best. Measured: among the 86 such rows, true pairs outnumber
  false **152 to 24** — the registers really do contain duplicate records of the
  same company. Every tie-break variant lost more recall than it bought. Dropped.
- **Exact-address matching.** Precision 0.676. Addresses repeat (`240 Industrial
  Estate, Koln` is not unique). Dropped as a standalone tier; kept only in
  combination with an exact date, where it is 4 for 4.
- **IDF-weighted containment.** Measured that high-containment candidates which are
  *not* strict subsets number exactly **zero**. So the whole weighted-containment
  score collapses to "one name contains the other", and the IDF machinery came out
  — simpler and faster.
- **A rare-stem typo rescue** (`kalwan`/`kalyan`). Marginal precision 0.500, a coin
  flip, because the generator plants near-identical stems as both matches and
  non-matches. Dropped rather than bet on it.
- **Date + place routes for renamed companies.** Several variants, all landing just
  under the inclusion threshold. Dropped.
- **The logistic regression from the handoff's plan.** Never built. By the time the
  normalisation was right, a four-tier rule was at precision 0.997 and there was
  nothing for a model to learn that would not have been fitting noise.

The test throughout: with a binary answer scored by F1, adding a batch of pairs
helps only if its marginal precision beats **F1/2 ≈ 0.475**. That one inequality
decided every tier.

### 5. The mistake I am least pleased about

I found that the true pairs still being rejected were overwhelmingly **single-token
abbreviation substitutions** — `infra`/`infrastructure`, `chem`/`chemicals`,
`pharma`/`pharmaceuticals`, `elec`/`electronics` — 56 of 75. My vocabulary repair
had skipped every one, because it assumed a frequent token is correctly spelled,
and abbreviations are frequent.

Mining `sample_key.csv` for recurring one-token substitutions produced exactly four,
all prefix truncations whose full form is ~4.5× more frequent. The tempting move was
to hard-code those four. Instead I encoded the **pattern** — a token that is a prefix
of a token at least three times more frequent is a truncation of it — so the
once-seen cases of the same shape (`tex`/`textiles`, `see`/`seeds`, `son`/`sons`)
are repaired too, and the rule has some chance of transferring to your hidden files
rather than to these four words.

### 6. The error that cost the most, and how it surfaced

I wrote the final `reconcile.py`, ran it, and scored **F1 0.9349** — against the
0.9519 my tuning had predicted. 69 false positives where I expected 7.

Rather than guess, I wrote `measurement/diag.py` to attribute every accepted pair
to the tier that accepted it:

```
tier                   correct  wrong  precision
T0 registry_ref            142      0     1.0000
T1 identical name        1,349      5     0.9963
T2 date + address            4      0     1.0000
T3 nameless row              3     64     0.0455   <-- here
T4 subset name              10      0     1.0000
```

The nameless-row tier — match a row with no usable name on its columns alone —
had looked acceptable during tuning and was catastrophic in deployment. The reason
is instructive: **in the implementation I had added a place+year index that the
tuning scripts did not have.** It widened the candidate pool from a handful to ~9
per nameless row, and "jurisdiction, place and year all agree" is nearly universal
inside a single city-and-year bucket. One A row, `A006213` (GB / Birmingham /
1972), produced six false positives by itself.

A tier's precision is only meaningful against the candidate pool it will actually
face. Deleting the tier took F1 to **0.9528**.

A smaller version of the same thing: after deleting the tier, my cross-validation
script was still scoring the *old* rule, so its "optimism +0.0173" was meaningless
until I fixed it to match what ships. It then read **+0.0014**.

### 7. Two bugs found only because of paranoid checking

- **Nondeterminism.** Two consecutive full runs produced 29,713 and 29,714 pairs.
  Cause: the vocabulary repair broke ties with `max()` over a **set of strings**, and
  Python randomises string hashing per process, so a two-way tie resolved differently
  between runs. Fixed by making the tie-break total. Output is now byte-identical
  across `PYTHONHASHSEED` 0, 1, 42, 999 and 31337.
- **A stale answer I nearly shipped.** My `run.sh` end-to-end test silently failed —
  I had put a Windows-style path into a POSIX `PATH`, so the Microsoft Store `python3`
  stub won — and `matches.csv` was a pre-fix copy. Caught only because the row count
  disagreed with the determinism check by one.

### 8. Corrections I made to my own earlier claims

Kept here because they are the honest record:

| I said | actually |
|---|---|
| exact-name precision 0.196 | 0.946 — my first run collided all the blank names |
| the 327-row empty-name bucket includes suffix-only names | there are **zero** suffix-only names; 327 is just the blank count, and my inference was built on a rounding artefact in a displayed percentage |
| 72 of the 144 missed pairs are renamed companies | **60** (68 never reached by blocking). The 72 came from an earlier configuration; this was already written into `claims.json` and had to be corrected there |
| subset-name tier at n≥2 has marginal precision 0.558 | that figure included pairs already accepted at n≥3; the **incremental** batch is 13 of 32 = 0.406, below threshold. The shipped rule was right, my framing of the number was not |
| run.sh takes 9.4 s | 9.4 s was measured in-process and unpinned; **11.5 s** pinned to one core is the number to plan against |

---

## Where it ended

```
precision 0.9967   recall 0.9127   F1 0.9528      (sample)
mean held-out F1 0.9515 over 5 folds grouped by A row, optimism +0.0014
11.5 s on one core of a 90 s budget, 198 MB, standard library only
byte-identical output across five hash seeds
```

Final rule, after everything above:

```
VETO    jurisdiction differs, place sets disjoint, or years differ
ACCEPT  T0  registry_ref digits match
        T1  canonical core-name token sets identical
        T2  exact unambiguous date AND exact address
        T3  one name a strict subset of the other, >=3 columns agree,
            legal suffixes compatible
```

The honest remaining gap is not a tuning problem: of the true pairs still missed,
60 in every 144 are companies the register **renamed outright**, sharing no name
token at all with their counterpart. Those are reachable only by ref, date or
address, and `claims.json` puts expected recall at 0.91 for that reason rather than
claiming more.

The last thing I did before writing this was check whether the ~20,000 "missing"
records were a failure. They are not: 36.8% of file A has no counterpart in B at
all, roughly 33,000 true pairs exist, and a padded 50,000-row answer would score
F1 0.795 even with perfect recall.
