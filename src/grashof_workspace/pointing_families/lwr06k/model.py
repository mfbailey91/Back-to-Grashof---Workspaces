"""Admitted static KUKA LWR geometry from Zacharias B.2 and B.5."""

from ..uru_02g2 import records

SCHEMA = "pointing.06k0.kuka-lwr.source.v1"
LENGTHS_MM = (400, 390)
NOMINAL_TOOL_MM = 118
TOOL_OFFSETS_MM = (0, 40, 60, 61, NOMINAL_TOOL_MM)
TWISTS_DEG = (0, 90, -90, -90, 90, 90, -90)
AXIAL_MM = (0, 0, LENGTHS_MM[0], 0, LENGTHS_MM[1], 0, 0)
STOPS_DEG = ((-170, 170), (-120, 120), (-170, 170), (-120, 120),
             (-170, 170), (-130, 130), (-170, 170))
PAPER = "https://mediatum.ub.tum.de/doc/1004822/1004822.pdf"
PAPER_SHA256 = "43dbd9334f6e321680a9a9ccb86a6893234861e1881c925b7947f682fc1417ee"


def physical_card():
    rows = [{"joint":f"J{i}", "source_row":i-1, "local_line":"z", "sense":"right-hand",
             "alpha_deg":alpha, "a_mm":0, "d_mm":d, "theta_offset_deg":0, "stops_deg":list(stops)}
            for i,(alpha,d,stops) in enumerate(zip(TWISTS_DEG,AXIAL_MM,STOPS_DEG,strict=True),1)]
    return {
        "schema":SCHEMA,"source_model":"KUKA LWR geometry in Zacharias, section 4.3",
        "frame":"shoulder origin, base frame equals first link at home","length_unit":"mm","angle_unit":"degree",
        "joint_order":"J1 through J7, all revolute","home_deg":[0]*7,
        "convention":"Craig modified DH: Rx(alpha) Tx(a) Rz(q+theta_offset) Tz(d)",
        "joints":rows,"travel":"independent closed physical intervals before trigonometric evaluation",
        "tool":{"nominal_mm":NOMINAL_TOOL_MM,"direction":[0,0,1],"roll_zero":"terminal frame without offset twist"},
        "virtual_tools_mm":list(TOOL_OFFSETS_MM),
        "symbolic_tool_event":"critical C* to be derived in 06K.2",
        "base_to_shoulder":{"rotation":[[1,0,0],[0,1,0],[0,0,1]],"translation_mm":[0,0,0]},
        "task":"static tip and unit tool axis","collision_policy":"rigid ideal geometry, no collision constraints",
        "primary_source":{"url":PAPER,"sha256":PAPER_SHA256,"table":"B.2, printed p. 130",
                          "axis_drawing":"B.2, printed p. 131","tool_equation":"B.5, printed p. 133",
                          "interpretation":"The angle-sized column gives alpha. The zero column gives transverse a."},
    }


def physical_id():
    return records.digest(physical_card())


def admitted_tool(offset):
    """Bind exact offset identity independently from any point or heading request."""
    if type(offset) is not int or offset not in TOOL_OFFSETS_MM:
        raise ValueError("unregistered numeric tool offset")
    return records.sealed({"physical_id":physical_id(),"tool_offset_mm":offset,"point_axis":[0,0,1]})
