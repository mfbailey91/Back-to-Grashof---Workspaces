"""Matched numerical sections with explicit reference provenance."""
from fractions import Fraction as Q
from math import ceil

from ..uru_02f5e.registry import physical_id
from ..uru_02g2 import records
from ..uru_02g2.sections.wire import Plane, request
from ..uru_02g2.surface_checks import section, section_area, typical_area, typical_reference
from .section_areas import integrated_area


def reference_rows(brief, units):
    physicals = {case:physical for _,case,physical,_ in units}
    historical = records.read(brief/"inputs"/"paired_planes.json")
    if (len(historical) != 96 or sum(row["historical_reference_present"] for row in historical) != 60
            or len({row["historical_request"] for row in historical}) != 96):
        raise ValueError("paired historical section roster changed")
    rows = {case:[] for case in physicals}
    for row in historical:
        case = row["case"]
        physical = physicals[case]
        plane = Plane.create(row["plane"]["normal"],row["plane"]["offset"])
        if row["plane"] != plane.wire() or row["physical_id"] != physical_id(physical):
            raise ValueError("historical section is detached from its physical request")
        if row["historical_reference_present"]:
            expected = typical_area(typical_reference(physical),float(plane.offset))
            reference = {"status":"MEASURED","scope":"inherited analytical axial polar quadrature",
                         "area_model2":expected}
            if plane.offset == Q(-1799547,1000003) and case == "01-typical90":
                reference["independent_slice_length_check"] = integrated_area(physical,plane)
        else:
            reference = {"status":"UNSCORED","scope":"no prior area reference"}
        rows[case].append({**row,"reference":reference})
    for case,physical in physicals.items():
        scale = sum(map(Q,physical["abc"]))
        plane = Plane.create((1,-2,12),scale)
        rows[case].append({"case":case,"domain":[[str(-scale)]*3,[str(scale)]*3],"frame":"shoulder XYZ",
                           "physical_id":physical_id(physical),"layer":"FL","plane":plane.wire(),
                           "stratum":"independent-oblique","historical_request":None,
                           "historical_reference_present":False,"reference":integrated_area(physical,plane)})
    return rows


def measure(physical, case, rows, mesh, digest):
    scale = float(sum(map(Q,physical["abc"])))
    values = []
    for row in rows:
        plane = Plane.create(row["plane"]["normal"],row["plane"]["offset"])
        identity = request(case,physical,"FL",plane,row["domain"],digest,"uru.02g5.paired-surface-plane.v1")
        segments,loops,opens,contacts,coincident = section(mesh,plane)
        area = section_area(segments,plane.normal)
        reference = row["reference"]
        expected = reference.get("area_model2") if reference["status"] == "MEASURED" else None
        values.append({"request":identity,"historical_request":row["historical_request"],"stratum":row["stratum"],
                       "segments":len(segments),"loops":loops,"open_ends":opens,"contacts":contacts,
                       "coincident_strata":coincident,"mesh_area_model2":area,"reference":reference,
                       "relative_error": None if expected is None else abs(area-expected)/max(expected,1e-8*scale*scale)})
    historical = sorted(v["relative_error"] for v in values if v["historical_request"] and v["relative_error"] is not None)
    p95 = historical[ceil(.95*len(historical))-1] if historical else None
    maximum = historical[-1] if historical else None
    return {"historical_compared":len(historical),"prior_p95_nearest_rank":p95,"prior_maximum":maximum,
            "prior_area_pass":bool(historical and maximum<=.02 and p95<=.005),"observations":values}
