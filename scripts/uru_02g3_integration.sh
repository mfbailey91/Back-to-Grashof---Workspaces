#!/bin/sh
# Run from the integration checkout with the project Python environment.
set -eu
cd "$(dirname "$0")/.."
: "$PREVIOUS" "$KIT" "$OLDER" "$OUT"
export PYTHONPATH="$PWD/src:$PWD/scripts"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
case "$#" in
    0) mkdir "$OUT"; mkdir "$OUT/verification" ;;
    1) test "$1" = --verify && test -d "$OUT/verification" || exit 2 ;;
    *) exit 2 ;;
esac
python3 scripts/uru_02g3_arm02_family.py --previous "$PREVIOUS" --output "$OUT/family" "$@"
python3 scripts/uru_02g3_points.py --previous "$PREVIOUS" --output "$OUT/points" "$@"
python3 scripts/uru_02g3_reach.py --previous "$PREVIOUS" --output "$OUT/reach_v2" "$@"
python3 scripts/uru_02g3_endpoints.py --previous "$PREVIOUS" --kit "$KIT" --output "$OUT/endpoints" "$@"
python3 scripts/uru_02g3_holdout.py --previous "$PREVIOUS" --kit "$KIT" --directory "$OUT/endpoints" \
    --output "$OUT/verification/holdout.json" "$@"
python3 scripts/uru_02g3_signed.py --older "$OLDER" --output "$OUT/signed" "$@"
if test "$#" -eq 0; then
    python3 scripts/uru_02g3_sections.py --previous "$PREVIOUS" --signed "$OUT/signed" \
        --output "$OUT/URU_02G3_Workspace_Sections.png"
fi
echo "Replay completed. Finite checks and surface qualification are separate. See verification/holdout.json."
