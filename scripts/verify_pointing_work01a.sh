#!/usr/bin/env bash
# Maintained Work 01A verifier. Historical result scripts remain untouched.

set -uo pipefail

usage() {
  cat <<'EOF'
usage: verify_pointing_work01a.sh --output DIR --archive-mode present|absent
       [--archive-root DIR] [--python EXE] [--node EXE]
       [--profile full|smoke]

The output directory must be new or empty.  Archive mode is deliberately
explicit: absent never searches for or regenerates missing research data.
The smoke profile exercises runner mechanics only and is intended for the
runner's own regression tests; scientific receipts must use full.
EOF
}

output=""
archive_mode=""
archive_root=""
python_exe="python3"
node_exe="node"
profile="full"
while (($#)); do
  case "$1" in
    --output) output=${2-}; shift 2 ;;
    --archive-mode) archive_mode=${2-}; shift 2 ;;
    --archive-root) archive_root=${2-}; shift 2 ;;
    --python) python_exe=${2-}; shift 2 ;;
    --node) node_exe=${2-}; shift 2 ;;
    --profile) profile=${2-}; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ -z "$output" || -z "$archive_mode" ]]; then
  echo "--output and --archive-mode are required" >&2
  usage >&2
  exit 2
fi
if [[ "$archive_mode" != present && "$archive_mode" != absent ]]; then
  echo "--archive-mode must be present or absent" >&2
  exit 2
fi
if [[ "$profile" != full && "$profile" != smoke ]]; then
  echo "--profile must be full or smoke" >&2
  exit 2
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
root=$(git -C "$script_dir" rev-parse --show-toplevel 2>/dev/null) || {
  echo "runner is not inside a Git worktree" >&2
  exit 2
}

