"""Compare finite wire observations against typed physical sections."""

from fractions import Fraction as Q
from itertools import pairwise
from math import ceil, isfinite, sqrt

from ..uru_02g2 import triangles as vec
from ..uru_02g2.surface_checks import section, section_area, typical_area, typical_reference
from ..uru_02g3.endpoints import IndexedWire
from ..uru_02g5 import patches, section_areas
from . import sections

GRADES = ("PASS", "FAIL", "WIRE_OPEN", "REFERENCE_OPEN", "DUPLICATE", "INAPPLICABLE")
CELLS = frozenset(("YES", "NO"))


def _bracket(raw):
    a, b = map(Q, raw)
    if not 0 <= a <= b <= 1:
        raise ValueError("physical section bracket is outside the directed request")
    return a, b


def _probe_grades(physical, packet, parameters):
    events = packet["events"]
    p, q = map(vec.vector, (packet["start"], packet["finish"]))
    profile = patches.bind(physical)
    probes = []
    for t in sorted(set(parameters)):
        t = Q(t)
        if not 0 <= t <= 1:
            raise ValueError("line probe is outside the request")
        grade = events[0]["point"]
        for event in events:
            lo, hi = _bracket(event["parameter"])
            if t < lo:
                break
            if t <= hi:
                grade = event["point"] if lo == hi else patches.classify(
                    profile, vec.segment_point(p, q, t), reader=True,
                )
                break
            grade = event["right"]
        probes.append([str(t), grade])
    return probes


def exact_line(physical, start, finish, parameters=None, *, packet=None):
    """Bind grade, transitions, closed endpoint events and isolated points."""
    packet = sections.cut(physical, start, finish) if packet is None else packet
    packet = sections.reopen(physical, packet)
    if any(vec.vector(raw) != vec.vector(packet[key])
           for raw, key in ((start, "start"), (finish, "finish"))):
        raise ValueError("independent section record has another directed request")
    events = packet["events"]
    contacts = [events[index]["parameter"] for index in packet["contacts"]]
    brackets = [event["parameter"] for event in events
                if event["location"] != "UNRESOLVED" and {event["left"], event["right"]} == CELLS]
    endpoint_contacts = [event["parameter"][0] for event in events if
                         event["request"] != "interior" and event["point"] == "YES" and event["features"]]
    if parameters is None:
        boundaries = [(Q(0), Q(0)), *map(_bracket, [*brackets, *contacts]), (Q(1), Q(1))]
        parameters = {Q(0), Q(1), *[(before[1] + after[0])/2
                                    for before, after in pairwise(sorted(boundaries))
                                    if before[1] < after[0]]}
    return {
        "start": packet["start"], "finish": packet["finish"], "brackets": brackets,
        "contacts": contacts, "endpoint_contacts": endpoint_contacts,
        "probes": _probe_grades(physical, packet, parameters), "status": packet["status"],
        "unresolved": packet["unresolved"], "span_count": len(packet["intervals"]),
        "two_yes_tangencies": [event["parameter"] for event in events if event["features"]
                               and event["left"] == event["point"] == event["right"] == "YES"],
        "proof_sha256": packet["sha256"], "authority": "02H.0-independent-directed-section",
    }


def archived_line(row):
    """Read frozen reference geometry. Its old observations are read separately."""
    contacts = [item["parameter"] for item in (row["detail"] or {}).get("contacts", ())]
    start, finish = map(vec.vector, (row["p"], row["q"]))
    blanks = {"endpoint_contacts": [], "two_yes_tangencies": [], "span_count": None}
    return {
        "start": list(map(str, start)), "finish": list(map(str, finish)),
        "brackets": row["brackets"], "contacts": contacts, "probes": row["probes"],
        "status": row["reference"], "authority": "frozen-02G.5-line-reference", **blanks,
    }


