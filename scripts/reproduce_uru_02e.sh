#!/bin/sh
# Rebuild the 02E offline experiment from its sealed publication inputs.
set -eu

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
    echo "Usage: sh reproduce_uru_02e.sh REVIEW_ROOT REPO_WITH_BASE [NEW_OUTPUT]" >&2
    exit 2
fi
review=$(CDPATH='' cd "$1" && pwd)
repo=$(CDPATH='' cd "$2" && pwd)
runner_python=${PYTHON:-python3}
runner_python=$(command -v "$runner_python")
if [ "$#" -eq 3 ]; then
    mkdir "$3"
    output=$(CDPATH='' cd "$3" && pwd)
else
    output=$(mktemp -d "${TMPDIR:-/tmp}/uru-02e-reproduce.XXXXXXXX")
fi
echo "02E reproduction output: $output"
evidence="$review/evidence"
work="$output/recovered"
source="$evidence/URU_02E_Source.zip"
mkdir "$work"

# Verify the payload before extracting it. The commit ID binds all tracked
# reference inputs inherited from the common base.
base=$("$runner_python" - "$source" "$evidence" <<'PY'
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

archive, evidence = map(Path, sys.argv[1:])
def sha(data):
    return hashlib.sha256(data).hexdigest()

with zipfile.ZipFile(archive) as z:
    m = json.loads(z.read("manifest.json"))
    expected = {"manifest.json","parent-inputs.json","02E_SOURCE_SHA256SUMS"}
    expected.update("overlay/"+name for name in m["files"])
    if len(z.namelist()) != len(expected) or set(z.namelist()) != expected:
        raise SystemExit("invalid source overlay inventory")
    if m["schema"] != "uru.02e.source-overlay.v1" or not re.fullmatch(r"[a-f0-9]{40}",m["base"]):
        raise SystemExit("invalid source revision")
    original = z.read("parent-inputs.json")
    if sha(original) != m["parent_inputs_sha256"]:
        raise SystemExit("invalid parent input manifest")
    parent = json.loads(original)
    expected_inherited = {
        path: {"parent": name, "sha256": row["sha"], "base_sha256": row["old"]}
        for name, group in parent["sources"].items() for path, row in group["files"].items()
    }
    expected_parents = {
        name: {"branch": record["branch"], "release_ledger_sha256": record["ledger_sha"]}
        for name, record in parent["sources"].items()
    }
    if parent["base"] != m["base"] or expected_inherited != m["inherited"] or m["parents"] != expected_parents:
        raise SystemExit("wrong parent overlay")
    if len(expected_inherited) != 159 or not set(expected_inherited).issubset(m["files"]):
        raise SystemExit("missing inherited files")
    for name, row in m["files"].items():
        if sha(z.read("overlay/"+name)) != row["sha256"]:
            raise SystemExit(f"invalid overlay content: {name}")
    for name, digest in m["published_inputs"].items():
        if sha((evidence/name).read_bytes()) != digest:
            raise SystemExit(f"changed publication input: {name}")
    print(m["base"])
PY
)
git -C "$repo" archive "$base" -- src tests scripts docs/paper/interactive/pointing_lab \
    docs/pointing_program docs/CURRENT_STATUS.md docs/ROADMAP.md configs pyproject.toml |
    tar -xf - -C "$work"

"$runner_python" - "$source" "$work" <<'PY'
from hashlib import sha256
import json
from pathlib import Path
import sys
import zipfile

archive, root = map(Path,sys.argv[1:])
with zipfile.ZipFile(archive) as z:
    manifest=json.loads(z.read("manifest.json"))
    for name, row in manifest["files"].items():
        relative=Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise SystemExit(f"unsafe overlay path: {name}")
        path=root/relative
        if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
            raise SystemExit(f"unsafe destination: {name}")
        if name in manifest["inherited"]:
            digest=manifest["inherited"][name]["base_sha256"]
            if digest is None and path.exists() or digest is not None and (
                not path.is_file() or sha256(path.read_bytes()).hexdigest()!=digest
            ):
                raise SystemExit(f"changed corresponding reference file: {name}")
        path.parent.mkdir(parents=True,exist_ok=True)
        data=z.read("overlay/"+name)
        if sha256(data).hexdigest()!=row["sha256"]:
            raise SystemExit(f"changed source payload: {name}")
        path.write_bytes(data)
        path.chmod(0o755 if row["executable"] else 0o644)
    for name,row in manifest["files"].items():
        if sha256((root/name).read_bytes()).hexdigest()!=row["sha256"]:
            raise SystemExit(f"incorrect recovered bytes: {name}")
    print(f"Recovered {len(manifest['files'])} checked source files over {manifest['base']}.")
PY

