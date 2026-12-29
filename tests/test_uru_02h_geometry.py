from dataclasses import asdict
from fractions import Fraction

from grashof_workspace.pointing_families.uru_02h.validation import (
    audit,
    first_invalid,
    inspect_pair,
    mesh_digest,
)

TETRA = [(0, 0, 0), (2, 0, 0), (0, 2, 0), (0, 0, 2)]
# Right-handed faces, with the normal pointing away from the interior.
FACES = [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)]


def kinds(result):
    return {issue.kind for issue in result.issues}


def two_tetrahedra(second, *, reverse=False):
    second_faces = [tuple(index + 4 for index in face) for face in FACES]
    if reverse:
        second_faces = [face[::-1] for face in second_faces]
    return TETRA + second, FACES + second_faces


def test_valid_closed_mesh_preserves_indexed_edges_and_exact_nesting():
    result = audit(TETRA, FACES, expected_shells=1)
    assert result.verdict == "ACCEPT"
    assert result.candidate_pairs == 6
    assert result.shells[0].euler == 2
    assert result.shells[0].depth == 0
    assert Fraction(result.shells[0].signed_volume) == Fraction(4, 3)

    cavity = [
        (
            Fraction(x, 8) + Fraction(1, 8),
            Fraction(y, 8) + Fraction(1, 8),
            Fraction(z, 8) + Fraction(1, 8),
        )
        for x, y, z in TETRA
    ]
    assert audit(*two_tetrahedra(cavity, reverse=True)).verdict == "ACCEPT"
    assert "shell-orientation" in kinds(audit(*two_tetrahedra(cavity)))
    assert "missing-shell" in kinds(audit(TETRA, FACES, expected_shells=2))


def test_inverted_shell_and_chart_inversion():
    assert "shell-orientation" in kinds(audit(TETRA, [face[::-1] for face in FACES]))
    normals = [(0, 0, 1), (0, -1, 0), (1, 1, 1), (-1, 0, 0)]
    issues = audit(TETRA, FACES, chart_normals=normals).issues
    assert [(issue.kind, issue.faces) for issue in issues] == [("inverted-chart", (0,))]


def test_uncertain_chart_does_not_mask_reversed_shell():
    # First normal lies in the face. The other three agree with the reversed shell.
    normals = [(1, 0, 0), (0, 1, 0), (-1, -1, -1), (1, 0, 0)]
    observed = audit(TETRA, [face[::-1] for face in FACES], chart_normals=normals)
    assert observed.verdict == "REJECT"
    assert kinds(observed) == {"chart-undecided", "shell-orientation"}
    assert observed.shells[0].depth == 0
    control = audit(TETRA, FACES, chart_normals=[tuple(-v for v in n) for n in normals])
    assert control.verdict == "PARTIAL"
    assert kinds(control) == {"chart-undecided"}


def test_vertex_link_must_be_one_cycle_even_when_no_edge_has_a_defect():
    vertices = TETRA + [(-2, 0, 0), (0, -2, 0), (0, 0, -2)]
    remap = [0, 4, 5, 6]
    second = [tuple(remap[i] for i in reversed(face)) for face in FACES]
    result = audit(vertices, FACES + second)
    assert "bad-vertex-link" in kinds(result)
    assert "edge-incidence" not in kinds(result)


def test_crossing_closed_surfaces_pass_combinatorics_but_fail_geometry():
    shifted = [(x + Fraction(1, 2), y + Fraction(1, 3), z + Fraction(1, 4)) for x, y, z in TETRA]
    vertices, faces = two_tetrahedra(shifted)
    result = audit(vertices, faces)
    assert result.verdict == "REJECT"
    assert "strict-piercing" in kinds(result)
    assert "edge-incidence" not in kinds(result)
    assert any(issue.point for issue in result.issues if issue.kind == "strict-piercing")