mkdir -p -- "$(dirname -- "$output")"
output_parent=$(cd -- "$(dirname -- "$output")" && pwd -P)
output="$output_parent/$(basename -- "$output")"
if [[ -e "$output" ]] && [[ -n "$(find "$output" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]]; then
  echo "output directory is not empty: $output" >&2
  exit 2
fi
mkdir -p -- "$output/logs" "$output/data" "$output/browser" "$output/archive"
cd "$root"

lab="$root/docs/paper/interactive/pointing_lab"
program="$root/docs/pointing_program"
gates="$output/gates.tsv"
commands="$output/reproducible-commands.log"
printf 'gate\tstatus\texit_code\tlog\tdetail\n' > "$gates"
: > "$commands"
overall=0

case "$output/" in
  "$root/"*) output_relative=${output#"$root/"} ;;
  *) output_relative="" ;;
esac

repo_snapshot() {
  git -C "$root" diff --binary --no-ext-diff
  while IFS= read -r -d '' candidate; do
    if [[ -n "$output_relative" && ( "$candidate" == "$output_relative" || "$candidate" == "$output_relative/"* ) ]]; then
      continue
    fi
    printf 'UNTRACKED %s ' "$candidate"
    if [[ -f "$root/$candidate" ]]; then
      shasum -a 256 "$root/$candidate" | awk '{print $1}'
    else
      printf 'non-file\n'
    fi
  done < <(git -C "$root" ls-files --others --exclude-standard -z)
}

before_snapshot="$output/.repo-before"
repo_snapshot > "$before_snapshot"

record_gate() {
  local name=$1 status=$2 code=$3 log=$4 detail=${5-}
  detail=${detail//$'\t'/ }
  detail=${detail//$'\n'/ }
  printf '%s\t%s\t%s\t%s\t%s\n' "$name" "$status" "$code" "$log" "$detail" >> "$gates"
  if [[ "$status" == FAIL || "$status" == BLOCKED ]]; then overall=1; fi
}

record_skip() {
  local name=$1 detail=$2
  printf '%s\n' "$detail" > "$output/logs/$name.log"
  record_gate "$name" SKIP 0 "logs/$name.log" "$detail"
}

record_blocked() {
  local name=$1 detail=$2
  printf '%s\n' "$detail" > "$output/logs/$name.log"
  record_gate "$name" BLOCKED 125 "logs/$name.log" "$detail"
}

log_command() {
  local name=$1; shift
  printf '%s\t' "$name" >> "$commands"
  printf '%q ' "$@" >> "$commands"
  printf '\n' >> "$commands"
}

run_gate() {
  local name=$1; shift
  local log="$output/logs/$name.log" rc status
  log_command "$name" "$@"
  (cd "$root" && "$@") > "$log" 2>&1
  rc=$?
  if ((rc==0)); then status=PASS
  elif ((rc==126 || rc==127)); then status=BLOCKED
  else status=FAIL
  fi
  record_gate "$name" "$status" "$rc" "logs/$name.log" ""
  return 0
}

run_gate_at() {
  local name=$1 working=$2; shift 2
  local log="$output/logs/$name.log" rc status
  log_command "$name" env "PWD=$working" "$@"
  (cd "$working" && "$@") > "$log" 2>&1
  rc=$?
  if ((rc==0)); then status=PASS
  elif ((rc==126 || rc==127)); then status=BLOCKED
  else status=FAIL
  fi
  record_gate "$name" "$status" "$rc" "logs/$name.log" ""
  return 0
}

export PYTHONPATH="$root/src"
export PYTHONDONTWRITEBYTECODE=1
export MPLBACKEND=Agg
export MPLCONFIGDIR="$output/mpl"
export MYPY_CACHE_DIR="$output/mypy-cache"
mkdir -p -- "$MPLCONFIGDIR" "$MYPY_CACHE_DIR"

run_gate environment "$python_exe" -B -c \
  'import json, pathlib, platform, sys; import grashof_workspace as g; p=pathlib.Path(g.__file__).resolve(); root=pathlib.Path.cwd().resolve(); assert p.is_relative_to(root / "src"), p; print(json.dumps({"executable":sys.executable,"python":platform.python_version(),"import_path":str(p)},sort_keys=True))'
run_gate source_hardening "$node_exe" "$lab/check_uru_hardening.cjs"

if [[ "$profile" == full ]]; then
  run_gate uru_record_export "$node_exe" "$lab/check_uru_methods.cjs" \
    "$output/data/uru-methods-v1.json" "$output/data/source-poses.json"
  if [[ -f "$output/data/source-poses.json" ]]; then
    run_gate source_fk "$python_exe" -B "$lab/check_source_fk.py" "$output/data/source-poses.json"
  else
    record_blocked source_fk "uru_record_export did not produce data/source-poses.json"
  fi
  run_gate uru_hardening_v2_export "$node_exe" "$lab/export_uru_hardening_record.cjs" \
    "$output/data/uru-hardening-v2.json" "$output/data/uru-hardening-poses.json" \
    "$output/data/uru-hardening-measured.json"
  if [[ -f "$output/data/uru-hardening-v2.json" ]]; then
    run_gate uru_hardening_v2_validate "$python_exe" -B -c \
      'from pathlib import Path; import sys; from grashof_workspace.pointing_program import PointingExperimentRecord; p=Path(sys.argv[1]); r=PointingExperimentRecord.from_json(p.read_text(encoding="utf-8")); r.validate_artifacts(p.parent); print(r.schema, len(r.reference_calculations["decisions"]), len(r.new_numerical_estimates["decisions"]))' \
      "$output/data/uru-hardening-v2.json"
  else
    record_blocked uru_hardening_v2_validate \
      "uru_hardening_v2_export did not produce data/uru-hardening-v2.json"
  fi
  if [[ -f "$output/data/uru-hardening-poses.json" ]]; then
    run_gate uru_hardening_pose_extract "$python_exe" -B -c \
      'import json, pathlib, sys; source=pathlib.Path(sys.argv[1]); target=pathlib.Path(sys.argv[2]); data=json.loads(source.read_text(encoding="utf-8")); target.write_text(json.dumps(data["poses"],indent=2)+"\n",encoding="utf-8")' \
      "$output/data/uru-hardening-poses.json" \
      "$output/data/uru-hardening-source-poses.json"
    if [[ -f "$output/data/uru-hardening-source-poses.json" ]]; then
      run_gate uru_hardening_source_fk "$python_exe" -B "$lab/check_source_fk.py" \
        "$output/data/uru-hardening-source-poses.json"
    else
      record_blocked uru_hardening_source_fk \
        "uru_hardening_pose_extract did not produce a source-pose list"
    fi
  else
    record_blocked uru_hardening_pose_extract \
      "uru_hardening_v2_export did not produce data/uru-hardening-poses.json"
    record_blocked uru_hardening_source_fk \
      "uru_hardening_v2_export did not produce data/uru-hardening-poses.json"
  fi

  targeted_tests=(
    tests/test_pointing_families_*.py
    tests/test_parameter_atlas_planar.py
    tests/test_planar3r.py
    tests/test_l5_pointing_oracle.py
    tests/test_l5_positive_control_geometry.py
    tests/test_spatial_v06_corpus.py
    tests/test_spatial_v06_parent_local.py
    tests/test_spatial_v06d1_level_sets.py
    tests/test_pointing_program_records.py
    tests/test_pointing_uru_hardening.py
  )
  run_gate targeted_pytest "$python_exe" -B -m pytest -p no:cacheprovider -o addopts= -q "${targeted_tests[@]}"

  node_controls=(
    check_families_leaves check_extended_families_leaves check_families_atlas
    check_families_sections check_family_workspace check_workspace check_v2_pose
  )
  for control in "${node_controls[@]}"; do
    run_gate "node_$control" "$node_exe" "$lab/$control.cjs"
  done
  run_gate math_pose_export "$node_exe" "$lab/check_math.cjs" "$output/data/math-poses.json"
  if [[ -f "$output/data/math-poses.json" ]]; then
    run_gate math_pose_fk "$python_exe" -B "$lab/check_source_fk.py" "$output/data/math-poses.json"
  else
    record_blocked math_pose_fk "math_pose_export did not produce data/math-poses.json"
  fi
  run_gate analytical_controls "$python_exe" -B "$program/verify_controls.py" --source
  run_gate limited_reference_controls "$python_exe" -B "$program/limited_controls.py"
  run_gate c_polar_probe "$python_exe" -B "$program/c_polar_probe.py"

  if [[ -z "${PA_POINTING_CHROME:-}" || -z "${PA_POINTING_PLAYWRIGHT:-}" ]]; then
    browser_reason="PA_POINTING_CHROME and PA_POINTING_PLAYWRIGHT are required for a fresh offline browser pass"
    for suite in browser_hardening browser_hardening_pose_fk browser_core browser_v2 \
      browser_families browser_six browser_mesh browser_pose_fk; do
      record_blocked "$suite" "$browser_reason"
    done
  else
    run_gate browser_hardening "$node_exe" "$lab/check_uru_hardening_browser.cjs" \
      "$lab" "$output/browser/hardening"
    if [[ -f "$output/browser/hardening/browser-poses.json" ]]; then
      run_gate browser_hardening_pose_fk "$python_exe" -B "$lab/check_source_fk.py" \
        "$output/browser/hardening/browser-poses.json"
    else
      record_blocked browser_hardening_pose_fk \
        "browser_hardening did not produce browser-poses.json"
    fi
    run_gate browser_core "$node_exe" "$lab/check_browser.cjs" "$lab" "$output/browser/core"
    run_gate browser_v2 "$node_exe" "$lab/check_v2_browser.cjs" "$output/browser/v2"
    run_gate browser_families "$node_exe" "$lab/check_families_browser.cjs" "$output/browser/families"
    run_gate browser_six "$node_exe" "$lab/check_families_six_browser.cjs" "$output/browser/families-six"
    run_gate browser_mesh "$node_exe" "$lab/check_mesh_browser.cjs" "$output/browser/mesh"
    if [[ -f "$output/browser/core/browser-poses.json" ]]; then
      run_gate browser_pose_fk "$python_exe" -B "$lab/check_source_fk.py" \
        "$output/browser/core/browser-poses.json"
    else
      record_blocked browser_pose_fk "browser_core did not produce browser-poses.json"
    fi
  fi

  run_gate default_pytest "$python_exe" -B -m pytest -p no:cacheprovider
  run_gate ruff "$python_exe" -B -m ruff check --no-cache .
  run_gate mypy "$python_exe" -B -m mypy src
  run_gate markdown_links "$python_exe" -B scripts/check_markdown_links.py
fi

run_gate git_diff_check git diff --check

if [[ "$archive_mode" == absent ]]; then
  record_skip archive_regeneration \
    "SKIP: archive regeneration explicitly disabled; analytical controls and tracked playback remain enabled"
else
  if [[ -z "$archive_root" ]]; then
    current_worktree=""
    while IFS= read -r line; do
      case "$line" in
        "worktree "*) current_worktree=${line#worktree } ;;
        "branch refs/heads/codex/pa-overnight-20261209") archive_root=$current_worktree ;;
      esac
    done < <(git -C "$root" worktree list --porcelain)
  fi
  if [[ -z "$archive_root" || ! -d "$archive_root" ]]; then
    record_blocked archive_root "archive-present mode could not locate codex/pa-overnight-20261209"
  elif [[ ! -d "$archive_root/outputs/parameter_atlas/pa-overnight-20261209/confirmation" \
       || ! -d "$archive_root/outputs/parameter_atlas/pa-direct-transect-20261211" ]]; then
    record_blocked archive_root "archive-present mode found an incomplete archive root: $archive_root"
  else
    record_gate archive_root PASS 0 "-" "$archive_root"
    run_gate_at archive_replay_export "$archive_root" "$python_exe" -B \
      "$lab/export_replay.py" "$output/archive/replay_data.js"
    run_gate archive_replay_compare cmp "$output/archive/replay_data.js" "$lab/replay_data.js"
    run_gate archive_transect_export "$python_exe" -B scripts/export_parameter_space_transect.py \
      "$archive_root/outputs/parameter_atlas/pa-direct-transect-20261211" \
      "$output/archive/transect-h4-saved-pointing.json"
    run_gate archive_transect_compare cmp \
      "$output/archive/transect-h4-saved-pointing.json" \
      "$root/docs/research/evidence/parameter_space_checkpoint/transect-h4-saved-pointing.json"
    run_gate archive_counts "$python_exe" -B -c \
      'import json, pathlib, sys; replay=pathlib.Path(sys.argv[1]).read_text(); rows=json.loads(replay.split("=",1)[1].strip().removesuffix(";")); assert sum(len(row["samples"]) for row in rows)==1617; transect=json.loads(pathlib.Path(sys.argv[2]).read_text()); cases=transect.get("cases",transect.get("rows",[])); assert len(cases)==6; print("1617 replay samples; 6 transect rows")' \
      "$output/archive/replay_data.js" "$output/archive/transect-h4-saved-pointing.json"
  fi
fi

after_snapshot="$output/.repo-after"
repo_snapshot > "$after_snapshot"
if cmp -s "$before_snapshot" "$after_snapshot" && [[ ! -e "$root/+" ]]; then
  record_gate repository_writes PASS 0 "-" "no writes outside the requested output directory"
else
  {
    echo "Repository state changed while the runner executed, or a stray + file exists."
    diff -u "$before_snapshot" "$after_snapshot" || true
    [[ -e "$root/+" ]] && echo "stray file: $root/+"
  } > "$output/logs/repository_writes.log"
  record_gate repository_writes FAIL 1 "logs/repository_writes.log" "unexpected repository write"
fi
rm -f -- "$before_snapshot" "$after_snapshot"

head=$(git -C "$root" rev-parse HEAD)
branch=$(git -C "$root" branch --show-current)
cat > "$output/manifest.json" <<EOF
{
  "schema": "pointing_program_01a_runner_manifest_v1",
  "reviewed_head": "$head",
  "branch": "$branch",
  "profile": "$profile",
  "archive_mode": "$archive_mode",
  "gate_table": "gates.tsv",
  "commands": "reproducible-commands.log",
  "import_log": "logs/environment.log",
  "history_actions": {"commit": false, "merge": false, "push": false},
  "global_certificate_claimed": false
}
EOF

(
  cd "$output" || exit 1
  : > SHA256SUMS
  while IFS= read -r artifact; do
    shasum -a 256 "$artifact" >> SHA256SUMS
  done < <(find . -type f ! -name SHA256SUMS -print | LC_ALL=C sort)
)

if ((overall)); then
  echo "Work 01A verification has required FAIL/BLOCKED gates; see $gates" >&2
  exit 1
fi
echo "Work 01A verification passed; evidence written to $output"