def _contact_check(ref, wire):
    wanted = list(map(_bracket, ref["contacts"]))
    exterior = set(map(Q, ref["endpoint_contacts"]))
    expected_interior = [(lo, hi) for lo, hi in wanted if (lo, hi) not in ((0, 0), (1, 1))]
    actual_ends = set(map(Q, wire["endpoint_hits"]))
    actual_interior = set(map(Q, wire["contacts"]))
    missed = sum(not any(lo <= t <= hi for t in actual_interior) for lo, hi in expected_interior)
    missed += len(exterior - actual_ends)
    extra = sum(not any(lo <= t <= hi for lo, hi in expected_interior) for t in actual_interior)
    extra += len(actual_ends - exterior)
    return missed, extra


def line_grade(ref, wire, scale, *, include_end_cells=True):
    """Both absolute and common minimum-positive-cell relative width gates."""
    if ref["status"] in ("DUPLICATE", "INAPPLICABLE"):
        return {"grade": ref["status"]}
    if ref["status"] not in ("ACCEPT", "CONTACT") or any(g == "OPEN" for _, g in ref["probes"]):
        return {"grade": "REFERENCE_OPEN"}
    roots = list(map(Q, wire["crossings"]))
    brackets = list(map(_bracket, ref["brackets"]))
    valid_brackets = all(0 <= lo <= hi <= 1 for lo, hi in brackets)
    valid_brackets &= all(a[1] <= b[0] for a, b in pairwise(brackets))
    if not valid_brackets:
        raise ValueError("unordered detached analytical crossings")
    widths = [b[0] - a[1] for a, b in pairwise(brackets)]
    if brackets and (include_end_cells or len(brackets) == 1):
        widths.extend((brackets[0][0], 1-brackets[-1][1]))
    width = min((w for w in widths if w > 0), default=Q(1))

    ordered = len(roots) == len(brackets) and all(a < b for a, b in pairwise([Q(0), *roots, Q(1)]))
    errors = [max(abs(r-lo), abs(r-hi)) for r, (lo, hi) in zip(roots, brackets)] if ordered else []
    signed = [r - (lo+hi)/2 for r, (lo, hi) in zip(roots, brackets)] if ordered else []
    error = max(errors, default=Q(0))
    length_delta = vec.subtract(*map(vec.vector, (ref["finish"], ref["start"])))
    length2 = vec.dot(length_delta, length_delta)
    absolute_pass = ordered and error**2 * length2 <= (Q(scale)/4000)**2
    local_pass = ordered and 10*error <= width

    missed, extra = _contact_check(ref, wire)
    contact_parameters = [*_known_contacts(ref), *[(Q(t), Q(t)) for t in ref["endpoint_contacts"]]]
    required_probes = {Q(t): g for t, g in ref["probes"]
                       if not any(lo <= Q(t) <= hi for lo, hi in contact_parameters)}
    observed_probes = {Q(t): g for t, g in wire["samples"]}
    probes_match = all(observed_probes.get(t) == grade for t, grade in required_probes.items())
    known_mismatch = any(observed_probes.get(t) in CELLS and observed_probes[t] != grade
                         for t, grade in required_probes.items())
    untested_probes = any(observed_probes.get(t) not in CELLS for t in required_probes)
    ambiguous_wire = bool(wire["coplanar_candidates"] or untested_probes)
    ambiguous_wire |= wire["status"] != "OK"
    if ambiguous_wire and not (known_mismatch or extra or (ordered and not (absolute_pass and local_pass))):
        grade = "WIRE_OPEN"
    elif ordered and absolute_pass and local_pass and probes_match and not missed and not extra and not ambiguous_wire:
        grade = "PASS"
    else:
        grade = "FAIL"
    return {
        "grade": grade, "ordered_crossings_match": ordered, "absolute_pass": absolute_pass,
        "local_pass": local_pass, "probe_match": probes_match, "missed_contacts": missed,
        "extra_contacts": extra, "reference_crossings": len(brackets), "wire_crossings": len(roots),
        "local_width_parameter": str(width), "maximum_error_parameter_upper": str(error) if ordered else None,
        "maximum_error_model_upper_estimate": float(error)*sqrt(float(length2)) if ordered else None,
        "signed_errors_model_estimate": [float(value)*sqrt(float(length2)) for value in signed],
    }