def test_coplanar_overlap_beyond_the_shared_edge_and_retained_seam():
    vertices = [(0, 0, 0), (2, 0, 0), (0, 2, 0), (1, 1, 0), (0, -2, 0)]
    assert inspect_pair(vertices, [(0, 1, 2), (1, 0, 3)], 0, 1).kind == "coplanar-overlap"
    assert inspect_pair(vertices, [(0, 1, 2), (1, 0, 4)], 0, 1) is None


def test_isolated_unindexed_tangency_and_literal_coordinates():
    second = [(x + 2, y, z) for x, y, z in TETRA]
    assert "nonincident-contact" in kinds(audit(*two_tetrahedra(second)))
    # Translating by a tiny literal decimal makes disjoint sheets. The projection
    # boxes may still touch in binary64 but exact wire coordinates decide.
    tiny_gap = [(str(Fraction(x) + Fraction("2.00000000000000000001")), y, z) for x, y, z in TETRA]
    assert audit(*two_tetrahedra(tiny_gap)).verdict == "ACCEPT"
    original = [(str(Fraction(x) + 2), y, z) for x, y, z in TETRA]
    assert mesh_digest(*two_tetrahedra(tiny_gap)) != mesh_digest(*two_tetrahedra(original))


def test_collapsed_and_repeated_faces_have_separate_diagnostics():
    vertices = TETRA + [(1, 0, 0)]
    result = audit(vertices, FACES + [FACES[0], (0, 4, 1)])
    assert {"collapsed-face", "duplicate-face"} <= kinds(result)


def test_candidate_budget_cannot_be_used_to_claim_acceptance():
    result = audit(TETRA, FACES, max_candidate_pairs=0)
    assert result.verdict == "PARTIAL"
    assert "pair-budget" in kinds(result)


def test_first_invalid_realization_binds_arrays_and_ancestry():
    stages = [
        ("source", TETRA, FACES),
        ("decoded-JS", TETRA, FACES + [FACES[0]]),
    ]
    reports = first_invalid(stages, ancestry=lambda stage, face: f"{stage}/{face}")
    assert [report.stage for report in reports] == ["source", "decoded-JS"]
    assert reports[0].mesh_sha256 == mesh_digest(TETRA, FACES)
    assert reports[1].verdict == "REJECT"
    assert reports[1].ancestry_sha256 != reports[0].ancestry_sha256
    assert next(i for i in reports[1].issues if i.kind == "duplicate-face").ancestry == (
        "decoded-JS/0",
        "decoded-JS/4",
    )
    assert asdict(reports[1])["mesh_sha256"] == mesh_digest(*stages[1][1:])


def test_multi_node_pair_traversal_matches_brute_force_and_accepts_numpy_arrays():
    from itertools import combinations

    import numpy as np

    vertices = []
    faces = []
    for dx in [0, 3, 6, 0.5, 3.5, 6.5]:
        faces.extend([tuple(v + len(vertices) for v in face) for face in FACES])
        vertices.extend([(x + dx, y + dx / 8, z) for x, y, z in TETRA])
    observed = audit(np.asarray(vertices), np.asarray(faces))
    brute = {
        (a, b)
        for a, b in combinations(range(len(faces)), 2)
        if inspect_pair(vertices, faces, a, b) is not None
    }
    assert brute
    assert {issue.faces for issue in observed.issues} == brute


def test_exact_piercing_survives_rational_unit_rescaling_and_reflection():
    vertices = [(0, 0, -2), (0, 0, 2), (2, 0, 1), (-1, -1, 0), (2, -1, 0), (0, 2, 0)]
    faces = [(0, 1, 2), (3, 4, 5)]
    for scale in (Fraction(1, 10**200), Fraction(1), Fraction(10**200)):
        reflected = [(scale * x, -scale * y, scale * z) for x, y, z in vertices]
        result = inspect_pair(reflected, faces, 0, 1)
        assert result is not None
        assert result.kind == "strict-piercing"
        assert tuple(map(Fraction, result.point)) == (0, 0, 0)
