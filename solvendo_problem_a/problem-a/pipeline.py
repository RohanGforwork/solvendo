#!/usr/bin/env python3
"""
Problem A - The Reconciler: shared matching pipeline.

Pure standard library. No numpy, no pandas, no scikit-learn.

Design notes
------------
Stage 1  registry_ref digits match and no filled column conflicts -> accept.
         A shared ref is ~1300x more likely than chance (1.95 collisions
         expected at random vs 2580 observed), so the join is effectively
         proof of identity; the only guard it needs is the conflict veto.

Stage 2  name matching for everything else.
         The register's name vocabulary is tiny - about 3,000 distinct core
         tokens across 100,000 rows - and the typos are almost all hapax
         ("chemicasl", "tehcnologies", "metaals" each appear 1-5 times while
         the correct spelling appears thousands of times).  So typos are
         repaired once, on the vocabulary, by mapping every rare token onto a
         frequent token within edit distance 1 (or that it is a prefix of).
         After that, matching is set comparison on canonical tokens, which is
         fast enough to stay inside the 90 s budget without numpy.

Columns are treated as "true or null", never "false": a check only fires when
both sides are filled.  city and address_line are collapsed into one "place"
set, because the location leaks between those two columns in this data.
"""
import csv
import math
import re
import sys
from collections import defaultdict, Counter

# ----------------------------------------------------------------------
# normalisation tables
# ----------------------------------------------------------------------

STOP = {"and"}

# tokens that can form part of a legal suffix at the END of a name
SUFFIX_TOKENS = {
    "ltd", "limited", "ltda", "lda",
    "inc", "incorporated", "corp", "corporation",
    "co", "company", "cie",
    "llc", "lc", "llp", "lp", "plc",
    "sa", "sarl", "sas", "spa", "srl", "sl",
    "nv", "bv", "cv",
    "gmbh", "ag", "kg", "mbh", "aktiengesellschaft",
    "kk", "kabushiki", "kaisha", "gk", "yk",
    "pte", "pvt", "private", "p",
    "fze", "fzc", "fzco", "llc",
    "oy", "oyj", "ab", "as", "asa", "aps", "a/s",
    "pty", "bhd", "sdn", "tbk", "pt",
}

# how each suffix token is spelled canonically
SUFFIX_CANON = {
    "limited": "ltd",
    "incorporated": "inc",
    "corporation": "corp",
    "company": "co",
    "cie": "co",
    "kabushiki": "kk",
    "kaisha": "kk",
    "aktiengesellschaft": "ag",
    "mbh": "gmbh",
    "private": "pvt",
    "p": "pvt",
    "lc": "llc",
    "oyj": "oy",
    "asa": "as",
    "fzco": "fze",
    "fzc": "fze",
}

# Abbreviations that are neither a typo nor a clean prefix of the full word,
# so neither automatic repair below can find them.  "nds"/"industries",
# "itl"/"international" and friends were observed in sample_key.csv; the
# generator drops interior letters as well as truncating.
ABBREV = {
    "inds": "industries",
    "indust": "industries",
    "nds": "industries",
    "engg": "engineering",
    "engr": "engineering",
    "intl": "international",
    "intnl": "international",
    "internatl": "international",
    "itl": "international",
    "bros": "brothers",
    "brs": "brothers",
    "mfg": "manufacturing",
    "mfrs": "manufacturers",
    "entp": "enterprises",
    "hldgs": "holdings",
    "hldg": "holdings",
    "svcs": "services",
    "sols": "solutions",
    "mnrls": "minerals",
    "txtl": "textiles",
    "os": "overseas",
}

# Prefix truncation is the generator's main abbreviation device.  Mining
# sample_key.csv for true pairs whose canonical token sets differ by exactly
# one token each gives only four recurring substitutions - pharma/
# pharmaceuticals, infra/infrastructure, elec/electronics, chem/chemicals -
# and every one is a prefix whose full form is ~4.5x more frequent.  Rather
# than hard-code those four, build_canon() below encodes the pattern, so
# the once-seen cases of the same shape (tex/textiles, see/seeds, son/sons,
# gran/granite ...) are repaired too and the rule transfers to unseen files.
PREFIX_MIN_LEN = 3
PREFIX_DF_RATIO = 3.0

