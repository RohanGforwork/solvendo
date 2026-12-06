# Problem A — The Reconciler: setup and run

## Requirements

**Python 3.8 or newer. Nothing else.**

No `pip install`, no virtualenv, no wheels to vendor, no network access. The
program uses only the Python standard library (`csv`, `re`, `math`,
`collections`). There is deliberately no numpy, pandas or scikit-learn
dependency — on a clean offline machine the thing most likely to go wrong is
dependency installation, so there are no dependencies to install.

`run.sh` finds the interpreter itself rather than insisting on one name. It
tries `python3`, then `python`, then `python3.13` down to `python3.8`, and
makes each candidate prove it really is 3.8 or newer before using it — so
`python` being Python 2 on an older box, or `python3` being a stub that exits
without running anything, does not stop it. If nothing usable is on `PATH` it
exits 127 and says so, rather than failing part-way through.

## Run

```sh
./run.sh register_a.csv register_b.csv matches.csv
```

If the execute bit was lost in transit:

```sh
sh run.sh register_a.csv register_b.csv matches.csv
```

Or call it directly:

```sh
python3 reconcile.py register_a.csv register_b.csv matches.csv
```

Paths may be absolute or relative; `run.sh` locates `reconcile.py` next to
itself, so it can be invoked from any working directory.

## Performance

Measured on the provided 50,000 × 50,000 files, pinned to a single core of
a 16-core machine (`taskset -c 0 ./run.sh ...` is the Linux equivalent):

| | |
|---|---|
| wall clock | **11.5 s** (budget 90 s) |
| CPU time | 10.8 s — CPU/wall 0.94, i.e. one core's worth |
| peak memory | 198 MB |
| output | 30,002 pairs |

No parallelism, no BLAS, no subprocesses, so pinning changes nothing.

Nothing is trained at run time and no model file is loaded — the decision rule
is three integer thresholds, fixed in the source.

## Output

`matches.csv`: two columns, `a_record_id,b_record_id`, **no header row**, one
row per matching pair, sorted, no duplicate pairs. Verify with the supplied
checker:

```sh
python3 check_format.py matches.csv
```

The output is intentionally **not** one-to-one. Both registers contain
duplicate records of the same company, so one A row may match several B rows
and vice versa.

## Files

```
problem-a/
├── run.sh              entry point
├── reconcile.py        the decision rule (tiers T0–T4)
├── pipeline.py         normalisation, vocabulary repair, blocking, evidence
├── claims.json         the score I expect, and how I measured it
├── matches.csv         my answer for the register_a/register_b pair supplied
├── SETUP.md            this file
└── measurement/        how the rule was checked
    ├── score.py        scores an output against sample_key.csv + grouped 5-fold check
    └── diag.py         attributes each accepted pair to the tier that accepted it
```

**Only `run.sh`, `reconcile.py` and `pipeline.py` are needed to produce an
answer.** Everything in `measurement/` is working notes — none of it is
imported at run time, and none of it needs to be present.

The supplied `register_a.csv`, `register_b.csv`, `sample_key.csv` and
`check_format.py` are deliberately **not** bundled here, since you have them
and will be running against your own pair of files. To re-run the
measurements, point the scripts at the directory holding them:

```sh
python3 measurement/score.py /path/to/data matches.csv
python3 measurement/diag.py  /path/to/data
```

One note on reading `measurement/`. `diag.py` still evaluates a five-tier
rule including the nameless-row tier that was cut; that is on purpose, because
its output is the measurement that cut it.

The exploratory scripts that preceded these two — threshold sweeps, the
tie-breaking trials, the pass that found the abbreviation bug — are not
included. `score.py` reproduces the claimed score and `diag.py` explains where
it comes from; those are the two worth running.
