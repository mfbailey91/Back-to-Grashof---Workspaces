"""Stage the two scoped research results and reopen their actual payloads."""
from fractions import Fraction as Q

from ..uru_02f5d.reconstruct.topology import Mesh, audit
from ..uru_02f5e.registry import physical_id
from ..uru_02f5e.typical_verify import read_point
from ..uru_02g_atlas.mesh_checks import vertex_links
from ..uru_02g2 import records, triangles
from ..uru_02g2.sections import assets, typical
from ..uru_02g2.surface_checks import audit_layer
from . import review


def baseline_produce(directory, context, upstream):
    records.write(directory / "baseline.json", review.reopen_baseline(context.review))


def baseline_read(directory, context, upstream):
    result = review.reopen_baseline(context.review)
    require_record(directory / "baseline.json", result)
    return records.result("BASE", [
        records.claim("reproduce-02g2", "ACCEPT", "both wire misses and the topology hold reproduced",
                      proof=("baseline.json",))
    ], {"mesh_edges": 118, "missed_edges_per_format": 2, "held_topology_profiles": 21})


def require_record(path, value):
    if path.read_bytes() != records.encoded(value):
        raise ValueError(f"independent reopening differs: {path.name}")


def contacts(physical):
    """Check the analytic equality and its two adjacent sides at both reflected rear caps."""
    a, b, c = map(Q, physical["abc"])
    rows = []
    for scale in (Q(1, 1000), Q(1), Q(1000)):
        scaled = {**physical, "abc": [str(x * scale) for x in (a, b, c)]}
        chart = typical.bind(scaled)
        delta = b / 1200000
        for sign in (-1, 1):
            for offset, expected in ((Q(0), "YES"), (delta, "YES"), (-delta, "NO")):
                tip = [str(scale*x) for x in (-(b-c)+offset, 0, sign*a)]
                grade = read_point(scaled, tip)
                if grade[:2] != ("YES", expected) or typical.classify(chart, tip) != expected:
                    raise ValueError("closed rear contact or rescaled nearby physical control failed")
                rows.append({"scale": str(scale), "tip": tip, "reach": grade[0], "full": grade[1],
                             "stratum": "closed-contact" if offset == 0 else "side-control"})
    return rows


def level_descriptor(level, faces):
    key = f"{review.CASE}-{review.LAYER}-L{level}"
    return {"level": level, "key": key, "mesh": f"assets/{key}.js",
            "obj": f"assets/{key}.obj", "triangles": faces}


def wire_quality(mesh):
    actual = Mesh(mesh.xyz, mesh.faces, mesh.points)
    metrics = audit(actual)
    links = vertex_links(actual)
    return {"mesh": metrics, "nonmanifold_vertex_links": len(links),
            "volume_model3": triangles.material_volume(mesh)}


def ordered_edge_scores(profile, edges, opened):
    from . import rear_seam

    chart = typical.bind(profile)
    results = []
    for edge in edges:
        probes = edge["probes"]
        start, end = probes[0]["tip"], probes[-1]["tip"]
        checked = rear_seam.check_edge(profile, start, end, (row["t"] for row in probes), opened)
        sphere = checked["physical_rear_interval"]
        chart_events = typical.edge(chart, triangles.vector(start), triangles.vector(end), profile)["events"]
        if (sphere is None or sphere["kind"] != "TWO_CROSSINGS" or len(chart_events) != 2
                or any(event["kind"] != "isolated" or not event["closed"] or event["event"] != "middle-rear"
                       for event in chart_events)):
            raise ValueError("two ordered physical middle-rear events were not isolated")
        for exact, event in zip(sphere["roots"], chart_events, strict=True):
            alo, ahi = map(Q, exact)
            blo, bhi = map(Q, event["range"])
            if max(alo, blo) > min(ahi, bhi):
                raise ValueError("independent physical event brackets disagree")
        results.append({"edge": edge["edge_id"], "chart_events": chart_events, **checked})
    return results


def singleton_contacts(profile, opened):
    from . import rear_seam

    a, b, c = map(Q, profile["abc"])
    checks = []
    for sign in (-1, 1):
        tip = (-(b-c), Q(0), sign*a)
        start = (tip[0], tip[1], tip[2]-c/2)
        end = (tip[0], tip[1], tip[2]+c/2)
        score = rear_seam.check_edge(profile, start, end, (0, Q(1, 2), 1), opened)
        proof = score["physical_rear_interval"]
        if (proof is None or proof["kind"] != "CONTACT" or proof["dimension"] != 0
                or proof["roots"] != [["1/2", "1/2"]]
                or [row["full"] for row in score["physical_probes"]] != ["NO", "YES", "NO"]):
            raise ValueError("the independent physical reader lost the exact singleton contact")
        checks.append(score)
    return checks


