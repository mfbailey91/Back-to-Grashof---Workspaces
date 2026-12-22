"""Account for every saved 01C physical alternative through both 01D charts."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

from grashof_workspace.pointing_families.uru_ideal_atlas.arm import primary_lifts
from grashof_workspace.pointing_families.uru_ideal_atlas.atlas import angle_image
from grashof_workspace.pointing_families.uru_ideal_atlas.model import (
    Angles,
    Lift,
    Query,
    WristContact,
    validate_lift,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.rounded_coordinates import (
    primary_rounded_status,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist import (
    lift_wrist,
    wrist_lifts,
    wrist_lifts_from_contact,
    wrist_rounded_status,
)

COORDINATE_THRESHOLD = 1e-9


def angular_error(a: Angles, b: Angles) -> float:
    return max(abs(math.remainder(x-y,math.tau)) for x,y in zip(a,b,strict=True))


def family_member(query: Query, wanted: Angles, candidate: Lift,
                  *, primary: bool) -> Lift | None:
    # At a primary-chart free shoulder, the wrist angles may compensate.
    # The caller already passes that shoulder explicitly to the chart.
    allowed = set(candidate.free) - ({2} if primary else set())
    if not allowed:
        return None
    member = replace(candidate, angles=tuple(wanted[i] if i+1 in allowed else a
                 for i,a in enumerate(candidate.angles)))  # type: ignore[arg-type]
    if angular_error(member.angles,wanted) > COORDINATE_THRESHOLD:
        return None
    return member if validate_lift(query,member) is not None else None


def primary(query: Query, angles: Angles) -> tuple[Lift, ...]:
    u, s, e, w, v = angles
    return primary_lifts(query,u,e,shoulder=s,wrist_yaw=w,wrist_pitch=v)


def origin_source(query: Query, wanted: Angles, *, is_primary: bool) -> tuple[Lift, ...]:
    """Use the exact coincident-ground event, separately from literal rendered input."""
    if query.rho2_exact:
        return ()
    if is_primary:
        return tuple(p for lo,_ in angle_image(query,3).arcs
                     for p in primary(query,(*wanted[:2],lo,*wanted[3:])))
    if not query.c:
        return wrist_lifts(query,wanted[3],wanted[4])
    return tuple(p for lo,_ in angle_image(query,5).arcs for p in lift_wrist(query,5,lo))


def legacy_free_contact(query: Query, angles: Angles, *, is_primary: bool) -> tuple[Lift, ...]:
    """Recover only an exact free event near a known rounded source pose."""
    def cardinal(angle: float) -> float:
        event = math.pi/2 * round(angle/(math.pi/2))
        return event if abs(angle-event) <= 8*math.ulp(max(1.,abs(angle))) else angle

    u, s, e, w, v = angles
    if is_primary:
        contact = cardinal(e)
        if contact == e:
            return ()
        return tuple(p for p in primary(query,(u,s,contact,w,v)) if 2 in p.free)
    yaw, pitch = cardinal(w), cardinal(v)
    if yaw == w and pitch == v:
        return ()
    return tuple(p for p in wrist_lifts(query,yaw,pitch)
                 if p.wrist_contact is not None and set(p.free).intersection({2,3,4}))


def matching(query: Query, angles: Angles, candidates: tuple[Lift, ...],
             *, is_primary: bool) -> tuple[str,Lift] | None:
    for candidate in candidates:
        if validate_lift(query,candidate) is None:
            raise ValueError("an inverse chart returned a pose that does not pin the target")
        if angular_error(candidate.angles,angles) <= COORDINATE_THRESHOLD:
            return "same_pose",candidate
        member = family_member(query,angles,candidate,primary=is_primary)
        if member is not None:
            return "equivalent_free_family",member
    return None


def replay_chart(query: Query, angles: Angles, raw: tuple[Lift, ...], *, is_primary: bool,
                 contact: WristContact | None) -> dict[str, Any]:
    match = matching(query,angles,raw,is_primary=is_primary)
    nearest = min((angular_error(candidate.angles,angles) for candidate in raw),default=None)
    if match is not None:
        status,candidate = match
        return {"status":status,"branch":candidate.branch,"free":candidate.free,
                "raw_candidates":len(raw),"raw_nearest_rad":nearest}
    literal = (primary_rounded_status(query,angles[0],angles[2]) if is_primary else
               wrist_rounded_status(query,angles[3],angles[4]))
    candidates = (origin_source(query,angles,is_primary=is_primary) +
                  legacy_free_contact(query,angles,is_primary=is_primary))
    if contact is not None and not is_primary:
        candidates += wrist_lifts_from_contact(query,angles[3],angles[4],contact)
    recovered = matching(query,angles,candidates,is_primary=is_primary)
    status = "excluded_rounded_input" if literal is False else (
        "equivalent_free_family" if recovered is not None else "unresolved")
    output: dict[str, Any] = {
        "status":status,"raw_candidates":len(raw),"raw_nearest_rad":nearest,
        "literal_feasibility":literal,
    }
    if recovered is not None:
        mode, candidate = recovered
        output["source_recovery"] = {"kind":mode,"angles":candidate.angles,
                                     "branch":candidate.branch,"free":candidate.free}
    if literal is False:
        output["literal_proof"] = "exact chart predicates with directed rational trig bounds"
    return output


def query_for(record: dict[str, Any]) -> Query:
    known = record["target_semantics"]
    lengths = tuple(record["exact_lengths"])
    if known["kind"] == "decimal_xyz":
        return Query(lengths,tuple(record["exact_target"]))
    return Query.from_elevation(lengths,known["radius"],known["elevation_deg"],known["azimuth_rad"])


def audit(data: dict[str, Any]) -> tuple[list[dict[str, Any]],dict[str, Any]]:
    summaries = {chart: Counter() for chart in ("primary","wrist")}
    rows = []
    combined: Counter[str] = Counter()
    for record in data["cases"]:
        query = query_for(record)
        assert query.identity == record["query_id"]
        for index, selection in enumerate(record["poses"]):
            for alt_index, alt in enumerate(selection["alternatives"]):
                angles = tuple(alt["angles"])
                contact = WristContact(**alt["wrist_contact"]) if "wrist_contact" in alt else None
                original = Lift(angles,alt["chart"],alt["branch"],tuple(alt["free"]),contact)
                original_error = validate_lift(query,original)
                assert original_error is not None
                identity = hashlib.sha256(json.dumps([
                    query.identity,record["id"],selection["joint"],selection["angle"],alt_index,
                    alt["chart"],alt["branch"],angles,
                ],separators=(",",":")).encode()).hexdigest()
                row = {"pose_id":identity,"case":record["id"],"selection":index,"alternative":alt_index,
                       "angles":angles,"joint":selection["joint"],"driver":selection["angle"],
                       "max_source_error":max(original_error)}
                primary_candidates=primary(query,angles)
                if contact is None:
                    # Older exports may omit this source event. Recover it
                    # through the generating primary chart before trying to
                    # reconstruct the equivalent signed wrist family.
                    generator=matching(query,angles,primary_candidates,is_primary=True)
                    if generator is not None:
                        contact=generator[1].wrist_contact
                sides = (("primary",primary_candidates,True),
                         ("wrist",wrist_lifts(query,*angles[3:]),False))
                for name, candidates, is_primary in sides:
                    finding = replay_chart(query,angles,candidates,is_primary=is_primary,contact=contact)
                    row[name] = finding
                    summaries[name][finding["status"]] += 1
                    summaries[name]["no_raw_pose"] += int(not candidates)
                    summaries[name]["recovered_source"] += int("source_recovery" in finding)
                selected = all(
                    row[name]["status"] in {"same_pose","equivalent_free_family"} or
                    "source_recovery" in row[name]
                    for name,_,_ in sides
                )
                row["selection_identity"] = "VERIFIED" if selected else "OPEN"
                combined["selected_identity_open"] += int(not selected)
                raw_absent = sum(not candidates for _,candidates,_ in sides)
                combined["no_raw_either"] += int(raw_absent > 0)
                combined["no_raw_both"] += int(raw_absent == 2)
                rows.append(row)
    return rows, {"total":len(rows), "charts":summaries, **combined}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("data",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    data = args.data.read_bytes()
    rows, summary = audit(json.loads(data))
    report = {"input_sha256":hashlib.sha256(data).hexdigest(),"summary":summary,
              "coordinate_threshold_rad":COORDINATE_THRESHOLD,"rows":rows}
    args.output.write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    main()
