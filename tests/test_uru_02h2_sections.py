"""Independent B-rep carrier intersections, with no triangle inputs."""
from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import primitives, sections


def spans(packet):
    events = packet["events"]
    return [(events[a]["parameter"], events[b]["parameter"])
            for a, b in ((row["start"], row["finish"]) for row in packet["intervals"])]


def test_sphere_tangency_preserves_a_singleton():
    graph = primitives.build("sphere", radius="1")
    record = sections.line(graph, (-2, 1, 0), (2, 1, 0))
    assert record["status"] == "ACCEPT"
    assert record["intervals"] == []
    contact, = (record["events"][i] for i in record["contacts"])
    assert (contact["parameter"], contact["left"], contact["point"], contact["right"]) == (
        ["1/2", "1/2"], "NO", "YES", "NO",
    )
    assert sections.reopen(graph, record) == record


def test_torus_two_disjoint_intervals_and_horizontal_contact_circle():
    graph = primitives.build("ring-torus", major_radius="2", minor_radius="1")
    record = sections.line(graph, (-4, 0, 0), (4, 0, 0))
    assert spans(record) == [(["1/8", "1/8"], ["3/8", "3/8"]),
                             (["5/8", "5/8"], ["7/8", "7/8"])]
    tangent_line = sections.line(graph, (-4, 0, 1), (4, 0, 1))
    assert tangent_line["status"] == "ACCEPT" and tangent_line["intervals"] == []
    assert [tangent_line["events"][j]["parameter"] for j in tangent_line["contacts"]] == [
        ["1/4", "1/4"], ["3/4", "3/4"],
    ]
    flat = sections.plane(graph, (0, 0, 1), 1)
    assert (flat["status"], flat["dimension"], flat["arrangement"]["kind"]) == (
        "ACCEPT", 1, "circle",
    )
    assert sections.reopen(graph, flat) == flat


def test_clipped_sphere_coincident_face_and_resealed_mutations():
    graph = primitives.build("clipped-sphere", radius="1", height="0")
    record = sections.line(graph, (-2, 0, 0), (2, 0, 0))
    assert record["status"] == "ACCEPT"
    assert record["coincident_carriers"] == ["clip"]
    assert spans(record) == [(["1/4", "1/4"], ["3/4", "3/4"])]
    forward = sections.line(graph, (-2, 0, 0), (0, 0, 0))
    backward = sections.line(graph, (0, 0, 0), (-2, 0, 0))
    assert backward["events"][0]["left"] == "OUTSIDE_REQUEST"
    assert forward["events"][-1]["right"] == "OUTSIDE_REQUEST"
    for change in ("events", "coincident_carriers", "status"):
        raw = deepcopy(records.unseal(record))
        raw[change] = [] if change != "status" else "PARTIAL"
        with pytest.raises(ValueError):
            sections.reopen(graph, records.sealed(raw))


def arm02_graph():
    from grashof_workspace.pointing_families.uru_02h.brep import arm02

    physical = arm02.physical_card()
    return arm02.build(physical)


def test_arm_rear_tangent_plus_later_interval_and_reversal():
    graph = arm02_graph()
    p, q = ("-1", "0", "8/5"), ("-1", "3/10", "8/5")
    packet = sections.line(graph,p,q)
    reflected = sections.line(graph,q,p)
    assert packet["status"] == reflected["status"] == "ACCEPT"
    contact, = (packet["events"][i] for i in packet["contacts"])
    assert contact["parameter"] == ["0","0"] and contact["supports"] == ["rear-p"]
    assert packet["events"][packet["intervals"][0]["start"]]["supports"] == ["middle-p-p"]
    assert reflected["events"][reflected["contacts"][0]]["parameter"] == ["1","1"]
    assert reflected["events"][-1]["right"] == sections.OUTSIDE
    assert sections.reopen(graph,packet) == packet


