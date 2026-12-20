#!/bin/sh
set -eu
if [ "$#" -ne 4 ]; then
  printf '%s\n' "Usage: sh scripts/reproduce_uru_02f2.sh REPO PARENT_02F1 KIT_INPUTS NEW_RUN" >&2
  exit 2
fi
repo=$1
parent=$2
inputs=$3
run=$4
python=${PYTHON:-python3}
repo=$(CDPATH= cd -- "$repo" && pwd -P)
parent=$(CDPATH= cd -- "$parent" && pwd -P)
inputs=$(CDPATH= cd -- "$inputs" && pwd -P)
mkdir -- "$run"
run=$(CDPATH= cd -- "$run" && pwd -P)
cd "$repo"
export PYTHONPATH="$repo/src:$repo/scripts" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
"$python" scripts/run_uru_02f2_grids.py solve --registry configs/uru_02f2/grids.json --output "$run/volumes"
"$python" scripts/run_uru_02f2_grids.py score --volumes "$run/volumes" --parent "$parent" --output "$run/volume-score"
"$python" scripts/check_uru_02f2_sections.py solve --registration "$run/volumes/registration.json" --output "$run/sections"
"$python" scripts/check_uru_02f2_sections.py score --planes "$run/sections" --volumes "$run/volumes" --output "$run/direct-section-score.json"
"$python" scripts/export_uru_02f2_sections.py --planes "$run/sections" --score "$run/direct-section-score.json" \
  --volume-csv "$run/volume-score" --output "$run/section-csv"
"$python" scripts/check_uru_02f2_pointing.py --output "$run/pointing-controls.json"
"$python" scripts/build_uru_02f2_lab.py offline --parent "$parent" --output "$run/offline" --archive "$run/URU_02F2_Offline.zip" \
  --volumes "$run/volumes" --volume-score "$run/volume-score/score.json" --inputs "$inputs" --studies configs/uru_02f2/studies.json
"$python" scripts/build_uru_02f2_lab.py live --parent "$parent" --output "$run/live" --archive "$run/URU_02F2_Live.zip"
