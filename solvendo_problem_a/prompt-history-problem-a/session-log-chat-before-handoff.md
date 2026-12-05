
## 1 — 21:57

> @"Solvendo_Internship_2026_-_Two_Problems.pdf" got problem statement from solvendo , summarise the 2 question need to be solved

```
Read           Solvendo_Internship_2026_-_Two_Problems.pdf   (read by the app on attach, not by Claude)
```

## 2 — 22:16

> ok , first one is a ml problem , we need to find out companies which are same based on given colums , where in only record id and name are confirmed to be correct and all are either noise or null
>
> soo what is a record id and what is a registry ref

```
(no tool calls — answered from the PDF alone)
```

Claude's answer said registry_ref was "probably close to useless as a
matching signal". **Wrong** — see prompt 8.

## 3 — 22:40

> what is the names are like tata M , jsw and jindal south west

```
(no tool calls)
```

## 4 — 22:45

> we can do one thing , for companies with same name , we will check its columns like incorp date , city and juridiction , if 2 of them matched , put it to matches , then takes these out from both records , then use tf idf , abbrivations on remaining records , with these records , same check colums , if 2 gets correct , then it is a match , given multiple columns , atleast thinking 2/5 will be true

```
(no tool calls)
```

## 5 — 22:48

> there cant be all null column entries ,
> soo we can do this
> same name - highest possibilty of similarity is incorporated , city , jursdiction , address line , need to match atleast 2 to put it into matches
>
> diffrent name  - abbrivate , tf idf , then same check

```
(no tool calls)
```

"There can't be all null column entries" was an assumption at this point;
no data had been loaded to check it.

## 6 — 22:50

> when we give the confidence score to such entries , if what i have given does work , for those we give 1 confidence , if the exmaple what you give , given names are matching , we give them a low confidence

```
(no tool calls)
```

Mixed up Problem A with Problem B: Problem A's `matches.csv` has no
confidence column. Reframed as tiers used to decide inclusion.

## 7 — 22:51

> whats the better approach

```
(no tool calls)
```

## 8 — 22:55

> check the folder

```
device_list_dir     List the solvendo-problem-a folder on the laptop
device_stage_files  Copy check_format.py, register_a.csv, register_b.csv, sample_key.csv into the workspace
Bash                Inspect files (checker source, CSV heads, row counts)
Bash                Profile the data (empty rates, key structure, name variants, columns filled per true pair)
Bash                Check registry_ref and renamed pairs
```

What the data overturned:
- registry_ref digits are **identical** across files (only the A/B prefix
  differs) → 142/142 correct in the sample. Prompt 2's "useless" was wrong.
- 37% of sample A rows have no match; 66 A rows match >1 B → "take matched
  rows out" (prompt 4) would lose pairs.
- Only 59 + 400 of 1,649 true pairs have <2 columns filled on both sides →
  the "2 of 5 must match" rule (prompts 4–5) caps recall well below 100%.
- 4% of true pairs have completely different names.

## 9 — 23:01

> wait , what if the registry ref go wrong

```
Bash                Stress-test registry_ref matching (format, conflicts, within-file duplicate refs)
```

## 10 — 23:05

> wait , did the problem say the names are changed too?

```
(no tool calls)
```

It didn't. "Renamed companies" was Claude's guess from the data, presented
earlier as if it were known. Corrected here.

## 11 — 23:05

> then otherwise accept (even if the names are completely different) this statement wont work

```
Bash                Check corroboration on low-similarity ref pairs
```

Claude estimated the recall cost of rejecting these pairs at "2–3%".
**Overstated** — corrected to ~0.3% at prompt 13.

## 12 — 23:07

> did the pdf say the data is either true , null , or false . Or just true or null

```
Bash                Check whether column mismatches are formatting or wrong values
```

Found: city mismatches are 3-letter codes (Singapore ↔ SIN), and year
conflicts are junk placeholders (`0000-00-00`, `31/02/1990`, `-`). So the
values are true, null, or formatted differently.

## 13 — 23:13

> ok we can do one thing before the model runs itself , we can empty out such values , like 31/feb , 00 or -
> then
> if ref digit match
>   reject if compelty diff name -priority 1 - if checks
>   reject if diff city (if null check juridistion (if null too-skip) check next rule
>   reject if diff incorp (not a null value) - if null too - add to matches.csv
>
> here null value should not be considered as diff value

```
Bash                Test the proposed ref-match rules
```

Result: 138/138 accepted correct, but 4 true pairs rejected.

## 14 — 23:14

> did my rule work?

```
(no tool calls)
```

## 15 — 23:16

> what are those 4 true pairs

```
Bash                Show the 4 rejected true pairs   (only printed 3)
Bash                Find the fourth rejected pair
```

The fourth was a **bug in Claude's city check**, not in the rule: A024847's
city column held an address (`194 Chambers, Paris`), so the 3-letter compare
was `194` vs `par`. Fix: take the text after the last comma.

## 16 — 23:20

> if ref digit match
>   check if completlty diff name -
>         if yes
>             reject if diff city (if null check juridistion (if null too-skip) check next rule
>             reject if diff incorp (not a null value) - if null too - add to matches.csv
>   if no
>
>   reject if diff city (if null check juridistion (if null too-skip) check next rule
>   reject if diff incorp (not a null value) - if null too - add to matches.csv

```
Bash                Test revised ref rule variants
```

Both branches ran identical checks, so the name check did nothing. Tested
alongside a variant where a different name needs 1 agreeing column.

## 17 — 23:21

> if ref digit match
>   check if completlty diff name -
>         if yes
>             accept if same city (if null check juridistion (if null too-skip) check next rule
>             accept if same incorp (not a null value) - if null too - continue
>   if no
>
>   reject if diff city (if null check juridistion (if null too-skip) check next rule
>   reject if diff incorp (not a null value) - if null too - add to matches.csv

```
Bash                Test the user's latest ref rule
```

141/141 correct. Gaps: jurisdiction alone accepted as proof; no conflict
check before accepting a different-name pair.

## 18 — 23:23

> check if this rule works 100 percent with the sample

```
Bash                Validate final ref rule on sample
```

Final rule: **142/142 precision, 142/142 recall on the sample**, 2,563 pairs
accepted on the full files, 17 sent on to name matching.

## 19 — 23:37

> create a .md file and do a handoff , and document everything in this session with detail , ill move over to claude code

```
Write               HANDOFF.md
Bash                Copy handoff to outputs
device_commit_files Write HANDOFF.md into the solvendo-problem-a folder on the laptop
SendUserFile        HANDOFF.md
```


