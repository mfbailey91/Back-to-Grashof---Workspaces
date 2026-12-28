"""Two four-component proofs and their checked 02G.3 topology overlay."""
from collections import Counter
from fractions import Fraction as Q
from io import StringIO
import csv
import json

from ..uru_02f._predicate_math import root
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5g import disk_cover
from ..uru_02f5g.scope import ARMS, admits, profile
from ..uru_02g2 import records, topology_math, topology_reader
from . import coupled_bounds as bounds

SCHEMA = "uru.02g4.coupled-components.v1"
PREVIOUS_STAGE = "f2107807fde52fe326f216f2f30d009b4c6ed833abaa68500af1db856d275e30"
INTEGRATION_LEDGER = "b1cda30acbadf58b9e461a4b5443305c37dcb73f950fdbe3003d5f001bba6aae"
SCOPE = {"06": (170, 165, 150), "10": (170, 150, 165)}
BANDS = ("positive", "negative-central", "negative-upper", "negative-lower")
REACH_RAY = [-1, 0, 0]
N = bounds.N


def target(arm):
    if arm not in SCOPE:
        raise ValueError("outside the two checked mixed profiles")
    return admits(profile(ARMS[arm], SCOPE[arm]))


def title(arm):
    return "G-" + arm + "-" + "-".join(map(str, SCOPE[arm]))


def open_shoulder(model):
    return admits(profile(model.lengths, (180, *model.half_ranges[1:])))


def open_swivel(model):
    S, _, V = model.half_ranges
    return admits(profile(model.lengths, (S, 180, V)))


def witness_tips(arm):
    equator, x, z = ((Q(7, 5), Q(9, 10), Q(43, 40)) if arm == "06"
                      else (Q(6, 5), Q(6, 25), Q(27, 20)))
    return ((equator, 0, 0), (-equator, 0, 0), (-x, 0, z), (-x, 0, -z))


def blocked_requests(arm):
    """Choose exact nearby probes from the physical center of each open strip."""
    model = target(arm)
    s = Q(5, 4) if arm == "06" else Q(1)
    _, _, c = model.lengths
    cg, sg, fore, normal = bounds.coordinates(model, N(s))
    dx = -fore*cg+normal*sg
    dz = fore*sg+normal*cg
    ticks = 10**9

    def round_mid(value):
        return round((value.lo+value.hi)*ticks/2)

    x = Q(round_mid(-cg.scale(s)+dx.scale(c)), ticks)
    z = Q(round_mid(sg.scale(s)+dz.scale(c)), ticks)
    for sign in (-1, 1):
        yield (x, Q(0), sign*z), [round_mid(dx), 0, sign*round_mid(dz)]


def barrier_height(model, radius_squared):
    """Reconstruct Z*(r) for P=1, T=lateral=0 at the shoulder seam."""
    a, b, c = model.lengths
    K = a*a-b*b
    w = (b*(radius_squared-c*c)-c*K)/(b-c)
    D = root(N(((a+b)**2-w)*(w-(a-b)**2)))
    return D.scale((b*w+c*K)/(2*a*b*w))


def witnesses(arm, model):
    disks = []
    for label, tip in zip(BANDS, witness_tips(arm), strict=True):
        disk = disk_cover.propose(model, tip, **topology_math.DISK_POLICY)
        disks.append({"band": label, "tip": list(map(str, tip)), "request": model.key(tip), "disk": disk})
    widened = open_swivel(model)
    rays = []
    for tip, ray in blocked_requests(arm):
        query = model.query(tip)
        rays.append({"tip": list(map(str, tip)), "request": model.key(tip), "ray": ray,
                     "heading": heading(query, ray), "reachable_heading": heading(query, REACH_RAY),
                     "full_swivel": heading(widened.query(tip), ray)})
    return {"disks": disks, "rays": rays}


