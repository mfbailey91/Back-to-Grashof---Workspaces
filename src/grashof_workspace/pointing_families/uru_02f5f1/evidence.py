"""Required parent claims and checked comparison against corrected receipts."""
from collections import Counter
from fractions import Fraction as Q
from hashlib import file_digest
from zipfile import ZipFile

from ..uru_02f3.directions import verify_heading
from ..uru_02f5c.verify_disk import verify as verify_disk
from ..uru_02f5f import baseline as io, campaign as old, scope
from ..uru_02f5f.verify_edges import check as verify_edges
from ..uru_02f5f.verify_shoulders import ARM, audit_original_interval, shoulder_bound

from . import rays
from .verify_point import verify


NECESSARY_FILES = frozenset({
    "SHA256SUMS", "manifest.json", "URU_02F5F_Offline.zip", "URU_02F5F_Source.zip",
    "input-snapshot/URU_02F5F_Codex_Package.zip", "input-snapshot/crosscheck.json",
    "baseline/registrations.jsonl.gz", "baseline/reference-labels.jsonl.gz",
    "analytical-forward/candidate.jsonl.gz", "analytical-reverse/candidate.jsonl.gz",
    "grading/classification.json", "registered-headings/headed.jsonl.gz",
    "registered-headings/summary.json", "radial-slabs.json", "topology/topology_package.json",
    "challenge/physical.json", "challenge/blind-reference/independent.jsonl.gz",
    "challenge/blind-reference/summary.json", "challenge/blind-reference/conflicts.jsonl.gz",
    "challenge/previous-reference/independent.jsonl.gz", "challenge/previous-reference/summary.json",
    "contact-roster.json", "contact-brackets/receipts.json", "contact-brackets/summary.json",
    "contact-brackets/independent-mixed-addendum.json", "shoulder-controls.json",
    "figures/figures_evidence.json", "figure-observations.json",
})


def require_parent_artifacts(root):
    missing = sorted(name for name in NECESSARY_FILES if not (root/name).is_file())
    if missing:
        raise ValueError("parent acceptance artifacts missing: " + ", ".join(missing))
    return sorted(NECESSARY_FILES)


def parent_inventory(root):
    """Check required logical records before any optional historical verification."""
    from package_uru_source_checkpoint import verify as verify_source
    from report_uru_02f5f import verify_manifest
    names = require_parent_artifacts(root)
    manifest = verify_manifest(root)
    ledger = manifest["files"]
    with ZipFile(root/"URU_02F5F_Offline.zip") as archive:
        entries = archive.namelist()
        if (len(entries) != len(set(entries)) or set(entries) != set(ledger)|{"manifest.json", "SHA256SUMS"}):
            raise ValueError("parent offline member inventory differs from release")
        for name in ("manifest.json", "SHA256SUMS"):
            if archive.read(name) != (root/name).read_bytes():
                raise ValueError("parent offline archive refers to a different evidence manifest")
        for name, metadata in ledger.items():
            with archive.open(name) as record:
                actual = file_digest(record, "sha256").hexdigest()
            if (actual != metadata["sha256"] or archive.getinfo(name).file_size != metadata["bytes"]):
                raise ValueError(f"corrupted parent offline member {name}")
    source = verify_source(root/"URU_02F5F_Source.zip")
    return {"required":names, "source_tree":source["source_tree"], "release_manifest":manifest["sha256"]}


def _bands_overlap(first, second):
    lo, hi = map(Q, first)
    lower, upper = map(Q, second)
    return lo <= hi and lower <= upper and max(lo, lower) <= min(hi, upper)