DATE_YEAR = re.compile(r"(1[6-9]\d\d|20[0-3]\d)")
PUNCT = re.compile(r"[^a-z0-9]+")


def tokenise(name):
    """'Pelika Pigments S.A.R.L.' -> ['pelika', 'pigments', 'sarl']"""
    s = (name or "").lower().replace("&", " and ")
    s = s.replace(".", "")          # S.A.R.L. -> sarl, Co., Ltd. -> co ltd
    return PUNCT.sub(" ", s).split()


def split_name(toks):
    """-> (core tokens, canonical suffix frozenset)"""
    i = len(toks)
    suf = []
    while i > 0 and toks[i - 1] in SUFFIX_TOKENS:
        i -= 1
        suf.append(SUFFIX_CANON.get(toks[i], toks[i]))
    core = [t for t in toks[:i] if t not in STOP]
    return core, frozenset(suf)


def year_of(value):
    """Year as a string, or None. Junk ('-', '0000-00-00') yields None."""
    m = DATE_YEAR.search(value or "")
    return m.group(1) if m else None


def full_date(value):
    """(y, m, d) only when the date is unambiguous, else None."""
    s = (value or "").strip()
    if not s:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        y, mo, d = (int(x) for x in m.groups())
        return (y, mo, d) if 1 <= mo <= 12 and 1 <= d <= 31 else None
    m = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s+(\d{4})", s)
    if m:
        months = ["jan", "feb", "mar", "apr", "may", "jun",
                  "jul", "aug", "sep", "oct", "nov", "dec"]
        mo = m.group(2).lower()[:3]
        if mo in months:
            return (int(m.group(3)), months.index(mo) + 1, int(m.group(1)))
        return None
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        x, y2, yr = (int(v) for v in m.groups())
        # only trust it when one field cannot be a month
        if x > 12 and 1 <= y2 <= 12:
            return (yr, y2, x)
        if y2 > 12 and 1 <= x <= 12:
            return (yr, x, y2)
    return None


def places(city, addr):
    """First three letters of the locality, taken from city AND address_line."""
    out = set()
    for v in (city, addr):
        v = (v or "").strip()
        if not v:
            continue
        tail = v.split(",")[-1].strip().lower()
        if len(tail) >= 3:
            out.add(tail[:3])
    return frozenset(out)


def norm_addr(addr):
    a = (addr or "").strip().lower()
    return PUNCT.sub(" ", a).strip() or None


# ----------------------------------------------------------------------
# vocabulary repair
# ----------------------------------------------------------------------

def within1(x, y):
    """True if x and y are within one substitution, insertion, deletion or
    transposition.  Cheaper than a full edit-distance matrix."""
    if x == y:
        return True
    lx, ly = len(x), len(y)
    if abs(lx - ly) > 1:
        return False
    if lx == ly:
        diff = [k for k in range(lx) if x[k] != y[k]]
        if len(diff) == 1:
            return True
        return (len(diff) == 2 and diff[1] == diff[0] + 1
                and x[diff[0]] == y[diff[1]] and x[diff[1]] == y[diff[0]])
    if lx > ly:
        x, y, lx = y, x, ly
    i = 0
    while i < lx and x[i] == y[i]:
        i += 1
    return x[i:] == y[i + 1:]


