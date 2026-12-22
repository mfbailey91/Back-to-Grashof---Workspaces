"""Canonical transport for the two independent fixed-tip implementations."""
from __future__ import annotations

SCHEMA="uru.02f5b.fixed-tip.v1"
DOMAIN_SCHEMA="uru.02f5b.fixed-domain.v1"
METHOD="coupled-shoulder-wrist"


def _geometry(q,lengths,band,scale):
    return {"ordered_total_two":list(map(str,lengths)),
            "physical_scale":str(scale),"elbow_band":list(map(str,band)),
            "profile_id":q.physical_profile.key,"angle_units":"degrees",
            "position_units":"model","arithmetic":"directed-rational-64-v1"}


def point_body(q,lengths,band,scale,side,r2,h2):
    return {**_geometry(q,lengths,band,scale),
            "schema":SCHEMA,"revision":"02F5B.1","scope":"point","status":"YES","strict_status":"YES",
            "method":METHOD,"physical_id":q.identity,
            "missing_ray":None,"missing_direction":None,
            "reason":"A coupled shoulder and wrist proof covers the entire sphere at this tip.",
            "proof":{"yaw_sheet":side,"tip_squared_radius":str(r2),
                     "tip_squared_horizontal_radius":str(h2),
                     "shoulder_sign_guard":"r+a>b+c" if side==1 else "|b-c|>|r-a|",
                     "paired_elbows":[-1,1],"paired_wrist_forms":[-1,1],
                     "wrist_endpoint_orientation":["near-parallel","far-antiparallel"],
                     "wrist_average_bound":"monotone" if lengths[1]>=lengths[0] else "concave",
                     "endpoint_policy":"closed-calibrated-stops-including-wrist-poles"}}


def domain_body(q,lengths,band,scale):
    return {**_geometry(q,lengths,band,scale),
            "schema":DOMAIN_SCHEMA,"revision":"02F5B.1","scope":"whole-physical-workspace",
            "status":"EQUIVALENT","method":METHOD,
            "regions":{"operator":"intersection","radial_closed_ball":"norm(p)^2 <= H^2",
                       "signed_offset_yaw":"abs(x)*sin(13°)-abs(y)*cos(13°) >= c",
                       "dimensions":"total-two model units"},
            "symbols":{"M":"sqrt(a^2+b^2+2*a*b*cos(elbow_lower))","H":"M-c",
                       "h0":"c/sin(13°)","Z":"sqrt(H^2-h0^2)"},
            "proof":{"sheets":[-1,1],"paired_elbows":[-1,1],"paired_wrist_forms":[-1,1],
                     "inner_shell":"strict-over-entire-region",
                     "reference_necessity":"yaw-offset-and-outer-shell",
                     "contacts":[{"kind":kind,"sheet":side,"tip":tip,"closed_constraints":active}
                                 for side in (-1,1) for kind,tip,active in (
                        ("outer",[f"{side}*H","0","0"],["outer"]),
                        ("yaw",[f"{side}*h0","0","0"],["yaw"]),
                        ("simultaneous",[f"{side}*h0","0","Z"],["outer","yaw"]))]}}

