#!/bin/sh
set -eu
release=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
source=${URU02F4A_SOURCE:-$(CDPATH= cd -- "$release/../../../.." && pwd -P)}
export PYTHONPATH="$source/src:$source/scripts${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
exec "${PYTHON:-python3}" "$source/scripts/serve_uru_02f4.py" --lab "$release/viewer/lab" --grids "$release/grids" "$@"