def build_canon(df, rich_min=40, min_len=4):
    """
    Map variant spellings of a token onto one canonical form.

    Two separate problems, two passes:

    1. Typos.  A token seen at least `rich_min` times is assumed correctly
       spelled; every rarer token is mapped to the most frequent rich token
       within edit distance 1 of it (substitution, insertion, deletion and
       transposition all share a single-deletion variant), or that it is a
       prefix of.  Only rare -> rich, never rare -> rare, so two distinct
       rare company stems are never merged with each other.

    2. Abbreviations.  These are *frequent*, so pass 1 skips them.  A token
       that is a prefix of a much more frequent token (>= PREFIX_DF_RATIO
       times) is a truncation of it: chem -> chemicals, infra ->
       infrastructure.  The frequency ratio is what keeps real words apart
       from truncations.
    """
    rich = [t for t, c in df.items() if c >= rich_min]
    rich_set = set(rich)

    dele = defaultdict(list)      # single-deletion variant -> rich tokens
    pref = defaultdict(list)      # prefix (len>=3)         -> rich tokens
    for t in rich:
        dele[t].append(t)
        for i in range(len(t)):
            dele[t[:i] + t[i + 1:]].append(t)
        for i in range(PREFIX_MIN_LEN, len(t)):
            pref[t[:i]].append(t)

    canon = {}

    # pass 1 - typos (rare -> rich)
    for t, c in df.items():
        if t in rich_set or t in SUFFIX_TOKENS:
            continue
        if t in ABBREV:
            canon[t] = ABBREV[t]
            continue
        if len(t) < min_len:
            continue
        cands = set(dele.get(t, ()))
        for i in range(len(t)):
            cands.update(dele.get(t[:i] + t[i + 1:], ()))
        if not cands:
            cands = set(pref.get(t, ()))
        if cands:
            # include r in the key so the tie-break is total: `cands` is a set
            # of strings and Python randomises string hashes per process, so a
            # 2-way tie would otherwise resolve differently between runs
            canon[t] = max(cands, key=lambda r: (df[r], -len(r), r))

    # pass 2 - prefix abbreviations (frequent -> more frequent)
    for t, c in df.items():
        if t in canon or t in SUFFIX_TOKENS or len(t) < PREFIX_MIN_LEN:
            continue
        longer = [r for r in pref.get(t, ()) if df[r] >= c * PREFIX_DF_RATIO]
        if longer:
            canon[t] = max(longer, key=lambda r: (df[r], -len(r), r))

    for k, v in ABBREV.items():
        canon.setdefault(k, v)

    # resolve chains (a -> b -> c) to a fixed point
    for t in list(canon):
        seen = {t}
        v = canon[t]
        while v in canon and v not in seen:
            seen.add(v)
            v = canon[v]
        canon[t] = v
    return canon


# ----------------------------------------------------------------------
# loading
# ----------------------------------------------------------------------

class Side:
    """One register, cleaned."""

    __slots__ = ("ids", "core", "suf", "jur", "place", "year", "date",
                 "addr", "ref", "raw")

    def __init__(self):
        self.ids = []
        self.core = []     # list[frozenset[str]] canonical core tokens
        self.suf = []
        self.jur = []
        self.place = []
        self.year = []
        self.date = []
        self.addr = []
        self.ref = []
        self.raw = []      # raw token list, pre-canonicalisation


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_side(rows, canon):
    s = Side()
    for r in rows:
        toks = tokenise(r["name"])
        core, suf = split_name(toks)
        s.ids.append(r["record_id"])
        s.raw.append(core)
        s.core.append(frozenset(canon.get(t, t) for t in core))
        s.suf.append(suf)
        j = (r["jurisdiction"] or "").strip().lower()
        s.jur.append(j or None)
        s.place.append(places(r["city"], r["address_line"]))
        s.year.append(year_of(r["incorporated"]))
        s.date.append(full_date(r["incorporated"]))
        s.addr.append(norm_addr(r["address_line"]))
        ref = (r["registry_ref"] or "").strip()
        s.ref.append(ref[1:] if len(ref) > 1 else None)
    return s


def load(path_a, path_b):
    ra, rb = read_rows(path_a), read_rows(path_b)
    df = Counter()
    for rows in (ra, rb):
        for r in rows:
            core, _ = split_name(tokenise(r["name"]))
            df.update(set(core))
    canon = build_canon(df)
    A, B = build_side(ra, canon), build_side(rb, canon)

    # document frequency of canonical tokens, for IDF
    cdf = Counter()
    for side in (A, B):
        for toks in side.core:
            cdf.update(toks)
    n = len(A.ids) + len(B.ids)
    idf = {t: math.log(n / c) for t, c in cdf.items()}
    return A, B, idf, cdf, canon


# ----------------------------------------------------------------------
# evidence from the non-name columns
# ----------------------------------------------------------------------

