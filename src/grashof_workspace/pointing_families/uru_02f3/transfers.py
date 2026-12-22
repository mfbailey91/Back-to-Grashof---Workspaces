"""Fail-closed readback of canonical Pointing Lab study and direction exports."""
from __future__ import annotations

import json

from ..uru_02f.request import digest, encoded
from .bridge import Pointwise, reopen_point
from .circles import verify_circle
from .directions import heading, verify_heading
from .evidence import read_position, verify_effective, verify_map
from .rays import parse_ray

STUDY="uru.02f4a.study.v2"
COMPACT_STUDY="uru.02f4b.study.v3"
CAPSULE="uru.02f4b.study-point.v1"
DIRECTION="uru.02f4a.pointwise-evidence.v2"
OLD_STUDY="uru.02f3a.study.v1"
STUDY_SCHEMAS=frozenset((STUDY,COMPACT_STUDY,OLD_STUDY))
OLD_DIRECTION="uru.02f3a.pointwise-evidence.v1"


def canonical(text):
    if not isinstance(text,str) or not text.strip():
        raise ValueError("missing canonical proof text")
    value=json.loads(text)
    if not isinstance(value,dict) or encoded(value).decode()!=text:
        raise ValueError("embedded proof did not preserve canonical receipt bytes")
    return value


def same_display(a,b):
    """Compare display copies after the browser's integer and float normalization."""
    if isinstance(a,dict) and isinstance(b,dict):
        return a.keys()==b.keys() and all(same_display(a[k],b[k]) for k in a)
    if isinstance(a,(list,tuple)) and isinstance(b,(list,tuple)):
        return len(a)==len(b) and all(same_display(x,y) for x,y in zip(a,b,strict=True))
    if type(a) in {int,float} and type(b) in {int,float}:
        return a==b
    return type(a)==type(b) and a==b


def _witness(point,witness_id):
    selected=point["heading"]
    options=([selected.get("witness"),*selected.get("alternatives",())]
             if selected is not None else [point["checked_position"].get("witness")])
    return any(x is not None and x["witness_id"]==witness_id for x in options)


