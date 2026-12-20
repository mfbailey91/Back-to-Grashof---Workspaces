#!/bin/sh
# Recover, rebuild and independently reopen a Work 02F review.
set -eu
if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
    echo "Usage: sh reproduce_uru_02f.sh REVIEW REPOSITORY_WITH_BASE [NEW_OUTPUT]" >&2
    exit 2
fi
review=$(CDPATH='' cd "$1" && pwd)
repo=$(CDPATH='' cd "$2" && pwd)
runner=${PYTHON:-python3}
if [ "$#" -eq 3 ]; then
    mkdir "$3"
    output=$(CDPATH='' cd "$3" && pwd)
else
    output=$(mktemp -d "${TMPDIR:-/tmp}/uru-02f-reproduce.XXXXXXXX")
fi
printf '02F reproduction output %s\n' "$output"
base=7224bb72973600aa3d7a95a44724583a48551c7e
evidence="$review/evidence"
work="$output/recovered"
mkdir "$work" "$output/kit"
git -C "$repo" cat-file -e "$base^{commit}"
git -C "$repo" archive "$base" | tar -xf - -C "$work"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
if [ -f "$review/SHA256SUMS" ]; then
    (cd "$review" && shasum -a 256 -c SHA256SUMS) > "$output/review-checksums.txt"
fi
"$runner" -B - "$evidence" "$work" "$output/kit" "$base" "$output/recovery.json" <<'PY'
import hashlib
import json
import sys
import zipfile
from pathlib import Path, PurePosixPath

evidence, root, kit_output, base, receipt = sys.argv[1:]
evidence, root, kit_output, receipt = map(Path, (evidence,root,kit_output,receipt))

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def require(check,message):
    if not check:
        raise ValueError(message)

def safe(name):
    p=PurePosixPath(name)
    return bool(p.parts) and not p.is_absolute() and "\\" not in name and all(
        not part.startswith(".") for part in p.parts
    )

def members(archive):
    names=archive.namelist()
    require(len(names)==len(set(names)) and all(map(safe,names)),"duplicate or unsafe archive members")
    return set(names)

source=evidence/"URU_02F_Source.zip"
require(source.is_file(),"missing source archive")
with zipfile.ZipFile(source) as archive:
    inventory=members(archive)
    source_manifest=archive.read("manifest.json")
    m=json.loads(source_manifest)
    require(m["schema"]=="uru.02f.source-overlay.v1" and m["base"]==base and
            m["branch"]=="research/uru-02f-kinematics","unexpected source manifest")
    require(len(m["inherited"])==188,"invalid inherited inventory")
    parent_manifest=archive.read("parent-02e-source-manifest.json")
    require(digest(parent_manifest)==m["parent_manifest_sha256"] and
            json.loads(parent_manifest)["files"]==m["inherited"],"inherited overlay identity changed")
    contract=archive.read("parent-contract.json")
    require(digest(contract)==m["parent_contract_sha256"] and
            json.loads(contract)["files"]["evidence/URU_02E_Source.zip"]==m["parent_source_archive_sha256"],
            "parent 02E contract differs")
    files=m["files"]
    require(set(m["inherited"])|set(m["new_files"])==set(files),"wrong inherited or new source inventory")
    for name,record in m["inherited"].items():
        require((record!=files[name]) == (name in m["changed_parent_files"]),
                f"wrong inherited status: {name}")
    require(inventory==set(("manifest.json","parent-02e-source-manifest.json","parent-contract.json",
                            "02F_SOURCE_SHA256SUMS"))|{"overlay/"+name for name in files},
            "unexpected source overlay archive content")
    ledger="".join(f"{spec['sha256']}  overlay/{name}\n" for name,spec in sorted(files.items()))
    require(archive.read("02F_SOURCE_SHA256SUMS")==ledger.encode(),"source ledger differs")
    for name,spec in files.items():
        raw=archive.read("overlay/"+name)
        dest=root/name
        require(safe(name) and dest.resolve()==dest and digest(raw)==spec["sha256"],
                f"overlay identity failure: {name}")
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(raw)
        dest.chmod(0o755 if spec["executable"] else 0o644)
        require(digest(dest.read_bytes())==spec["sha256"],f"recovered bytes differ: {name}")

for name,want in m["published_inputs"].items():
    require(safe(name) and digest((evidence/name).read_bytes())==want,f"external input changed: {name}")
with zipfile.ZipFile(evidence/"inputs/URU_02F_Codex_Package.zip") as kit:
    inventory=members(kit)
    required={"URU_02F/SHA256SUMS"}
    for line in kit.read("URU_02F/SHA256SUMS").decode().splitlines():
        h,name=line.split("  ",1)
        name="URU_02F/"+name
        require(name not in required and digest(kit.read(name))==h,f"bad kit file: {name}")
        required.add(name)
    require(required==inventory and kit.read("URU_02F/contracts/parent.json")==contract,
            "kit inventory or parent contract changed")
    kit.extractall(kit_output)
receipt.write_text(json.dumps({"status":"VERIFIED","base":base,"source_files":len(files),
    "inherited":len(m["inherited"]),"source_archive_sha256":digest(source.read_bytes()),
    "source_manifest_sha256":digest(source_manifest),"verified_inputs":m["published_inputs"]},sort_keys=True,indent=2)+"\n")
PY