def evidence(A, B, i, j):
    """
    -> (conflict, n_agree, date_agree, addr_agree)

    A check fires only when both sides are filled: null is never a
    disagreement.  `place` conflicts only when the two place sets are
    disjoint, which is what makes city/address_line leakage harmless.
    """
    conflict = False
    n = 0

    xa, xb = A.jur[i], B.jur[j]
    if xa and xb:
        if xa != xb:
            conflict = True
        else:
            n += 1

    pa, pb = A.place[i], B.place[j]
    if pa and pb:
        if pa.isdisjoint(pb):
            conflict = True
        else:
            n += 1

    ya, yb = A.year[i], B.year[j]
    if ya and yb:
        if ya != yb:
            conflict = True
        else:
            n += 1

    da, db = A.date[i], B.date[j]
    date_agree = bool(da and db and da == db)

    aa, ab = A.addr[i], B.addr[j]
    addr_agree = bool(aa and ab and aa == ab)
    if aa and ab:
        if addr_agree:
            n += 1
        # a different street address is weak evidence only - partial
        # addresses ("Chennai" vs "292 Works, Chennai") are common - so it
        # never sets `conflict`.

    return conflict, n, date_agree, addr_agree


# ----------------------------------------------------------------------
# blocking
# ----------------------------------------------------------------------

def acronym(core):
    return "".join(t[0] for t in core) if len(core) >= 2 else None


def build_index(B, cdf, tok_cap=400):
    ix = {
        "cname": defaultdict(list),
        "tok": defaultdict(list),
        "addr": defaultdict(list),
        "acro": defaultdict(list),
        "ref": defaultdict(list),
    }
    for j, toks in enumerate(B.core):
        if toks:
            ix["cname"][" ".join(sorted(toks))].append(j)
            for t in toks:
                if cdf[t] <= tok_cap:
                    ix["tok"][t].append(j)
            a = acronym(sorted(toks))
            if a:
                ix["acro"][a].append(j)
        if B.addr[j]:
            ix["addr"][B.addr[j]].append(j)
        if B.ref[j]:
            ix["ref"][B.ref[j]].append(j)
    return ix


def candidates(A, i, ix, cdf, tok_cap=400, per_row_cap=400):
    toks = A.core[i]
    out = set()
    if toks:
        out.update(ix["cname"].get(" ".join(sorted(toks)), ()))
        a = acronym(sorted(toks))
        if a:
            out.update(ix["acro"].get(a, ()))
        # rarest tokens first, so the cap bites on the useless common ones
        for t in sorted(toks, key=lambda t: cdf.get(t, 0)):
            if cdf.get(t, 0) > tok_cap or len(out) > per_row_cap:
                break
            out.update(ix["tok"].get(t, ()))
    if A.addr[i]:
        out.update(ix["addr"].get(A.addr[i], ()))
    return out


# ----------------------------------------------------------------------
# scoring
# ----------------------------------------------------------------------

def name_sim(A, B, i, j, idf):
    ta, tb = A.core[i], B.core[j]
    if not ta or not tb:
        return 0.0, 0.0
    shared = ta & tb
    if not shared:
        return 0.0, 0.0
    ws = sum(idf.get(t, 0.0) for t in shared)
    wa = sum(idf.get(t, 0.0) for t in ta)
    wb = sum(idf.get(t, 0.0) for t in tb)
    union = wa + wb - ws
    jac = ws / union if union else 0.0
    cont = ws / min(wa, wb) if min(wa, wb) else 0.0
    return jac, cont


def near_same(ta, tb):
    """
    Canonical core-token sets that are the same name.

    Either identical, or differing by exactly one token on each side where
    those two tokens are a typo or truncation of one another.  This catches
    the stem typos the vocabulary pass deliberately leaves alone - "kalwan"
    vs "kalyan", "shantara" vs "shantura" - where both spellings are rare, so
    a global rare -> rare merge would risk fusing two real companies.
    Restricted to one token, and only between the two names being compared.
    """
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    oa, ob = ta - tb, tb - ta
    if len(oa) != 1 or len(ob) != 1:
        return False
    x, y = next(iter(oa)), next(iter(ob))
    if within1(x, y):
        return True
    s, l = (x, y) if len(x) < len(y) else (y, x)
    return len(s) >= PREFIX_MIN_LEN and l.startswith(s)
