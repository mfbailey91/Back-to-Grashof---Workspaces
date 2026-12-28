#!/bin/sh
set -eu

repo_path=${1:-"$PWD"}
evidence_out=${2:-"$(mktemp -d)"}
cd "$repo_path"
mkdir -p "$evidence_out"

lab=docs/paper/interactive/pointing_lab
program=docs/pointing_program
base_commit=c48dfd9ef38c2e7bb345f313b107a472b17e2d2a

# Baseline-red discriminator. Failure at directionCoverage is expected.
baseline_dir=$(mktemp -d)
git show "$base_commit:$lab/pointing_math.js" > "$baseline_dir/pointing_math.js"
git show "$base_commit:$lab/v2_pose.js" > "$baseline_dir/v2_pose.js"
cp "$lab/check_uru_methods.cjs" "$baseline_dir/check_uru_methods.cjs"
if node "$baseline_dir/check_uru_methods.cjs" > "$evidence_out/baseline-old-behavior.log" 2>&1
then
  echo "Baseline unexpectedly passed" >&2
  exit 1
fi

# Work 01 source result and independent production-chain verification.
node "$lab/check_uru_methods.cjs" +  "$evidence_out/uru-methods.json" "$evidence_out/uru-poses.json"
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 +  python -B "$lab/check_source_fk.py" "$evidence_out/uru-poses.json"

# Documented targeted verification plus the typed Work 01 record.
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg +  MPLCONFIGDIR="$evidence_out/mpl" +  python -B -m pytest -p no:cacheprovider -o addopts='' -q +  tests/test_pointing_families_*.py tests/test_parameter_atlas_planar.py +  tests/test_planar3r.py tests/test_l5_pointing_oracle.py +  tests/test_l5_positive_control_geometry.py tests/test_spatial_v06_corpus.py +  tests/test_spatial_v06_parent_local.py tests/test_spatial_v06d1_level_sets.py +  tests/test_pointing_program_records.py

for test_name in check_families_leaves check_extended_families_leaves +  check_families_atlas check_families_sections check_family_workspace +  check_workspace check_v2_pose
do
  node "$lab/$test_name.cjs"
done
node "$lab/check_math.cjs" "$evidence_out/math-poses.json"
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 +  python -B "$lab/check_source_fk.py" "$evidence_out/math-poses.json"
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -B "$program/verify_controls.py" --source
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -B "$program/limited_controls.py"
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -B "$program/c_polar_probe.py"

# Offline browser verification. Set these two paths for the local installation.
: "${PA_POINTING_PLAYWRIGHT:?set PA_POINTING_PLAYWRIGHT to the Playwright module}"
: "${PA_POINTING_CHROME:?set PA_POINTING_CHROME to the Chrome executable}"
browser_out="$evidence_out/browser"
node "$lab/check_browser.cjs" "$lab" "$browser_out/core"
node "$lab/check_v2_browser.cjs" "$browser_out/v2"
node "$lab/check_families_browser.cjs" "$browser_out/families"
node "$lab/check_families_six_browser.cjs" "$browser_out/families-six"
node "$lab/check_mesh_browser.cjs" "$browser_out/mesh"
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 +  python -B "$lab/check_source_fk.py" "$browser_out/core/browser-poses.json"

PYTHONPATH=src mypy src/grashof_workspace/pointing_program +  tests/test_pointing_program_records.py
ruff check src/grashof_workspace/pointing_program +  tests/test_pointing_program_records.py tests/test_pointing_families_source.py
python -B scripts/check_markdown_links.py
git diff --check

# The full Ruff result is recorded separately because the package-exact
# c_polar_probe.py currently has a pre-existing import-order finding.
if ! ruff check .
then
  echo "Recorded known package-exact Ruff finding; changed files passed." >&2
fi

echo "Evidence written to $evidence_out"