def _read_atlas(study,q,root):
    """Check the optional atlas association independently of point evidence."""
    from ..uru_02f4.bank import read
    from ..uru_02f4.atlas import Evaluator
    from ..uru_02f4.grid import Lattice
    from ..uru_02f4.history import validate_archived_fields

    view=study.get("atlas")
    if view is None:
        return "absent"
    keys={"schema","grid","dataset_id","axis","slice","layer","index"}
    if (not isinstance(view,dict) or not keys <= set(view) or set(view)-keys-{"proof_id"}
            or view["schema"]!="uru.02f4.study-view.v1"):
        raise ValueError("invalid or missing atlas association identity")
    identity=lambda v:isinstance(v,str) and len(v)==64 and all(c in "0123456789abcdef" for c in v)
    index=view["index"]
    if (not isinstance(view["grid"],str) or not view["grid"].replace("-","").isalnum()
            or not identity(view["dataset_id"]) or view["axis"] not in {"x","y","z"}
            or type(view["slice"]) is not int or view["slice"]<0
            or view["layer"] not in {"pointing","position","difference"}
            or index is not None and (type(index) is not int or index<0)):
        raise ValueError("invalid atlas association fields")
    if view.get("proof_id") is not None and (index is None or not identity(view["proof_id"])):
        raise ValueError("a proof reference requires an exact center and verified evidence identity")
    if root is None:
        return "unavailable"
    registry=read(root/"registry.json")
    if registry["sha256"]!=digest({k:v for k,v in registry.items() if k!="sha256"}):
        raise ValueError("atlas registry did not reopen")
    slug=view["grid"]
    if not slug.replace("-","").isalnum():
        raise ValueError("invalid atlas grid name")
    entry=registry["datasets"][slug]
    lattice=Lattice.create(read(root/"inputs.json")[slug])
    evaluator=Evaluator(lattice)
    grid=evaluator.grid
    if (view["dataset_id"]!=grid["id"] or any(encoded(v)!=encoded(entry[k]) for k,v in grid.items())
            or q.physical_profile.key!=lattice.template.physical_profile.key
            or q.query.exact_lengths!=lattice.template.query.exact_lengths):
        raise ValueError("atlas association belongs to a different physical profile")
    axis,n=view["axis"],view["slice"]
    if (axis not in "xyz" or len(axis)!=1 or type(n) is not int or n<0
            or (len(grid["axis_order"])==3 and n>=len(grid["axes"][axis]))
            or (len(grid["axis_order"])!=3 and (n!=0 or axis in grid["axis_order"]))
            or view["layer"] not in {"pointing","position","difference"}):
        raise ValueError("atlas axis, slice or layer did not reopen")
    index=view["index"]
    if index is None:
        if view.get("proof_id") is not None:
            raise ValueError("a proof reference requires an exact center")
        return "profile"
    center=lattice.query(index)
    if center.query.exact_target!=q.query.exact_target:
        raise ValueError("atlas center differs from the physical point")
    if len(grid["axis_order"])==3 and not same_display(lattice.coordinate(index)["xyz".index(axis)],grid["axes"][axis][n]):
        raise ValueError("atlas center belongs to a different slice")
    reg=read(root/slug/"index.json")
    if reg["sha256"]!=entry["sha256"] or reg["sha256"]!=digest({k:v for k,v in reg.items() if k!="sha256"}):
        raise ValueError("atlas dataset seal differs from the registry")
    shard=next(item for item in reg["shards"] if item["start"]<=index<item["start"]+item["count"])
    expected=f"chunks/{shard['start']:06d}.json"
    if shard["path"]!=expected:
        raise ValueError("atlas shard path changed")
    packet=read(root/slug/expected)
    if (packet["grid_id"]!=grid["id"] or packet["start"]!=shard["start"]
            or packet["sha256"]!=shard["sha256"]
            or packet["sha256"]!=digest({k:v for k,v in packet.items() if k!="sha256"})):
        raise ValueError("atlas center proof file did not reopen")
    row=packet["rows"][index-shard["start"]]
    if (row["index"]!=index or row["request_id"]!=center.identity
            or row["full"]["evidence_id"]!=view.get("proof_id")
            or encoded(row["p"])!=encoded(lattice.coordinate(index))):
        raise ValueError("atlas evidence reference does not match the exact center")
    correction=None
    position=row["limited_position"]
    if position["source"]=="checked-position":
        reference=position["evidence_id"]
        if not isinstance(reference,str) or len(reference)!=64 or any(c not in "0123456789abcdef" for c in reference):
            raise ValueError("checked position proof has no valid reference")
        attachment=read(root/"proofs"/f"{reference}.json")
        if digest(attachment)!=reference or attachment["kind"]!="position":
            raise ValueError("checked position sidecar does not belong to the row")
        correction=attachment["proof"]
    expected,sidecars=evaluator.row(index,corrected=correction)
    if (encoded(row["full"])!=encoded(expected["full"]) or
            encoded(row["ideal"])!=encoded(expected["ideal"]) or
            row["proof_ref"]!=expected["proof_ref"]):
        raise ValueError("full-pointing atlas grade or proof did not reopen")
    for reference,attachment in sidecars.items():
        if encoded(read(root/"proofs"/f"{reference}.json"))!=encoded(attachment):
            raise ValueError("atlas proof sidecar bytes changed")
    if encoded(position) != encoded(expected["limited_position"]):
        validate_archived_fields(slug, grid["source_grid_id"], position)
        if (expected["limited_position"]["strict_status"] in {"YES", "NO"}
                and position["strict_status"] != expected["limited_position"]["strict_status"]):
            raise ValueError("historical position disagrees with independently checked geometry")
        # This packet carries only compact historical fields. The separate
        # archive-backed dataset replay is required to verify that layer.
        if view["layer"] == "position":
            return "center-position-unverified"
    # The association does not substitute a row grade for the active point proof.
    return "center"


def compact_point(point):
    """Keep one sphere, with an exact reference to a retained heading where available."""
    sphere=point["effective_full"]
    heading=point["heading"]
    selected=None
    if heading is not None:
        proof=heading["checked_heading"]
        retained=any(claim["kind"]=="selected" and encoded(claim["proof"])==encoded(proof)
                     for claim in sphere["claims"])
        selected={"claim":digest(proof)} if retained else {"proof":proof}
    return {"schema":CAPSULE,"sphere":sphere,"selected":selected}