def test_arm_exact_poles_and_planes_preserve_graph_identity():
    graph = arm02_graph()
    cut = sections.line(graph,(0,0,"13/5"),(0,0,3))
    point, = (cut["events"][i] for i in cut["contacts"])
    assert point["graph_vertices"] == ["pole-p"]
    assert point["supports"] == ["middle-p-n","middle-p-p","outer","rear-p"]
    for z, sign in (("13/5", "p"), ("-13/5", "n")):
        for begin,end in (((-1,0,z),(1,0,z)), ((0,-1,z),(0,1,z))):
            tangent = sections.line(graph,begin,end)
            event, = (tangent["events"][i] for i in tangent["contacts"])
            assert tangent["status"] == "ACCEPT" and event["parameter"] == ["1/2","1/2"]
            assert event["graph_vertices"] == [f"pole-{sign}"]
    axial = sections.line(graph,(0,0,2),(0,0,3))
    assert axial["status"] == "ACCEPT" and spans(axial) == [(["0","0"],["3/5","3/5"])]
    pole = sections.plane(graph,(0,0,-1),"13/5")
    assert pole["arrangement"]["graph_vertices"] == ["pole-n"]
    assert sections.plane(graph,(0,1,0),0)["arrangement"]["kind"] == "signed-meridian-disks-and-shell"
    assert sections.plane(graph,(0,0,3),"24/5")["arrangement"]["kind"] == "radial-angular"
    oblique = sections.plane(graph,(1,0,1),1)
    assert oblique["status"] == "PARTIAL" and oblique["unresolved"]
    bad = deepcopy(graph)
    bad["faces"][0]["loops"][0][0]["direction"] *= -1
    with pytest.raises(ValueError):
        sections.plane(bad,(0,0,1),"8/5")
    # A newly sealed result for the substituted graph is still rejected.
    altered = {**records.unseal(pole),"boundary_sha256":records.digest(bad)}
    with pytest.raises(ValueError):
        sections.reopen(bad,records.sealed(altered))


def test_arm_rational_near_tangent_proof_and_deliberate_budget_hold():
    graph = arm02_graph()
    x = ("-13877089699048497601749368597672034253651923351327091620170616129629829059"
         "/14134776518227074636666380005943348126619871175004951664972849610340958208")
    p,q = (x,"0","8/5"),(x,"3/10","8/5")
    packet = sections.line(graph,p,q)
    assert packet["status"] == "ACCEPT"
    assert spans(packet) == [(["0","0"],["1","1"])]
    held = sections.line(graph,p,q,root_budget=0)
    assert held["status"] == "PARTIAL" and held["unresolved"] == [["0","1"]]


def test_primitive_plane_tangent_disk_and_oblique_torus_scope():
    shell = primitives.build("shell",outer_radius="2",inner_radius="1")
    tangent = sections.plane(shell,(0,0,2),2)
    assert tangent["arrangement"]["internal_contacts"] == [
        {"xyz":["0","0","1"],"dimension":0,"support":"inner"},
    ]
    cap = primitives.build("clipped-sphere",radius="1",height="0")
    section = sections.plane(cap,(1,0,1),0)
    assert section["arrangement"]["kind"] == "clipped-disk"
    assert section["arrangement"]["chord"]["parameter_squared"] == "1"
    torus = primitives.build("ring-torus",major_radius="2",minor_radius="1")
    assert sections.plane(torus,(1,0,0),0)["arrangement"]["kind"] == "two-meridian-disks"
    assert sections.plane(torus,(1,0,1),0)["status"] == "PARTIAL"


def test_clipped_sphere_shared_rim_owns_coincident_and_transverse_contacts():
    graph = primitives.build("clipped-sphere",radius="5",height="3")
    tangent = sections.line(graph,(4,-6,3),(4,6,3))
    event, = [tangent["events"][i] for i in tangent["contacts"]]
    assert tangent["intervals"] == [] and tangent["coincident_carriers"] == ["clip"]
    assert event["parameter"] == ["1/2","1/2"]
    assert event["supports"] == ["clip","sphere"] and event["graph_edges"] == ["trim-circle"]
    p,q = (3,0,2),(5,0,4)
    for begin,end in ((p,q),(q,p)):
        transverse = sections.line(graph,begin,end)
        event, = [e for e in transverse["events"] if e.get("graph_edges")]
        assert event["parameter"] == ["1/2","1/2"] and event["supports"] == ["clip","sphere"]