def verify_parent_annex(release, parent):
    """Read shoulder maximizers, plotted enclosures and prior contact certificates."""
    registry = release/"prepared/registry.json"
    catalog, physical = old.physical_context(release)
    contacts = io.reopen(io.read(parent/"contact-brackets/receipts.json"))
    roster = io.reopen(io.read(parent/"contact-roster.json"))
    if (contacts["roster"] != roster["sha256"] or roster["registry_sha256"] != io.sha(registry)
            or len(roster["cases"]) != 76):
        raise ValueError("detached parent contact roster")
    addresses = {tuple(map(Q, row["abc"])): row for row in physical.values()}
    bounded = Counter()
    pending = {}
    check_grades = {}
    for case, row in zip(roster["cases"], contacts["rows"], strict=True):
        q = scope.request(addresses[tuple(map(Q, case["abc"]))], case["tip"], registry=catalog)
        if q.query_id != row["query_id"] or q.query_id != case["query_id"] or q.query_id in check_grades:
            raise ValueError("duplicate or detached parent contact request")
        independent = row["independent"]
        grade, method, evidence = (independent[k] for k in ("grade","method","evidence"))
        if method == "reopened-bounded-disk":
            valid = verify_disk(q.q, evidence["disk"]) and evidence["disk"]["strict_status"] == grade
        elif method in ("reopened-radial-heading", "reopened-geometry-proposed-heading"):
            valid = verify_heading(q.q, evidence["ray"], evidence["proof"]) and grade == evidence["proof"]["strict_status"] == "NO"
        else:
            valid = False
        answer = row["analytical"]["grade"]
        if not valid or grade not in (answer, "OPEN") or row["conflict"] or q.query_id != row["analytical"]["query_id"]:
            raise ValueError("divergent parent contact certificate")
        check_grades[q.query_id] = answer
        bounded[grade] += 1
        if grade == "OPEN":
            pending[q.query_id] = q
    addendum = io.reopen(io.read(parent/"contact-brackets/independent-mixed-addendum.json"))
    if addendum["source"] != contacts["sha256"] or len(addendum["rows"]) != 3:
        raise ValueError("detached parent independent addendum")
    for row in addendum["rows"]:
        q = pending.pop(row["query_id"])
        old_ray = row["independent_signed_heading"]
        a = rays.from_heading(q, old_ray["ray"], old_ray["proof"], proposal_family=old_ray["family"])
        if row["supplemental_reference"] != "NO" or a["established_causes"] != ["mixed"]:
            raise ValueError("parent contact addendum lost its strict exclusion")
    if pending:
        raise ValueError("orphan parent contact exclusions")
    parent_summary = io.reopen(io.read(parent/"contact-brackets/summary.json"))
    if (parent_summary["roster"] != roster["sha256"] or parent_summary["independent"] != dict(bounded)
            or parent_summary["analytical"] != dict(Counter(check_grades.values())) or parent_summary["conflicts"]):
        raise ValueError("incorrect parent contact summary")
    shoulder = io.reopen(io.read(parent/"shoulder-controls.json"))
    if len(shoulder["results"]) != 7 or shoulder["levels"] != 8:
        raise ValueError("missing parent shoulder records")
    rs = set()
    for row in shoulder["results"]:
        r = Q(row["r"])
        case, height = shoulder_bound(ARM, r*r)
        if (r in rs or height is None or row["reopened"] != height.json() or row["mode"] != case
                or not _bands_overlap(row["proposal"]["height"], height.json())):
            raise ValueError("parent independent shoulder record did not reopen")
        rs.add(r)
        bound = None if case == "past-transition" else audit_original_interval(r*r, shoulder["levels"]).json()
        if row["full_original_interval"] != bound:
            raise ValueError("parent shoulder value differs from meridional audit")
    figures = io.reopen(io.read(parent/"figures/figures_evidence.json"))
    topology = io.reopen(io.read(parent/"topology/topology_package.json"))
    if topology["sha256"] != figures["topology"] or set(figures["radial"]) != set(physical):
        raise ValueError("detached figure interval inputs")
    io.reopen(io.read(parent/"figure-observations.json"))
    radial = 0
    for arm, items in figures["radial"].items():
        for row in items:
            r = Q(row["radius"])
            lengths = physical[arm]["abc"]
            if verify_edges(lengths, r*r, row["edge_packet"]) != row["envelope"]:
                raise ValueError("figure mixed bound lost its original-equation check")
            mode, height = shoulder_bound(lengths,r*r)
            if height is None or row["B"] != height.json() or row["shoulder_mode"] != mode:
                raise ValueError("independent plotted shoulder height did not reopen")
            radial += 1
    if radial != 99:
        raise ValueError("incomplete figure interval readback")
    switch = io.reopen(io.read(parent/"contact-switch.json"))
    return {"contact_population":len(check_grades), "bounded_contacts":dict(bounded),
            "supplemental_strict_no":len(addendum["rows"]), "shoulder_controls":len(rs),
            "plot_radii":radial, "switch": [{"cap":a["policy"][0], "depth":a["policy"][1],
                        "visited":a["packet"]["visited"], "grade":a["packet"]["strict_status"]}
                        for a in switch["attempts"]]}