def _open_compact(packet, q, requested):
    if set(packet)!={"schema","sphere","selected"} or packet["schema"]!=CAPSULE:
        raise ValueError("malformed compact point")
    sphere=packet["sphere"]
    if not verify_effective(q,sphere):
        raise ValueError("compact sphere proof did not reopen")
    selected=packet["selected"]
    if selected is None:
        checked=None
    elif not isinstance(selected,dict):
        raise ValueError("malformed compact selection")
    elif set(selected)=={"proof"}:
        checked=selected["proof"]
        if not isinstance(checked,dict):
            raise ValueError("malformed compact heading proof")
    elif set(selected)=={"claim"}:
        hits=[claim["proof"] for claim in sphere["claims"]
              if claim["kind"]=="selected" and digest(claim["proof"])==selected["claim"]]
        if len(hits)!=1:
            raise ValueError("unresolved compact selection reference")
        checked=hits[0]
    else:
        raise ValueError("unknown or ambiguous compact selection reference")
    if (requested is None)!=(checked is None):
        raise ValueError("compact selection differs from the authored ray")
    if checked is not None and not verify_heading(q,requested,checked):
        raise ValueError("compact selection proof did not reopen")
    saved=read_position(q,sphere["position"])
    if saved is None:
        raise ValueError("compact point has no checked position")
    point=Pointwise._decorate(saved,sphere,checked,requested)
    if encoded(packet)!=encoded(compact_point(point)):
        raise ValueError("compact point contains a repeated or inconsistent attachment")
    return point


def selected_ray(request):
    ray=request.get("heading")
    return None if ray is None else parse_ray(ray)[0]


def check_study(study, *, detached=None, grids=None, binary64=True):
    schema=study.get("schema") if isinstance(study,dict) else None
    if schema not in STUDY_SCHEMAS:
        raise ValueError("unsupported pointwise study schema")
    physical={k:v for k,v in study["input"].items() if k!="units"}
    if set(physical)-{"abc","p","stops","angles","heading"} or study["input"].get("units","model")!="model":
        raise ValueError("unexpected physical study input")
    if study.get("policy")!={"assisted":False}:
        raise ValueError("unexpected study policy")
    _,q=Pointwise.problem(physical,binary64)
    evidence=study["evidence"]
    core={"request_id","profile_id","calculation_id","evidence_hash","direction_evidence_hash","engine"}
    attachments={"point_json","witness_id"} if schema==COMPACT_STUDY else {"point_json","witness_id","sphere_json","receipt_json"}
    if not isinstance(evidence,dict) or set(evidence)-core-attachments:
        raise ValueError("unexpected study evidence attachment")
    if not core <= set(evidence) or any(not isinstance(evidence[k],str) or not evidence[k].strip() for k in core):
        raise ValueError("missing checked study evidence identity")
    if "witness_id" in evidence and evidence["witness_id"] is not None and not isinstance(evidence["witness_id"],str):
        raise ValueError("invalid saved witness identity")
    if schema==COMPACT_STUDY:
        point=_open_compact(canonical(evidence.get("point_json")),q,physical.get("heading"))
        proof=point["effective_full"]
        saved=point["checked_position"]
    else:
        proof=canonical(evidence.get("sphere_json"))
        if not verify_effective(q,proof):
            raise ValueError("sphere proof did not reopen")
        saved=read_position(q,proof["position"])
        if saved is None or evidence.get("receipt_json")!=saved["receipt_json"]:
            raise ValueError("embedded position receipt differs")
        point_json=evidence.get("point_json")
        if "point_json" not in evidence and schema==OLD_STUDY:
            requested=physical.get("heading")
            selected=heading(q,requested) if requested is not None else None
            if selected is not None and not verify_heading(q,requested,selected):
                raise ValueError("historical selected heading did not reopen")
            point=Pointwise._decorate(saved,proof,selected,requested)
        else:
            point=canonical(point_json)
            if encoded(point["effective_full"])!=encoded(proof):
                raise ValueError("point and sphere packets disagree")
    if detached is not None and detached!=saved["receipt_json"].encode():
        raise ValueError("detached position receipt differs")
    reopen_point(physical,point,binary64=binary64)
    if any(not same_display(point[key],evidence.get(key)) for key in core):
        raise ValueError("study evidence identity differs from its checked point")
    if "identities" in study and not same_display(study["identities"],point["identities"]):
        raise ValueError("study calculation identity changed")
    if schema in {STUDY,COMPACT_STUDY} and "identities" not in study:
        raise ValueError("study calculation identities are missing")
    selection=study.get("selection")
    witness=evidence.get("witness_id")
    if witness is not None and not _witness(point,witness):
        raise ValueError("saved assembly did not reopen")
    if selection is not None and (selection["witness_id"]!=witness or
            any(selection[k]!=point[k] for k in ("request_id","calculation_id")) or
            ("direction_evidence_hash" in selection and selection["direction_evidence_hash"]!=point["direction_evidence_hash"])):
        raise ValueError("saved assembly identity differs from the checked point")
    association=_read_atlas(study,q,grids)
    return {"point":point,"physical":physical,"atlas_scope":association,"sphere":proof}