mkdir "$output/kit"
unzip -q "$evidence/inputs/URU_02E_Codex_Package.zip" -d "$output/kit"
kit="$output/kit/URU_02E"
(cd "$kit" && shasum -a 256 -c SHA256SUMS) > "$output/kit-checksums.txt"
cd "$work"
export PYTHONPATH="$work/src:$work/scripts" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
"$runner_python" -B - <<'PY' > "$output/runtime.json"
import json
import platform
import subprocess
import sys
import numpy
import pytest
import scipy

print(json.dumps({
    "python":sys.version, "platform":platform.platform(), "numpy":numpy.__version__,
    "scipy":scipy.__version__, "pytest":pytest.__version__,
    "node":subprocess.check_output(("node","--version"),text=True).strip()
},indent=2))
PY
"$runner_python" -B -m pytest -o addopts= -p no:cacheprovider -q \
    tests/test_pointing_families_source.py tests/test_pointing_planar_slice.py \
    tests/test_uru_01b_*.py tests/test_uru_01c_*.py tests/test_uru_01d_*.py \
    tests/test_pointing_limits.py tests/test_pointing_limited_a.py tests/test_pointing_limited_a_position.py \
    tests/test_uru_02c_position.py tests/test_uru_02d*.py tests/test_uru_02e_*.py > "$output/pytest.txt"
lab=docs/paper/interactive/pointing_lab
node "$lab/check_math.cjs" > "$output/math.txt"
node "$lab/check_robot.cjs" > "$output/robot.txt"
node "$lab/check_uru_02d2_pointing.cjs" > "$output/02d2-pointing.txt"
"$runner_python" -B "$kit/checks/arm09_boxes.py" > "$output/arm09-independent-boxes.json"
"$runner_python" -B "$kit/checks/replay_controls.py" > "$output/limited-controls.json"

if [ "${URU_02E_RECOVER_ONLY:-0}" = "1" ]; then
    echo "Verified clean recovery and tests at $output"
    exit 0
fi

# Generate without scorer controls. Run each arithmetic phase at both worker
# settings, and compare only the sealed canonical records.
for jobs in 4 1
do
    "$runner_python" -B scripts/run_uru_02e.py sections --arms 09 --jobs "$jobs" \
        --output "$output/arm09-j$jobs"
    "$runner_python" -B scripts/run_uru_02e.py sections --arms 10 W --jobs "$jobs" \
        --output "$output/transfer-j$jobs"
    "$runner_python" -B scripts/run_uru_02e.py points --jobs "$jobs" \
        --inputs "$kit/checks/rotated_inputs.json" --output "$output/rotated-j$jobs"
    "$runner_python" -B scripts/run_uru_02e.py points --jobs "$jobs" \
        --seed-manifest "$evidence/freeze.json" --output "$output/shifted-j$jobs"
done
for prefix in arm09 transfer
do
    cmp "$output/$prefix-j1/sections-manifest.json" "$output/$prefix-j4/sections-manifest.json"
    for phase in "$output/$prefix-j4/"*-seam*.json
    do
        cmp "$phase" "$output/$prefix-j1/${phase##*/}"
    done
done
for prefix in rotated shifted
do
    cmp "$output/$prefix-j1/points.json" "$output/$prefix-j4/points.json"
done
echo "Canonical 09, 10, W, rotated and shifted records match at one and four workers." > "$output/parity.txt"

for prefix in arm09 transfer
do
    "$runner_python" -B scripts/score_uru_02e.py sections --sections "$output/$prefix-j4" \
        --controls "$kit/checks/control_cases.json" --ray "$evidence/inputs/W-ray-reference.json" \
        --output "$output/$prefix-score.json"
done
for prefix in rotated shifted
do
    "$runner_python" -B scripts/score_uru_02e.py points --candidates "$output/$prefix-j4" \
        --output "$output/$prefix-score.json"
done
"$runner_python" -B scripts/score_uru_02e_mixed.py extract --archive "$evidence/inputs/mixed-02d2.json" \
    --output "$output/mixed-inputs.json"
"$runner_python" -B scripts/score_uru_02e_mixed.py solve --inputs "$output/mixed-inputs.json" \
    --policy configs/uru_02e/policy.json --output "$output/mixed-j4" --jobs 4
"$runner_python" -B scripts/score_uru_02e_mixed.py score --archive "$evidence/inputs/mixed-02d2.json" \
    --candidates "$output/mixed-j4" --output "$output/mixed-score.json"

"$runner_python" -B scripts/build_uru_02e_lab.py --sections "$output/arm09-j4" \
    --controls "$kit/checks/control_cases.json" --output "$output/viewer"
node scripts/check_uru_02e_product.cjs "$output/viewer" "$output/browser-live"
(cd "$output/viewer" && zip -qr "$output/URU_02E_Offline.zip" .)
mkdir "$output/reopened"
unzip -q "$output/URU_02E_Offline.zip" -d "$output/reopened"
node scripts/check_uru_02e_product.cjs "$output/reopened" "$output/browser-unpacked"
echo "02E reproduction completed at $output"
