#!/bin/sh
# Problem A - The Reconciler
#   ./run.sh register_a.csv register_b.csv matches.csv
# Needs Python 3.8 or newer and nothing else: standard library only, no network.
set -eu

if [ "$#" -ne 3 ]; then
    echo "usage: $0 register_a.csv register_b.csv matches.csv" >&2
    exit 2
fi

# Find a usable interpreter.  python3 is the right name on any normal Linux;
# the rest are fallbacks.  Each candidate has to prove it really is Python
# 3.8+ before it is used, because `python` is Python 2 on older systems and
# on Windows `python3` can be a stub that exits without running anything.
PY=""
for candidate in python3 python python3.13 python3.12 python3.11 python3.10 python3.9 python3.8; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c \
       'import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)' \
       >/dev/null 2>&1; then
        PY="$candidate"
        break
    fi
done

if [ -z "$PY" ]; then
    echo "run.sh: no Python 3.8 or newer found on PATH." >&2
    echo "        tried: python3 python python3.13 ... python3.8" >&2
    echo "        with an interpreter elsewhere, run reconcile.py directly:" >&2
    echo "        /path/to/python3 $(dirname "$0")/reconcile.py \"\$1\" \"\$2\" \"\$3\"" >&2
    exit 127
fi

exec "$PY" "$(dirname "$0")/reconcile.py" "$1" "$2" "$3"