def propose(arm):
    model = target(arm)
    guards = bounds.global_checks(model)
    covers = {name: bounds.produce_cover(model, name, box)
              for name, box in bounds.starting_boxes(model).items()}
    topology_reader.require(all(isinstance(cover, str) for cover in covers.values()),
                            f"unresolved mixed profile cells for {title(arm)}: {covers}")
    return records.sealed({
        "schema": SCHEMA, "physical": model.physical, "physical_id": model.identity,
        "task": "full-pointing", "scope": "whole-calibrated-profile",
        "contact_interpretation": "closed-physical-stops-open-obstructions",
        "component_count": 4, "wrist_prerequisite": topology_math.full_shoulder(open_shoulder(model)),
        "global_margins": {key: str(value) for key, value in guards.items()},
        "covers": covers, "witnesses": witnesses(arm, model),
    })


def read_witnesses(arm, model, rows):
    need = topology_reader.require
    need(set(rows)=={"disks", "rays"}, "incomplete component and separator checks")
    lower, upper, yaw = bounds.radius_bounds(model)
    for label, tip, row in zip(BANDS, witness_tips(arm), rows["disks"], strict=True):
        need(set(row)=={"band", "tip", "request", "disk"} and row["band"]==label
             and row["tip"]==list(map(str, tip)) and row["request"]==model.key(tip),
             "detached signed component witness")
        x, y, z = tip
        r2 = x*x+y*y+z*z
        need(y==0 and abs(x)>yaw.hi and lower.hi**2<r2<upper.lo**2,
             "witness misses the strict radial or yaw interior")
        if label == "positive":
            need(x>0 and z==0, "positive witness lies on the wrong sheet")
        elif label == "negative-central":
            need(x<0 and z==0, "equatorial witness lies on the wrong sheet")
        else:
            sign = 1 if label == "negative-upper" else -1
            need(x<0 and sign*z>barrier_height(model, r2).hi, "polar witness does not clear the separator")
        topology_reader.admit_disk(model, tip, row["disk"])
    widened = open_swivel(model)
    for (tip, ray), row in zip(blocked_requests(arm), rows["rays"], strict=True):
        need(set(row)=={"tip", "request", "ray", "heading", "reachable_heading", "full_swivel"}
             and row["tip"]==list(map(str, tip)) and row["request"]==model.key(tip) and row["ray"]==ray,
             "detached strict separator direction")
        query = model.query(tip)
        proof = row["heading"]
        need(proof["strict_status"]=="NO" and verify_heading(query, ray, proof),
             "separator challenge failed independent all-branch verification")
        reachable, turn = row["reachable_heading"], row["full_swivel"]
        need(reachable["strict_status"]=="YES" and verify_heading(query, REACH_RAY, reachable),
             "same-tip reach challenge failed")
        need(turn["strict_status"]=="YES" and verify_heading(widened.query(tip), ray, turn),
             "full-turn challenge failed")
    return {"full_direction_disks": len(rows["disks"]), "strict_exclusions": len(rows["rays"]),
            "same_tip_reach": len(rows["rays"]), "full_turn_heading": len(rows["rays"])}


def reopen(arm, saved):
    need = topology_reader.require
    packet = records.unseal(saved)
    model = target(arm)
    need(set(packet)=={"schema", "physical", "physical_id", "task", "scope",
                       "contact_interpretation", "component_count", "wrist_prerequisite",
                       "global_margins", "covers", "witnesses"} and packet["schema"]==SCHEMA
         and packet["physical"]==model.physical and packet["physical_id"]==model.identity
         and packet["task"]=="full-pointing" and packet["scope"]=="whole-calibrated-profile"
         and packet["component_count"]==4
         and packet["contact_interpretation"]=="closed-physical-stops-open-obstructions",
         "changed exact proof scope")
    wrist = topology_reader.read_wrist(open_shoulder(model), packet["wrist_prerequisite"])
    method = "outward-wrist-floor" if arm == "06" else "uniform-wrist-separation"
    need(wrist["method"]==method and not wrist["attainment"],
         "full-shoulder prerequisite does not exclude the simultaneous wrist strip")
    guards = bounds.global_checks(model)
    need(packet["global_margins"]=={key: str(value) for key, value in guards.items()},
         "global locator or assembly separation changed")
    initial = bounds.starting_boxes(model)
    need(set(packet["covers"])==set(initial), "missing polar radial range")
    margins = {name: bounds.reopen_cover(model, name, box, packet["covers"][name])
               for name, box in initial.items()}
    counts = read_witnesses(arm, model, packet["witnesses"])
    return {"profile": title(arm), "physical_id": model.identity, "decision": "ACCEPT",
            "components": 4, "scope": "whole-calibrated-profile", "wrist_prerequisite": method,
            "polar_radius_domain": "entire-closed-radial-interval" if arm == "06"
                else "nonempty-terminal-closed-radial-interval",
            "cover": margins, "controls": counts, "exact_height_envelope": "OPEN"}