def seam_study(directory, context, *, create):
    from . import rear_seam

    profile = context.review.physical
    edges = review.adverse_edges(context.review)
    levels = []
    for number in (1, 2, 3):
        if create:
            mesh = rear_seam.build(profile, number)
            descriptor = assets.candidate(directory, review.CASE, review.LAYER, number, mesh)
        else:
            item = next(row["descriptor"] for row in records.read(directory / "seam.json")["levels"]
                        if row["descriptor"]["level"] == number)
            descriptor = level_descriptor(number, item["triangles"])
        paths = {"JS": records.member(directory, descriptor["mesh"]),
                 "OBJ": records.member(directory, descriptor["obj"])}
        opened = rear_seam.open_wires(paths["JS"], paths["OBJ"], descriptor["key"])
        if len(opened["JS"].faces) != descriptor["triangles"]:
            raise ValueError("candidate triangle count differs from its descriptor")
        measured = ordered_edge_scores(profile, edges, opened)
        levels.append({"descriptor": descriptor, "edges": measured, "quality": wire_quality(opened["JS"])})
    dimensions = {}
    for fmt in ("JS", "OBJ"):
        rows = [[edge["wire"][fmt]["endpoint_check"]["maximum_error_upper"]
                 for edge in level["edges"]] for level in levels]
        if all(value is not None for row in rows for value in row):
            dimensions[fmt] = [float(max(map(Q, row))) for row in rows]
    practice = audit_layer(review.CASE, review.LAYER, profile, paths["JS"], paths["OBJ"], descriptor["key"])
    registered = review.mesh_screen(context.review, paths, descriptor["key"])
    return {"schema": "uru.02g3.rear-seam-review.v1", "physical_id": physical_id(profile), "task": "full-pointing",
            "levels": levels, "contact_and_unit_controls": contacts(profile),
            "rear_singletons": singleton_contacts(profile, opened),
            "endpoint_convergence_model": dimensions, "registered": registered, "additional_cuts": practice}


def seam_produce(directory, context, upstream):
    result = seam_study(directory, context, create=True)
    records.write(directory / "seam.json", result)


def seam_read(directory, context, upstream):
    result = seam_study(directory, context, create=False)
    require_record(directory / "seam.json", result)
    finite = result["registered"]["results"]
    fine = result["levels"][-1]
    valid = all(row["probe_match"] and row["endpoint_check"]["pass"] and row["status"] == "OK"
                and not row["contacts"] and not row["endpoint_hits"]
                for edge in fine["edges"] for row in edge["wire"].values())
    convergence = result["endpoint_convergence_model"]
    improves = len(convergence) == 2 and all(a > b > c for a, b, c in convergence.values())
    topology = fine["quality"]["mesh"]
    shells = topology["components"]
    shape_ok = (len(shells) == 1 and shells[0]["euler"] == 2 and shells[0]["winding"] == "outward"
                and not any(shells[0][name] for name in ("boundary_edges", "nonmanifold_edges",
                                                        "inconsistent_edges", "degenerate_faces"))
                and not fine["quality"]["nonmanifold_vertex_links"])
    qualifies = valid and improves and shape_ok and all(
        not row["fail"] and not row["open"] and not row["extra_crossings"] for row in finite.values()
    )
    return records.result("SEAM", [
        records.claim("registered-rear-seam-regression", "ACCEPT" if qualifies else "PARTIAL",
                      "both disputed wire intervals and registered probes, with three measured levels",
                      physical=result["physical_id"], proof=("seam.json",)),
        records.claim("whole-arm02-typical90-full-pointing-solid", "PARTIAL",
                      "finite reconstruction with exact singleton and whole-surface qualification holds",
                      physical=result["physical_id"], proof=("seam.json",))
    ], {"formats": finite, "local_endpoint_convergence": convergence,
        "additional_cuts_per_format": result["additional_cuts"]["planes_per_format"],
        "local_mesh_regression": "ACCEPT" if qualifies else "PARTIAL"})


def topology_produce(directory, context, upstream):
    from . import topology

    records.write(directory / "certificate.json", topology.propose())


def topology_read(directory, context, upstream):
    from . import topology

    verified = topology.reopen(records.read(directory / "certificate.json"))
    old = context.review.pins["D07"]["science"]["work"]
    proven = (verified.get("components") == 2 and verified.get("scope") == "whole-profile"
              and verified.get("profile") == review.PROFILE)
    return records.result("TOPOLOGY", [
        records.claim("continuous-full-pointing-components", "ACCEPT" if proven else "PARTIAL",
                      "independently replayed continuous proof for the calibrated stop profile",
                      physical=verified["physical_id"], proof=("certificate.json",), detail=verified)
    ], {"profiles_checked_previously": old["denominator"], "newly_verified": int(proven),
        "verified": old["topology"]["ACCEPT"] + int(proven),
        "held": old["topology"]["PARTIAL"] - int(proven)})