def _match_display(copy,packet,label):
    if not isinstance(copy,dict) or not same_display({k:v for k,v in copy.items() if k!="record_json"},packet):
        raise ValueError(f"{label} display disagrees with its checked packet")
    if "record_json" in copy and not same_display(canonical(copy["record_json"]),packet):
        raise ValueError(f"{label} display proof bytes changed")


def check_direction(study, *, binary64=True):
    if study["schema"] not in {OLD_DIRECTION,DIRECTION}:
        raise ValueError("unsupported direction envelope")
    physical=study["physical"]
    if "heading" in physical:
        raise ValueError("selected ray must be separate from the physical envelope")
    if study["selected"] is not None:
        physical={**physical,"heading":study["selected"]}
    _,q=Pointwise.problem(physical,binary64)
    checked=study["checked"]
    point=canonical(checked["point_json"])
    reopen_point(physical,point,binary64=binary64)
    proof=canonical(checked["sphere_json"])
    if not verify_effective(q,proof) or encoded(point["effective_full"])!=encoded(proof):
        raise ValueError("sphere export differs from independently checked point")
    if not same_display(study["heading"],point["heading"]) or not same_display(study["full"],point["full_pointing"]):
        raise ValueError("displayed heading or sphere differs from current checked evidence")
    position=study["position"]
    position_point=canonical(position["point_record_json"])
    if not same_display({k:v for k,v in position.items() if k not in {"point_record_json","effective_full_json","study_point_json"}},
                        position_point):
        raise ValueError("detached position display changed")
    if "study_point_json" in position and encoded(canonical(position["study_point_json"]))!=encoded(compact_point(position_point)):
        raise ValueError("detached compact receipt differs")
    reopen_point({**study["physical"], **({"heading":study["selected"]} if position_point["heading"] is not None else {})},
                 position_point,binary64=binary64)
    if (not same_display(position_point["checked_position"],point["checked_position"])
            or not same_display(canonical(position["effective_full_json"]),position_point["effective_full"])):
        raise ValueError("position receipt does not belong to the exported physical query")
    if study["schema"]==DIRECTION and (study["effective_id"]!=proof["calculation_id"]
            or position_point["effective_full"]["calculation_id"]!=proof["calculation_id"]):
        raise ValueError("direction attachments use different effective sphere identities")
    result={"verdict":proof["strict_status"],"proof":proof["sha256"],"scope":"admitted union",
            "selected":physical.get("heading")}
    selection=study.get("selection")
    if selection is not None:
        fields={"request_id","calculation_id","direction_evidence_hash"}
        if (set(selection)!=fields|{"witness_id"} or any(selection[key]!=point[key] for key in fields)
                or not _witness(point,selection["witness_id"])):
            raise ValueError("saved direction assembly did not reopen")
        result["witness_id"]=selection["witness_id"]
    for key in ("circle","map"):
        text=checked[key+"_json"]
        if text is None:
            if study[key] is not None:
                raise ValueError(f"unverified {key} attachment")
            continue
        packet=canonical(text)
        _match_display(study[key],packet,key)
        if key=="map":
            if not verify_map(q,packet):
                raise ValueError("sphere map does not verify for the declared branch")
            if (packet["branch"]=="union" and packet["status"] in {"YES","NO"}
                    and proof["strict_status"] not in {packet["status"],"CONFLICT"}):
                raise ValueError("union map and effective sphere are from different calculation stages")
            result[key]={"scope":packet["branch"],"proof":(packet.get("certificate") or {}).get("sha256"),
                         "status":packet["status"]}
        else:
            if study["schema"]==DIRECTION and str(study["azimuth"])!=packet["azimuth_degrees"]:
                raise ValueError("circle belongs to a different exact azimuth")
            if not verify_circle(q,packet["azimuth_degrees"],packet,proof):
                raise ValueError("exact section proof did not reopen")
            result["section"]={"grade":packet["strict_status"],"trace":packet["trace_status"],
                               "proof":packet["sha256"]}
    return result
