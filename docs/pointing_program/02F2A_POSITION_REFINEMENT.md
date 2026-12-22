# 02F.2A A4 position refinement

The fallback runs only when the inherited position status is OPEN and the
positive-link target lies strictly inside the ideal radial shell. A numerical
YES with strict grade OPEN already has a checked pose.

Physical component products are enumerated in the authored calibration's
canonical order. The code first checks one inherited 02F.1 receipt per
component product, omitting that repeat when the product is the original
problem. Remaining OPEN products may be subdivided on physical Q1. Subdivision
is limited to four equal closed intervals for Q1 spans of at least 30°,
with a total cap of 40 child calculations and at most two partition levels.
The exact endpoint transforms use the original physical units and calibration.
An uninterrupted prefix proves nothing about omitted products.

A child pose is rebuilt under the unsplit parent, checked against all literal
stops and replayed by source FK and the independent rotation product. A child
exclusion is reopened through the existing 02F.1 proof verifier. Parent
exclusion also requires the full component product and an exact closed cover
of any subdivided interval, including all shared seams. A non-split domain
cannot be changed by a child. The proof binds its original receipt, parent,
ordered child receipts, budgets, and unsplit witness. This proof covers only
existential position.

For edited Arm 09 at centers 12672 and 12834 of the registered 27³ grid,
a 60° split leaves one child OPEN per center. Four 30° children per center
are checked strict NO. The historical disconnected reflected/lifted case
finds an independently restored numerical YES from the 27th physical
component, with strict grade OPEN. No archived pose or outcome is used to
select the candidate. A one-call interruption remains OPEN.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
"$PYTHON" scripts/check_uru_02f2a_refinement.py --output "$run/a4-refinement.json"
"$PYTHON" -m pytest -p no:cacheprovider -o addopts= -q tests/test_uru_02f2a_refinement.py
```
