# Solvendo Internship 2026 — Handoff (Problem A: The Reconciler)

Session date: Fri 4 Dec 2026 (chat session, before moving to Claude Code)
Deadline: **Sun 6 Dec 2026, 23:59 IST** → send `yourname.zip` to hr@solvendo.io
Data folder: `C:\Users\Rohan\Downloads\solvendo-problem-a\`

---

## 1. The task (both problems, short)

The PDF has two problems; **both must be submitted**, one folder each in the zip.

### Problem A — The Reconciler (this handoff's focus)
- Input: `register_a.csv`, `register_b.csv` (50,000 rows each). Same company often appears in both, with names written differently.
- Output: `matches.csv` — `a_record_id,b_record_id`, **no header**, one row per matching pair.
- Constraints: `./run.sh register_a.csv register_b.csv matches.csv` must run in **< 90 s, 1 CPU core, no internet, clean Linux**, on a **hidden** pair of files. Bundle dependencies or give exact steps in `SETUP.md`.
- Also submit: code, and `claims.json`:
  ```json
  { "expected_precision": 0.00, "expected_recall": 0.00,
    "expected_f1": 0.00, "how_you_measured": "one paragraph" }
  ```
- Scoring: **F1** on the hidden files. `sample_key.csv` = correct answers for 2,500 A rows (a sample — use it to measure, don't overfit).
- Format checker: `python3 check_format.py matches.csv` (IDs must match `A\d{6}` / `B\d{6}`, no header, no duplicate pairs).

### Problem B — The Verifier (not started)
- 30 geopolitics claims (`claims.json` input — **same filename as Problem A's output claims.json; keep folders separate**).
- For each: verdict `supported` / `contradicted` / `unverifiable`, confidence 0.34–1.0, primary source (official document only, not news), one-line reasoning. Judge as of the claim's `as_of` date.
- Scored by Brier score → give honest confidence. Also submit `claims_check.json` (expected_correct, expected_brier, how_you_measured).

### Both
- AI use allowed. **Send prompt history** (untidy version is fine — include this chat).
- Checklist: both problems in archive, exact file names/formats, format checkers pass, Problem A runs on clean offline Linux, expected scores included, prompt history included.

---

## 2. Files in the data folder

| File | Notes |
|---|---|
| `register_a.csv` | 50,000 rows, IDs `A000000`… |
| `register_b.csv` | 50,000 rows, IDs `B000000`… |
| `sample_key.csv` | header `a_record_id,b_record_id`; 2,569 rows; 2,500 unique A rows. **Empty `b_record_id` = A row has no match.** |
| `check_format.py` | format checker only, no scoring |

Columns: `record_id, name, jurisdiction, city, address_line, incorporated, registry_ref`

---

## 3. Data findings (measured, not assumed)

### 3.1 Empty-value rates (A and B nearly identical)
| Column | Empty |
|---|---|
| name | 0.6% |
| jurisdiction | 8% |
| city | 22% |
| incorporated | 38% |
| address_line | 55% |
| registry_ref | 72% |

### 3.2 Sample key structure
- 2,500 A rows; **920 (37%) have NO match** → false positives are a real risk.
- 1,649 true pairs.
- **66 A rows match >1 B row**; 2 B rows match >1 A row → **not one-to-one. Do NOT remove a row after its first match.**
- Cause: **within-file duplicates** (same company entered twice in one file, often sharing the same registry_ref).
- Estimated total true pairs in full data ≈ 1,649 / 2,500 × 50,000 ≈ **33,000**.

### 3.3 Names
- Exact name equal in only **16%** of true pairs; **33%** after lowercasing.
- Variation types seen:
  - case: `DRAODA GLOBAL ENGINEERING NV` / `draoda global engineering nv`
  - extra spaces: `Nirayer  & Co` / `Nirayer & Co`
  - typos: `Beariings`, `Txetiles`, `Pet. Ltd` (for Pte Ltd)
  - abbreviations: `Inds.`, `Engg`, `O/S` (Overseas), `Elec.`, `Intl.`, `Bros.`, `P Ltd`
  - legal suffix variants: `SARL`/`S.A.R.L.`, `SA`/`S.A`, `Pte Ltd`/`PTE. LTD.`, `Ltd`/`Limited`, `KK`/`Kabushiki Kaisha`, `AG`/`Aktiengesellschaft`, `LLC`/`L.L.C.`, `Inc`/`Incorporated`, `&`/`and`
  - truncation: `Solzon Glob` ↔ `Solzon Global Chemicals LLC`, `YORYER UNIT` ↔ `YORYER UNITED SEEDS KABUSHIKI KAISHA`
  - acronyms possible (e.g. JSW ↔ Jindal South West) — need acronym key in blocking.
- **~4% of true pairs (71/1,649) have completely different names** (string similarity < 0.5), e.g.
  `YORAVI INTERNATIONAL ENTERPRISES CORP` ↔ `Lorind Brothers Glass Corporation`.
  The PDF does **not** mention renames — this is observed from the key. The key counts them as matches, so they can only be found via ref / address / date.
- Some names are empty (0.6%).

### 3.4 Other columns
- **jurisdiction**: agrees in **100%** of true pairs where both filled → disagreement = strong reject.
- **city**: agrees 83% raw; nearly all differences are **3-letter codes** (`Singapore`↔`SIN`, `Abu Dhabi`↔`ABU`, `PAR`, `TOK`, `MUM`…). Compare first 3 letters.
  - **Values in wrong column**: city can contain an address, e.g. `194 Chambers, Paris`. Take text after last comma before comparing.
- **address_line**: of 323 true pairs with both filled, 320 match exactly. Others are partial (`Chennai` vs `292 Works, Chennai`).
- **incorporated**: formats seen `24/06/1964`, `05/19/1982` (US), `24 Jun 1964`, `1964-06-24`, `1964`. Ambiguous dd/mm vs mm/dd (e.g. `03/09/2016`) → compare **year**, and full date only when unambiguous.
  - **Junk placeholders**: `-`, `0000-00-00`, invalid dates like `31/02/1990` → treat as **null**. After cleaning, year conflicts among true pairs = **0**.
- **registry_ref**: format `A` + 8 digits / `B` + 8 digits. The PDF says "different in the two files", but **only the prefix letter differs — digits are identical for the same company.**
  - All 142 sample true pairs with both refs filled have identical digits.
  - Within-file duplicate refs exist (312 A rows, 302 B rows share digits) = duplicate records of the same company.
  - Only ~9% of true pairs have a ref on both sides → high precision, low coverage.

### 3.5 Columns filled on BOTH sides, per true pair (jurisdiction, city, address, incorporated)
| # filled both sides | true pairs |
|---|---|
| 0 | 59 |
| 1 | 400 |
| 2 | 704 |
| 3 | 419 |
| 4 | 67 |
→ A rule like "≥2 columns must agree" would drop **at least 28%** of true pairs. Rejected that idea.

### 3.6 Is data "true / null" or "true / null / false"?
PDF only describes values as empty or written differently — never wrong. Data agrees: after normalisation (city 3-letter, junk dates → null, city from last comma), filled values don't contradict across true pairs. **So: null ≠ different; a real disagreement after normalisation means different companies.**

---

## 4. Decisions made

1. **Null is never a disagreement.** A check only fires if both sides are filled.
2. **Clean before matching**: `-`, `0000-00-00`, invalid dates → null; city → part after last comma → first 3 letters lowercase; jurisdiction uppercase.
3. **Not one-to-one**: keep all pairs; don't remove matched rows.
4. Disagreement is more informative than agreement. Column strength:
   | Column | If agrees | If disagrees |
   |---|---|---|
   | incorporated full date | strong | strong reject |
   | incorporated year | medium | strong reject |
   | address_line | medium | weak |
   | city (3-letter) | weak | medium/strong |
   | jurisdiction | very weak | **strong reject** |
5. **Stage 1 = registry_ref rule (final, validated — see §5).**
6. Output is binary (no per-pair confidence in Problem A). Rule of thumb: include a pair if P(correct) > ~F1/2.

---

## 5. Stage 1 — registry_ref rule (FINAL, 100% on sample)

```
clean values first (junk → null, city normalised, year extracted)

