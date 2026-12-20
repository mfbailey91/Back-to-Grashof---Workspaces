# Replay Work 02F.4A

Open the review index or unzip `URU_02F4A_Offline.zip` into an empty directory and open its `index.html`. The live Lab entry is `/index.html?lab=v2&family=A&workspace=limited&experiment=02f4`. Run `PYTHON="$PYTHON" sh launch.sh --port 0` from this result directory for a fresh local service. Set `URU02F4A_SOURCE` if using a separately recovered source tree. Offline replay uses the checked embedded corpus.

Set `PYTHON` to the project interpreter, `release` to this directory, `repo` to a checkout containing the pinned base, `clean` and `unpacked` to new paths, and `run` to a fresh evidence directory. Set `kit` to the extracted kit. Keep sensitive local paths out of shared reports.

```sh
(cd "$release" && shasum -a 256 -c SHA256SUMS)
"$PYTHON" "$release/package_uru_02f4a_source.py" recover \
  --source "$release/URU_02F4A_Source.zip" --repo "$repo" --output "$clean"
mkdir "$unpacked" "$run"
unzip -q "$release/URU_02F4A_Offline.zip" -d "$unpacked"
(cd "$unpacked" && shasum -a 256 -c SHA256SUMS)
cd "$clean"
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
"$PYTHON" -m pytest -p no:cacheprovider -o addopts= -q \
  tests/test_uru_02f1*.py tests/test_uru_02f2*.py tests/test_uru_02f3*.py tests/test_uru_02f4*.py
"$PYTHON" scripts/serve_uru_02f4.py --lab "$unpacked/lab" --grids "$release/grids" --port 0
```

Use the printed loopback origin as `origin`. Set `PA_POINTING_CHROME` when needed and use the project's Playwright on `NODE_PATH`.

```sh
node scripts/check_uru_02f4_browser.cjs "$origin" "$unpacked" "$run/native"
node scripts/check_uru_02f4a_atlas.cjs "$unpacked/lab" "$run/axes"
node scripts/check_uru_02f4a_offline_downloads.cjs "$unpacked" \
  "$release/evidence/frozen-heading-requests.json" "$run/downloads"
"$PYTHON" scripts/check_uru_02f4a_offline_packets.py \
  --inputs "$release/evidence/frozen-heading-requests.json" --downloads "$run/downloads" \
  --grids "$release/grids" --output "$run/readback"
node scripts/check_uru_02f4a_cold_browser.cjs "$PYTHON" "$unpacked/lab" "$release/grids" \
  "$kit/frozen_review/contracts/requests.json" "$run/restarts"
```

The [grader replay](evidence/grading/REPLAY.md), [retention replay](evidence/A2_REPLAY.md), [elbow replay](evidence/a1/REPLAY.md) and [offline transfer replay](evidence/a6/REPLAY.md) contain per-ticket checks. The parameter candidate writer reads only `parameter_inputs.json` and produces a seal before a separate score command reads `parameter_grading.json`. The unreleased historical defects appear under `evidence/parent` and in parent-red tests. These records are a baseline for the correction.

To build a new viewer from the recovered source and the verified atlas:

```sh
"$PYTHON" scripts/build_uru_02f4_lab.py --grids "$release/grids" \
  --pins "$release/evidence/inspection-pins.json" \
  --replay-requests "$release/evidence/frozen-heading-requests.json" \
  --regions "$release/evidence/regions.json" --output "$run/viewer" --archive "$run/viewer.zip"
```
