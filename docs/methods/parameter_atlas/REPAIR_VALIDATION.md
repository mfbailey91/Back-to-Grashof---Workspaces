# Repair and handoff validation

**Date:** 2026-12-08.
**Reviewed base:** `88506a1454f8cb0745f8c566c5f8aeb24d18fc9f`.
The remote `research/spatial-fourbar-family-solvers` branch was checked and still
pointed to that commit while this handoff was prepared.

## Delivered software changes

**PA-01A:** Closure-feasible seeds and discovery candidates must also satisfy the
declared physical joint domain. Explicit admissible lifts are retained; periodic
representative selection is confined to admission; continued lifted coordinates
must stay within the physical interval. Discovery reports declared bounds and
explicitly remains incomplete for constrained searches and extra nonperiodic lifts.

**PA-01B:** Stored joint directions must form the directed traversal used by the
fast closure product. Malformed reversed/reordered loops fail construction and
import instead of reaching incompatible closure calculations. No automatic axis
or role conversion is attempted.

The two repair packets document the exact behavior and narrow test commands.

## Verification actually performed

| Check | Result |
|---|---|
| Physical-domain regressions plus continuation/global-accounting/global-pilot tests | 63 passed, including 15 new cases |
| Directed-loop regressions plus geometry/constraints/source-UURU tests | 63 passed, including 9 new cases |
| Combined `tests/spatial_fourbar_solver` suite | **215 passed, 1 skipped** in 71.94 seconds |
| Independent physical-boundary review | Periodic/nonperiodic intervals around 0 and 2 pi; both rays stop correctly; no inadmissible stored physical lifts |
| Original out-of-limit planted-zero reproduction | Invalid correction/trace; discovery unresolved with zero witnesses |
| New mathematical/paper/packet cross-review | Role-specific planar identities and scope checked; stage boundaries and label choice corrected |
| Preliminary figure generator | Exact IK/FK consistency assertions passed; accepted heading samples 449/721 and 721/721 |
| Figure inspection | PNG inspected; labels clarified as wrist locus, with terminal heading opposite its radius vector |
| Local Markdown links | All resolve, including staged new documents |
| Protected evidence/config/status paths | No changes against reviewed base |

The combined test command used the repository's installed scientific dependencies
and pytest 9.2.0 made available in the review environment:

```bash
PYTHONPATH=src MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1 \
  python -m pytest -p no:cacheprovider tests/spatial_fourbar_solver --tb=short
```

The one skipped test requires the pinned `ibexsolve` executable, which is absent
in this environment. An installed pytest plugin emits a deprecation warning.
Ruff was unavailable and was not run. This receipt does not claim a whole-repository
test or lint run, new interval certification, or execution of held-out outcomes.

## Delivered paper and planning materials

The parameter-space derivation, literature notes/BibTeX, paper outline, preliminary
static figure and storyboard are provided. The roadmap, thesis, mathematical
notation crosswalk, reference index, navigation and ADR-065 are updated. The
dependency queue and eight packets make the next work individually executable
in Cursor or Codex.

The PA-02A atlas package, coupled interactive view, final animation, restricted
spatial dataset, neighbor benchmark and predictive evaluation remain staged.
The target CLI in the execution guide is explicitly a future interface.

## Scientific limits retained

Joint-limit admission is a correctness repair, not a complete constrained-domain
search or activation of joint-limit workspace research. The planar picture uses
ideal unrestricted joints and its analytic classification; plotted angle samples
illustrate it rather than certify it.

The current SF4 report remains `PARTIAL_WITH_BLOCKERS`. Historical configs,
results and `CURRENT_STATUS.md` are unchanged. Standalone spatial results retain
`mechanism_explorer_only` and `accepted_for_reconstruction=false`. No new parent
completeness, behavior-region certification, predictive accuracy, or spatial
workspace reconstruction is claimed by this handoff.