if ref digits (ref[1:]) match between A row and B row:
    if any column filled on BOTH sides conflicts:
        city[:3] differs  OR  jurisdiction differs  OR  incorporated year differs
        → not accepted here; send pair to Stage 2 (normal matching)
    if names completely different (SequenceMatcher ratio < 0.5, both names present):
        accept only if city OR year OR address_line agrees (both filled, equal)
        else → send to Stage 2
    else:
        accept → matches.csv
```

### Results
| | Value |
|---|---|
| Ref-joined pairs (full data) | 2,580 |
| Accepted | **2,563** |
| Rejected (sent to Stage 2) | 17 (none in sample — unverifiable) |
| Sample accepted / correct | **142 / 142** (0 wrong) |
| Sample true ref pairs found | **142 / 142** |

Caveat: 0 errors in 142 → error rate on hidden data probably < ~2% (95% bound), not proven 0. Covers only ~9% of true pairs.

### Rule evolution (what was tried)
| Version | Accepted | Sample result | Problem |
|---|---|---|---|
| Accept all ref matches | 2,580 | 142/142 | no protection against planted ref collisions |
| Reject if name different / city / jur / year differ | 2,479 | 138/138, but 4 true pairs rejected | name rule lost 3 renamed pairs; city bug lost 1 |
| Same checks in both name branches | — | — | name check had no effect (identical branches) |
| Diff name → accept if city/jur or year agrees | 2,575 | 141/141 | jurisdiction-only is weak proof; no conflict check before accepting |
| **Final (above)** | **2,563** | **142/142, recall 142/142** | — |

The 4 pairs that drove changes:
- `A000930` YORAVI INTERNATIONAL ENTERPRISES CORP ↔ `B034658` Lorind Brothers Glass Corporation (same address "266 Works, Manchester")
- `A006289` Kritiith Overseas Pigments Pte Ltd ↔ `B025145` Haloss International Ceramics Pte Ltd (SG, Singapore, 2016)
- `A043483` Obsidian Exports Timber Private Limited ↔ `B035558` Yashuna Overseas Technologies P Ltd (IN, Kolkata, 2007)
- `A024847` Orvuna National Fasteners Co., Ltd. ↔ `B040181` Orvuna National Fasteners Co Ltd — A's **city = "194 Chambers, Paris"** (address in city column) → fixed by last-comma rule.

### Reference implementation (used for validation)
```python
import pandas as pd, difflib, re
from datetime import datetime

