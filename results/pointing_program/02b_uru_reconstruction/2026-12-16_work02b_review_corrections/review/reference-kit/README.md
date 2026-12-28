# URU 02B · diagnostic replay

Read URU_02B_Review.md and open URU_02B_Sections.html locally. These two files and all generated evidence are self-contained. The replay scripts require the original research/uru-02b worktree, its 20:52 verified release, Node and a project Python environment with NumPy. The source hashes are supplied for comparison. The review does not install a solver into the Lab.

## Baseline and evidence

- release-atlas.csv and verified-release-sources.json identify the original data and code.
- reach.json contains per-arm results and examples. evidence.jsonl has one record for every originally unresolved node. Indices are signed grid coordinates. Angles in the ledger are radians. The viewer displays degrees.
- audit.json contains the signed-yaw check and the separate directional witness counts. cases.json contains the user-facing contradictions, equivalent-domain census and OBJ checks. locks.json covers the independent Python counterexamples. verification.json records a second distance computation, source FK and thin-shell checks.
- explorer.jsonl comes from the released single-file explorer executed with simulated DOM controls. Only run the helper on the trusted local release. pytest.log and checks.log cover the Python run and original release checksums.

## Reproduce separately

From this extracted directory, with the project environment activated, set repo to the actual source path. Use a fresh output directory. The main audit intentionally refuses to overwrite a ledger.

```sh
set -eu
here="$PWD"
repo="$HOME/Documents/Back-to-Grashof-URU-02B"
lab="$repo/docs/paper/interactive/pointing_lab"
release="$repo/results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_verified_release"
out=$(mktemp -d)
export PYTHONPATH="$repo/src" PYTHONDONTWRITEBYTECODE=1
node "$here/review_02b_reach.cjs" "$lab" "$out/evidence.jsonl" > "$out/reach.json"
python -B "$here/verify.py" "$repo" "$out"
node "$here/audit_02b.cjs" "$repo" "$out"
node "$here/cases.cjs" "$repo" > "$out/cases.json"
node "$here/check_explorer.cjs" "$lab" "$release" > "$out/explorer.jsonl"
python -B "$here/locks.py" > "$out/locks.json"
node "$here/sections.cjs" "$lab" "$out"
python - "$out" <<'PY'
from pathlib import Path
import sys
out=Path(sys.argv[1])
(out/'URU_02B_Sections.html').write_text(Path('sections.template.html').read_text().replace('__REPLACE_DATA__',(out/'sections.json').read_text()))
PY
echo "$out"
```

With @napi-rs/canvas available on the Node module search path, run `node check_sections.cjs "$out"` to exercise the embedded report controls with a simulated DOM and render the PNG.

The original direction probes in review_02b_reach.cjs serve as a cross-check. The distance and wrist calculations make their own decisions. The tested floating-point guards apply to the frozen geometry scale. Recheck near equality, use verified interval bounds and validate new profiles before promoting any claims.