def baseline(previous, integration):
    """Reopen the recorded holds after producing proofs from physical inputs."""
    stage = previous / "stages" / "D07"
    ledger = records.member(integration, "family/topology.csv")
    need = topology_reader.require
    need(records.sha(records.member(stage, "stage.json"))==PREVIOUS_STAGE
         and records.sha(ledger)==INTEGRATION_LEDGER, "different reviewed topology input")
    stamp = records.unseal(records.read(stage/"stage.json"))
    path = records.member(stage, "bands.jsonl")
    need(records.sha(path)==stamp["files"]["bands.jsonl"], "D07 mixed proof file differs")
    with ledger.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    need(len({row["physical_id"] for row in rows})==108 and len(rows)==108
         and Counter(row["decision"] for row in rows)=={"ACCEPT": 94, "PARTIAL": 14},
         "different integrated roster")
    old = {}
    keys = {target(arm).identity: arm for arm in SCOPE}
    for line in path.read_text().splitlines():
        prior = records.unseal(json.loads(line))
        if (arm := keys.get(prior["physical_id"])) is None:
            continue
        parent = next(row for row in rows if row["physical_id"]==prior["physical_id"])
        need(prior["lane"]=="coupled" and parent["decision"]=="PARTIAL"
             and parent["profile"]==title(arm) and not parent["components"],
             "historical held case or exact scope changed")
        old[arm] = {"row": parent, "readback": topology_reader.read_coupled(target(arm), prior["packet"])}
    need(set(old)==set(SCOPE), "missing baseline hold")
    return rows, old


def topology_overlay(rows, scopes):
    by_id = {record["physical_id"]: record for record in scopes.values()}
    table = StringIO(newline="")
    writer = csv.DictWriter(table, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        if row["physical_id"] in by_id:
            row = {**row, "decision": "ACCEPT", "components": "4",
                   "basis": "independent-02G4-mixed-band-cover"}
        writer.writerow(row)
    return table.getvalue()


def expected_outputs(previous, integration, output):
    scopes = {arm: reopen(arm, records.read(output/f"{title(arm)}.json")) for arm in SCOPE}
    rows, old = baseline(previous, integration)
    merged = topology_overlay(rows, scopes)
    counts = Counter(row["decision"] for row in csv.DictReader(StringIO(merged)))
    accepted = Counter(row["components"] for row in csv.DictReader(StringIO(merged)) if row["decision"]=="ACCEPT")
    summary = {"schema": SCHEMA, "scopes": scopes, "counts": dict(counts), "components": dict(accepted),
               "baseline": old, "retained_accepted": 94}
    return summary, merged


def produce(previous, integration, output):
    output.mkdir(parents=True, exist_ok=False)
    for arm in SCOPE:
        records.write(output/f"{title(arm)}.json", propose(arm))
    summary, merged = expected_outputs(previous, integration, output)
    records.write(output/"summary.json", records.sealed(summary))
    (output/"topology.csv").write_text(merged)
    return summary


def verify(previous, integration, output):
    summary, merged = expected_outputs(previous, integration, output)
    topology_reader.require(records.unseal(records.read(output/"summary.json"))==summary
                            and (output/"topology.csv").read_text()==merged,
                            "stored topology summary or 108-row ledger differs")
    return summary
