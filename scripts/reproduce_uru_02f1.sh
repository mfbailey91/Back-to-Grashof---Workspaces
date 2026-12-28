#!/bin/sh
set -eu

if [ "$#" -ne 3 ]; then
    echo "Usage: sh reproduce_uru_02f1.sh REVIEW_DIRECTORY GIT_REPOSITORY NEW_OUTPUT"
    exit 2
fi
review=$(cd "$1" && pwd -P)
repository=$(cd "$2" && pwd -P)
mkdir "$3"
output=$(cd "$3" && pwd -P)
runner=$(command -v "${PYTHON:-python3}")
workers=${WORKERS:-6}
evidence="$review/evidence"

(cd "$review" && shasum -a 256 -c SHA256SUMS) > "$output/review-checks.txt"
mkdir "$output/source"
src="$output/source"
base=$("$runner" - "$evidence/URU_02F1_Source.zip" <<'PY'
import json, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as archive:
    print(json.loads(archive.read("manifest.json"))["base"])
PY
)
git -C "$repository" archive "$base" | tar -xf - -C "$src"
"$runner" - "$evidence/URU_02F1_Source.zip" "$src" <<'PY'
import hashlib, json, pathlib, sys, zipfile
target = pathlib.Path(sys.argv[2]).resolve()
with zipfile.ZipFile(sys.argv[1]) as archive:
    manifest = json.loads(archive.read("manifest.json"))
    want = {"manifest.json", "parent-02f-source-manifest.json"} | {"overlay/"+x for x in manifest["files"]}
    if set(archive.namelist()) != want or len(archive.namelist()) != len(want):
        raise ValueError("source archive inventory changed")
    for name, spec in manifest["files"].items():
        path = target / name
        if path.resolve() != path or not path.is_relative_to(target) or ".." in pathlib.PurePosixPath(name).parts:
            raise ValueError(f"unsafe overlay destination {name}")
        raw = archive.read("overlay/" + name)
        if hashlib.sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError(f"source bytes changed {name}")
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(raw)
        path.chmod(0o755 if spec["executable"] else 0o644)
PY
cd "$src"
export PYTHONPATH="$src/src:$src/scripts" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
"$runner" -B -m pytest -o addopts= -p no:cacheprovider -q \
    tests/test_uru_02b*.py tests/test_pointing_families_source.py tests/test_pointing_planar_slice.py \
    tests/test_uru_01b_*.py tests/test_uru_01c_*.py tests/test_uru_01d_*.py \
    tests/test_pointing_limits.py tests/test_pointing_limited_a.py tests/test_uru_02c_position.py \
    tests/test_pointing_limited_a_position.py tests/test_uru_02d*.py tests/test_uru_02e_*.py \
    tests/test_uru_02f_*.py tests/test_uru_02f1_*.py > "$output/pytest.txt"
dev="$evidence/development"
"$runner" scripts/run_uru_02f1.py regress --inputs "$dev/requests.json" --output "$output/development" --workers "$workers"
"$runner" scripts/score_uru_02f1.py --manifest "$dev/manifest.json" --expected "$dev/expected.json" \
    --candidates "$output/development" --inputs "$dev/requests.json" --output "$output/development-score.json"
"$runner" scripts/check_uru_02f1_contacts.py --development "$dev" --output "$output/contacts.json"
"$runner" scripts/check_uru_02f1_landmarks.py --inputs "$evidence/landmarks/physical-inputs.json" \
    --output "$output/landmarks" --workers "$workers"

# Each trial carries the exact implementation which was fixed before its seed.
for trial in "$evidence"/trials/*; do
    label=$(basename "$trial")
    replay="$output/$label-source"
    cp -R "$src" "$replay"
    "$runner" - "$trial/freeze/frozen-solver.zip" "$trial/freeze/freeze.json" "$replay" <<'PY'
import hashlib, json, pathlib, sys, zipfile
target = pathlib.Path(sys.argv[3]).resolve()
records = json.loads(pathlib.Path(sys.argv[2]).read_bytes())["source"]
with zipfile.ZipFile(sys.argv[1]) as archive:
    if set(records) != set(archive.namelist()) or len(archive.namelist()) != len(records):
        raise ValueError("frozen solver inventory changed")
    for name, expected in records.items():
        path = target / name
        if path.resolve() != path or not path.is_relative_to(target) or ".." in pathlib.PurePosixPath(name).parts:
            raise ValueError("unsafe frozen source entry")
        raw = archive.read(name)
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("frozen solver hash changed")
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(raw)
PY
    (
      cd "$replay"
      export PYTHONPATH="$replay/src:$replay/scripts"
      "$runner" scripts/run_uru_02f1.py regress --inputs "$trial/requests.json" \
          --output "$output/$label-candidates" --workers "$workers"
      "$runner" scripts/score_uru_02f1.py --manifest "$trial/manifest.json" --expected "$trial/expected.json" \
          --candidates "$output/$label-candidates" --inputs "$trial/requests.json" --output "$output/$label-score.json"
      cmp "$output/$label-score.json" "$trial/score.json"
    )
done

if [ "${URU_02F1_REBUILD_SAMPLES:-1}" = 1 ]; then
    "$runner" scripts/run_uru_02f1.py viewer --parent "$review" --output "$output/samples" --workers "$workers"
    "$runner" scripts/plot_uru_02f1_sections.py --samples "$output/samples/viewer-data.json" \
        --contacts "$output/contacts.json" --output "$output/plates"
    if "$runner" -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(not all(v=="PASS" for v in d["gates"].values()))' "$evidence/viewer-gates.json"; then
        set -- --gate-report "$evidence/viewer-gates.json"
    else
        set -- --provisional --browser
    fi
    "$runner" scripts/build_uru_02f1_lab.py --data "$output/samples/viewer-data.json" \
        --output "$output/viewer" --archive "$output/URU_02F1_Offline.zip" --checks "$output/browser-checks" \
        "$@" --02e-data "$review/viewer/lab/uru_02e/section-data.js" \
        --02f-data "$review/viewer/lab/uru_02f/data.js" --charts "$evidence/landmarks/charts.json" \
        --plates "$output/plates"
else
    unzip -q "$review/URU_02F1_Offline.zip" -d "$output/viewer-extracted"
    (cd "$output/viewer-extracted" && shasum -a 256 -c SHA256SUMS) > "$output/viewer-checksums.txt"
    node scripts/check_uru_02f1_viewer.cjs "$output/viewer-extracted" > "$output/viewer-node.json"
    node scripts/check_uru_02f1_product.cjs "$output/viewer-extracted" "$output/viewer-browser" > "$output/viewer-browser.json"
fi

printf '%s\n' "$output"