def corrected_probes(release, parent, destination):
    from .point import classify

    ctx = old.physical_context(release)
    top = {k:r["cover"] for k,r in io.read(parent/"topology/topology_package.json")["profiles"].items()}
    draw = io.reopen(io.read(parent/"challenge/physical.json"))["rows"]
    prior = io.read(parent/"input-snapshot/crosscheck.json")["cases"]
    pending = {"blind": old.physical_jobs(draw), "prior": old.physical_jobs(prior+old.axis_controls())}
    for name, jobs in pending.items():
        io.write_stream(destination/(name+"-corrected.jsonl.gz"),
                        ({**job, "analytical": classify(old.request_for(job,ctx),topology=top[job["arm"]])}
                         for job in jobs))
    contacts = io.read(parent/"contact-roster.json")["cases"]
    catalog, profiles = ctx
    by_abc = {tuple(map(Q,p["abc"])):p for p in profiles.values()}
    io.write_stream(destination/"contacts-corrected.jsonl.gz",
                    ({"query": row["query_id"], "analytical": classify(
                        scope.request(by_abc[tuple(map(Q,row["abc"]))],row["tip"],registry=catalog))}
                     for row in contacts))


def compare_probes(release, parent, destination):
    ctx = old.physical_context(release)
    top = {k:r["cover"] for k,r in io.read(parent/"topology/topology_package.json")["profiles"].items()}
    ratios = {}
    for name, folder, size in (("blind","blind-reference",300), ("prior","previous-reference",627)):
        rows = io.read_stream(destination/(name+"-corrected.jsonl.gz"))
        archive = io.read_stream(parent/"challenge"/folder/"independent.jsonl.gz")
        count = Counter()
        seen = set()
        for row, previous in zip(rows, archive, strict=True):
            q = old.request_for(row,ctx)
            other = previous["reference"]
            if (old.key(row) != old.key(previous) or q.query_id in seen or previous["request"] != q.query_id
                    or name == "blind" and other["method"] not in ("disk","search")
                    or not verify(q,row["analytical"],topology=top[row["arm"]])
                    or not old.verify_reference(q,other) or row["analytical"]["grade"] != other["grade"]):
                raise ValueError("corrected or blind probe failed independent parity")
            seen.add(q.query_id)
            count[other["grade"]] += 1
        if len(seen) != size:
            raise ValueError("corrected probe roster is incomplete")
        ratios[name] = dict(count)
    expected = {r["query_id"]:r for r in io.read(parent/"contact-brackets/receipts.json")["rows"]}
    contact_counts = Counter()
    for row in io.read_stream(destination/"contacts-corrected.jsonl.gz"):
        old_row = expected.pop(row["query"])
        phys = old_row["analytical"]["physical"]
        query = scope.request(phys,old_row["tip"],registry=ctx[0])
        result = row["analytical"]
        if not verify(query,result) or result["grade"] != old_row["analytical"]["grade"]:
            raise ValueError("corrected contact grading differs")
        contact_counts[result["grade"]] += 1
    if expected:
        raise ValueError("corrected contact campaign omitted exact probes")
    ratios["contacts"] = dict(contact_counts)
    return ratios


def ray_replay(release, parent, destination, *, write=False):
    ctx = old.physical_context(release)
    path = destination/"registered-ray-causes.jsonl.gz"
    archived = parent/"registered-headings/headed.jsonl.gz"
    def pack(row):
        q = old.request_for(row,ctx)
        if q.query_id != row["request"] or row["grade"] != "NO":
            raise ValueError("detached registered parent direction")
        return {**{k:row[k] for k in ("arm","tip","request")},
                "direction":rays.from_heading(q,row["ray"],row["proof"],proposal_family=row["reason"])}
    if write:
        io.write_stream(path,(pack(row) for row in io.read_stream(archived)))
    counts = Counter()
    seen = set()
    for raw,result in zip(io.read_stream(archived),io.read_stream(path),strict=True):
        if result != pack(raw) or result["request"] in seen:
            raise ValueError("detached or duplicate corrected directional cause")
        seen.add(result["request"])
        counts.update(result["direction"]["established_causes"] or ["strict-ray-only"])
    if len(seen) != 676:
        raise ValueError("incomplete registered ray replay")
    return {"count":len(seen),"actual_branch_causes":dict(counts)}