def _known_contacts(ref):
    return tuple(map(_bracket, ref["contacts"]))


def _point_parameters(points, p, q):
    direction = vec.subtract(q, p)
    axis = next(i for i, d in enumerate(direction) if d)
    for point in points:
        coords = tuple(Q(float(v)) for v in point)
        t = (coords[axis]-p[axis]) / direction[axis]
        if 0 <= t <= 1 and vec.segment_point(p, q, t) == coords:
            yield t


def observe_line(index, mesh, reference):
    p, q = map(vec.vector, (reference["start"], reference["finish"]))
    contacts = [*_known_contacts(reference), *[(Q(t), Q(t)) for t in reference["endpoint_contacts"]]]
    params = [Q(t) for t, _ in reference["probes"] if not any(lo <= Q(t) <= hi for lo, hi in contacts)]
    if index is not None:
        result = index.edge(p, q, params)
    else:
        # A wire with no faces occupies no positive-length intervals.
        result = {"crossings": [], "contacts": [], "endpoint_hits": [], "coplanar_candidates": 0,
                  "samples": [[str(t), "NO"] for t in params], "status": "OK"}
    for t in _point_parameters(mesh.points, p, q):
        field = "endpoint_hits" if t in (0, 1) else "contacts"
        result[field] = list(map(str, sorted({t, *map(Q, result[field])})))
    return result


def index_wire(mesh):
    if not len(mesh.faces):
        return None
    if mesh.xyz is None or not len(mesh.xyz):
        raise ValueError("indexed wire lacks vertices")
    return IndexedWire(mesh)


def area_grade(mesh_area, reference, scale):
    expected = reference.get("area_model2") if reference.get("status") == "MEASURED" else None
    if expected is None:
        return {"reference_area_model2": None, "signed_error_model2": None,
                "absolute_error_model2": None, "relative_error": None}
    if not all(isfinite(value) and value >= 0 for value in (mesh_area, expected)):
        raise ValueError("nonfinite or negative sections cannot be scored")
    signed = mesh_area - expected
    return {"reference_area_model2": expected, "signed_error_model2": signed, "absolute_error_model2": abs(signed),
            "relative_error": abs(signed)/max(expected, 1e-8*float(scale)**2)}


def observe_plane(mesh, plane, reference, scale):
    segments, loops, opens, contacts, coincident = section(mesh, plane)
    measured = section_area(segments, plane.normal)
    return {
        "observed_area_model2": measured, **area_grade(measured, reference, scale),
        "segments": len(segments), "loops": loops, "open_chains": opens, "contacts": contacts,
        "coincident_strata": coincident, "closure": "OPEN" if opens else "CLOSED-OR-EMPTY",
    }


def axial_estimate(physical, plane):
    if plane.normal != (0, 0, 1):
        raise ValueError("polar challenge reference must be an axial plane")
    expected = typical_area(typical_reference(physical), float(plane.offset))
    return {"status": "MEASURED", "area_model2": expected, "scope": "axial analytical polar quadrature"}


def independent_area(physical, plane):
    """Re-integrate the section lengths and keep its numerical error estimate."""
    return section_areas.integrated_area(physical, plane)


def area_summary(rows):
    errors = sorted(r["relative_error"] for r in rows if r["relative_error"] is not None)
    maximum = errors[-1] if errors else None
    p95 = errors[ceil(.95 * len(errors))-1] if errors else None
    return {"compared": len(errors), "maximum_relative": maximum, "p95_nearest_rank": p95,
            "within_historical_limits": bool(errors and maximum <= .02 and p95 <= .005)}