a = pd.read_csv('register_a.csv', dtype=str)
b = pd.read_csv('register_b.csv', dtype=str)

def yr(s):
    if not isinstance(s, str): return None
    s = s.strip()
    if re.fullmatch(r'\d{4}', s): return None if s == '0000' else s
    for f in ('%d/%m/%Y', '%m/%d/%Y', '%d %b %Y', '%Y-%m-%d'):
        try: return str(datetime.strptime(s, f).year)
        except ValueError: pass
    return None   # junk like '-', '0000-00-00', '31/02/1990'

city = lambda s: s.split(',')[-1].strip()[:3].lower() if isinstance(s, str) else None
st   = lambda s: s.strip().lower() if isinstance(s, str) else None

ra = a.dropna(subset=['registry_ref']).assign(d=lambda x: x.registry_ref.str[1:])
rb = b.dropna(subset=['registry_ref']).assign(d=lambda x: x.registry_ref.str[1:])
j = ra.merge(rb, on='d', suffixes=('_a', '_b'))

accepted, to_stage2 = [], []
for _, r in j.iterrows():
    p = (r.record_id_a, r.record_id_b)
    checks = [(city(r.city_a), city(r.city_b)),
              (st(r.jurisdiction_a), st(r.jurisdiction_b)),
              (yr(r.incorporated_a), yr(r.incorporated_b))]
    if any(x and y and x != y for x, y in checks):
        to_stage2.append(p); continue
    diff_name = (isinstance(r.name_a, str) and isinstance(r.name_b, str) and
                 difflib.SequenceMatcher(None, r.name_a.lower(), r.name_b.lower()).ratio() < 0.5)
    if diff_name:
        agree = [(city(r.city_a), city(r.city_b)),
                 (yr(r.incorporated_a), yr(r.incorporated_b)),
                 (st(r.address_line_a), st(r.address_line_b))]
        if not any(x and y and x == y for x, y in agree):
            to_stage2.append(p); continue
    accepted.append(p)