kit="$output/kit/URU_02F"
cd "$work"
export PYTHONPATH="$PWD/src:$PWD/scripts"
"$runner" -B - <<'PY' > "$output/runtime.json"
import json
import platform
import subprocess
import sys
import numpy
import scipy
import pytest

print(json.dumps({"python":sys.version,"numpy":numpy.__version__,"scipy":scipy.__version__,
    "pytest":pytest.__version__,"node":subprocess.check_output(["node","--version"],text=True).strip(),
    "platform":platform.platform()},indent=2))
PY
"$runner" -B -m pytest -o addopts= -p no:cacheprovider -q \
    tests/test_pointing_families_source.py tests/test_pointing_planar_slice.py \
    tests/test_uru_01b_*.py tests/test_uru_01c_*.py tests/test_uru_01d_*.py \
    tests/test_pointing_limits.py tests/test_pointing_limited_a.py \
    tests/test_pointing_limited_a_position.py tests/test_uru_02c_position.py \
    tests/test_uru_02d*.py tests/test_uru_02e_*.py tests/test_uru_02f_*.py > "$output/pytest.txt"
lab=docs/paper/interactive/pointing_lab
node "$lab/check_math.cjs" > "$output/math.txt"
node "$lab/check_robot.cjs" > "$output/robot.txt"
node "$lab/check_uru_02d2_pointing.cjs" > "$output/02d2-pointing.txt"
"$runner" -B "$kit/checks/check_boundary_identities.py" > "$output/exact-boundary-checks.json"
"$runner" -B "$evidence/verify_uru_02f_atlas_pins.py" --probes "$kit/preview/probes.json" \
    --output "$output/verified-pins" > "$output/forced-atlas-checks.json"
if [ -d "$evidence/f2-verified-pins" ]; then
    for file in "$output"/verified-pins/*.json; do
        cmp "$file" "$evidence/f2-verified-pins/${file##*/}"
    done
fi
if [ "${URU_02F_RECOVER_ONLY:-0}" = 1 ]; then
    printf 'Clean-source tests and pin replays complete in %s\n' "$output"
    exit 0
fi

seed=$("$runner" -B - "$evidence/blind/composition.json" <<'PY'
import json
import sys
from pathlib import Path
print(json.loads(Path(sys.argv[1]).read_bytes())["seed"])
PY
)
"$runner" -B scripts/blind_uru_02f.py --seed "$seed" --output "$output/blind-input"
for name in requests.json withheld.json composition.json; do
    cmp "$output/blind-input/$name" "$evidence/blind/$name"
done
for jobs in 1 4; do
    "$runner" -B scripts/run_uru_02f.py solve --inputs "$output/blind-input/requests.json" \
        --jobs "$jobs" --output "$output/blind-$jobs"
done
cmp "$output/blind-1/candidates.json" "$output/blind-4/candidates.json"
cmp "$output/blind-1/seal.json" "$output/blind-4/seal.json"
"$runner" -B scripts/score_uru_02f.py --inputs "$output/blind-input/requests.json" \
    --candidates "$output/blind-4" --expected "$output/blind-input/withheld.json" \
    --output "$output/blind-score.json" --blind
"$runner" -B scripts/run_uru_02f.py cache --inputs "$output/blind-input/requests.json" \
    --output "$output/cache.json"

development="$evidence/development"
if [ -n "${URU_02E_REVIEW:-}" ]; then
    "$runner" -B "$kit/checks/parent.py" "$URU_02E_REVIEW" > "$output/parent-02e-check.json"
    "$runner" -B scripts/run_uru_02f.py development --parent "$URU_02E_REVIEW" \
        --kit "$kit" --output "$output/development-input"
    cmp "$output/development-input/requests.json" "$development/requests.json"
    cmp "$output/development-input/scorer-inputs.json" "$development/scorer-inputs.json"
    development="$output/development-input"
fi
if [ -f "$development/requests.json" ] && [ -f "$development/scorer-inputs.json" ]; then
    "$runner" -B scripts/run_uru_02f.py solve --inputs "$development/requests.json" \
        --jobs 4 --output "$output/development"
    "$runner" -B scripts/score_uru_02f.py --inputs "$development/requests.json" \
        --candidates "$output/development" --expected "$development/scorer-inputs.json" \
        --output "$output/development-score.json"
fi

"$runner" -B scripts/sample_uru_02f.py --probes "$kit/preview/probes.json" \
    --additional "$kit/contracts/additional_pins.json" --output "$output/centers" --jobs 4
"$runner" -B scripts/build_uru_02f_lab.py --data "$output/centers/viewer-data.json" \
    --charted "$output/verified-pins" --output "$output/viewer" --archive "$output/URU_02F_Offline.zip"
unzip -tq "$output/URU_02F_Offline.zip"
mkdir "$output/unpacked"
unzip -q "$output/URU_02F_Offline.zip" -d "$output/unpacked"
(cd "$output/unpacked" && shasum -a 256 -c SHA256SUMS) > "$output/unpacked-checks.txt"
for location in viewer unpacked; do
    node scripts/check_uru_02f_viewer.cjs "$output/$location" > "$output/$location-node.json"
done
browser_status=0
for location in viewer unpacked; do
    node scripts/check_uru_02f_product.cjs "$output/$location" "$output/$location-browser" \
        > "$output/$location-browser.log" 2>&1 || browser_status=1
done
printf '02F reproduction outputs and receipts are at %s\n' "$output"
exit "$browser_status"