```
Note: `iterrows` is fine for 2,580 rows; Stage 2 must be vectorised for the 90 s limit.
Note: the date parser tries dd/mm before mm/dd — only the **year** is trusted from ambiguous dates.

---

## 6. Plan for remaining work (Stage 2+ — not started)

Covers the other ~91% of true pairs.

1. **Normalise names**
   - lowercase, strip punctuation, collapse spaces, `&` → `and`
   - canonical legal suffixes (`s.a.r.l.`→`sarl`, `pte. ltd.`/`pet. ltd.`→`pte ltd`, `kabushiki kaisha`→`kk`, `aktiengesellschaft`→`ag`, `limited`→`ltd`, `incorporated`→`inc`, `l.l.c.`→`llc`, `p ltd`/`private limited`→`pvt ltd`)
   - expand abbreviations (`inds`→`industries`, `engg`→`engineering`, `o/s`→`overseas`, `elec`→`electronics`?, `intl`→`international`, `bros`→`brothers`, `exorts`? typo)
   - **Learn abbreviation map from sample_key pairs** (align tokens of matched names) rather than hardcoding — hidden data is different.
   - Keep a "core name" (without legal suffix) for comparison.
2. **Blocking / candidate generation** (never all-pairs = 2.5 billion)
   - shared rare token (inverted index)
   - char n-gram TF-IDF top-k nearest neighbours (sklearn `TfidfVectorizer(analyzer='char_wb', ngram_range=(3,4))` + sparse dot / NearestNeighbors)
   - prefix keys (for truncation like `Solzon Glob`)
   - acronym key (first letters of core-name tokens + its prefixes)
   - **exact incorporated full date + jurisdiction** and **exact address** keys → only way to catch renamed companies without refs
3. **Within-file duplicates**: group A rows sharing ref digits (same for B); propagate matches across a group.
4. **Features per candidate pair**: TF-IDF cosine, Jaro-Winkler / SequenceMatcher, token Jaccard, exact core-name flag, prefix/truncation match, acronym match, name rarity (IDF / frequency), and per column (jurisdiction, city3, year, full date, address): agree / disagree / missing flags; ref match flag.
5. **Model**: logistic regression (or small GBM) trained on sample_key
   - positives = key pairs; negatives = other candidates of the same 2,500 A rows (valid because key lists ALL correct matches for those rows, including "no match")
   - **5-fold CV grouped by A row**
   - tune one probability threshold for max F1
   - compare against a hand-written tier baseline
6. **Vetoes** (apply always): jurisdiction differs, valid year differs, city3 differs → reject (unless strong evidence).
7. **Measure** precision/recall/F1 on sample (only count predictions whose A row is in the sample) → fill `claims.json`. Mention sample size, CV, and the 37% no-match rows in `how_you_measured`.
8. **Packaging**
   - `run.sh` → `python3 reconcile.py "$1" "$2" "$3"`
   - Train offline once; save model weights (e.g. JSON of LR coefficients) in the repo; run.sh only loads + scores.
   - Prefer numpy + scikit-learn; vendor wheels or document in `SETUP.md`. Avoid LightGBM (harder offline).
   - Time it: must be < 90 s on one core (`taskset -c 0` to test).
   - Run `python3 check_format.py matches.csv`.

### Rejected ideas (and why)
- "Only record_id and name are reliable" — record_id is just a row label (no signal); names are empty or totally different for ~4% of pairs; other columns are noisy but useful.
- "registry_ref is useless" (my initial take) — wrong; digits match across files.
- "≥2 of 5 columns must agree" — record_id/registry_ref can't "agree" by design; ≥28% of true pairs have <2 comparable columns.
- "Remove matched rows after pass 1" — breaks one-to-many matches.
- "Give confidence 1 / low confidence per pair" — Problem A output is binary; use tiers/probability only to decide inclusion.

---

## 7. Next immediate steps in Claude Code
1. Set up project folder `problem-a/` (code, run.sh, SETUP.md, claims.json, model file).
2. `clean.py` — normalisation (values + names).
3. `ref_match.py` — Stage 1 (code above, vectorised).
4. Measure baseline F1 on sample (Stage 1 alone + exact normalised-name match).
5. Build blocking + features + LR; iterate on sample F1.
6. Package, time, format-check, write claims.json.
7. Then Problem B.
8. Export this chat + Claude Code history for the prompt-history submission.
