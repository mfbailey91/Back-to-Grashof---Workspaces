"""Stage adapters for the independently reopened 02F.5F.1 correction."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from ..uru_02f5f import baseline as io

from . import campaign, controls, evidence


def _inputs(context):
    return Path(context["release5e"]), Path(context["release5f"]), int(context["workers"])


def _tests(context, dest):
    source = Path(context["source"])
    command = (sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q",
               "tests/test_uru_02f5f1_foundation.py")
    tested = subprocess.run(command, cwd=source, text=True, capture_output=True)
    (dest/"focused-tests.log").write_text(tested.stdout+tested.stderr)
    if tested.returncode:
        raise ValueError("corrected focused suite failed")


def _parent_probe(context, destination):
    import os

    archive = Path(context["kit"])/"reference/URU_02F5F_Review_Evidence.zip"
    source = Path(context["source"])
    with TemporaryDirectory(prefix="uru-5f1-old-probes-") as tmp:
        path = Path(tmp)/"probes.py"
        with ZipFile(archive) as old_bundle:
            path.write_bytes(old_bundle.read("checks/probes.py"))
        # The previous version remains available at its historical import path.
        env = dict(os.environ,E=str(context["release5e"]),R=str(context["release5f"]))
        completed = subprocess.run((sys.executable, str(path)), cwd=source, env=env,
                                   text=True, capture_output=True, check=True)
    (destination/"historical-defects.log").write_text(completed.stdout)


def _foundation_verify(destination, release):
    from .point import classify
    observed = (destination/"historical-defects.log").read_text()
    faults = ("false yes verified? True", "after clearing False", "valid after cause swap? True",
              "-.9952734382603 7 96 OPEN 55 True", "-.9952734401822 7 96 OPEN 55 True")
    if not all(found in observed for found in faults):
        raise ValueError("parent defect reproduction is incomplete")
    log = (destination/"focused-tests.log").read_text()
    position = next((line for line in log.splitlines() if " passed" in line), "")
    if not position or any(word in position for word in ("failed","skipped","error")):
        raise ValueError("corrected focused suite did not pass")
    record = io.reopen(io.read(destination/"cache-control.json"))
    if record != io.seal(controls.cache_control(release, producer=classify)):
        raise ValueError("claimed cache attack record did not reproduce")
    return {"decision":"ACCEPT","summary":"Historical cache and predicate defects reproduced and corrected",
            "work":{"tests":int(position.split()[0]),"cache_attacks_rejected":record["mutations_rejected"]}}


def verify(stage_id, destination, context):
    release, parent, workers = _inputs(context)
    destination = Path(destination)
    if stage_id == "F1a":
        return _foundation_verify(destination,release)
    if stage_id == "F1b":
        rows = io.reopen(io.read(destination/"contacts.json"))["rows"]
        close = controls.contact_read(rows, release)
        extra = controls.extra_read(release, destination)
        if sum(close.values()) != 12 or extra != {"NO":64,"YES":64}:
            raise ValueError("wrong corrected contact or off-axis cohort")
        return {"decision":"ACCEPT","summary":"Checked contact refinements and strict branch causes",
                "work":{"signed_contacts":close,"extra_blind":extra}}
    if stage_id != "F1c":
        raise ValueError("unknown foundation stage")
    strict = evidence.parent_inventory(parent)
    if strict != io.reopen(io.read(destination/"parent-inventory.json"))["inventory"]:
        raise ValueError("detached required parent inventory")
    annex = evidence.verify_parent_annex(release,parent)
    corrected = campaign.compare(release,parent,destination,workers)
    if io.seal(corrected) != io.reopen(io.read(destination/"classification.json")):
        raise ValueError("incorrect corrected classification ledger")
    from uru_02f5f_topology import verify_package
    from verify_uru_02f5f import slabs
    from ..uru_02f5f import campaign as old_campaign
    registry_path = release/"prepared/registry.json"
    topology = verify_package(registry_path,io.read(parent/"topology/topology_package.json"))
    exact_slabs = slabs(parent,topology,old_campaign.physical_context(release)[1])
    old = io.reopen(io.read(destination/"parent-verification.json"))
    if (old["gate"] != "PASS" or old["radial_slabs"] != exact_slabs
            or exact_slabs != {arm:{"certified":20,"withheld":0} for arm in ("02","06","10")}):
        raise ValueError("the sixty frozen radial ranges were not verified")
    reopened = evidence.compare_probes(release,parent,destination)
    headings = evidence.ray_replay(release,parent,destination)
    info = {"registered":corrected["registrations"], "unique":corrected["distinct"],
            "grades":corrected["grades"],"formerly_open":corrected["former_open"],
            "conflicts":len(corrected["conflicts"]), "open":len(corrected["unresolved"]),
            "annex":annex,"replayed_challenges":reopened,"strict_directions":headings,
            "legacy_certified_slabs":sum(v["certified"] for v in old["radial_slabs"].values())}
    accepted = (corrected["order_parity"] and not corrected["conflicts"] and not corrected["unresolved"]
                and info["registered"] == 47034 and info["unique"] == 46950
                and sum(info["formerly_open"].values()) == 4186)
    return {"decision":"ACCEPT" if accepted else "PARTIAL",
            "summary":"Corrected two-order predictions and independently checked complete parent evidence",
            "work":info}


def stage(stage_id, destination, context):
    release, parent, workers = _inputs(context)
    destination = Path(destination)
    if stage_id == "F1a":
        from .point import classify
        _parent_probe(context, destination)
        io.write(destination/"cache-control.json", io.seal(controls.cache_control(release, producer=classify)))
        _tests(context,destination)
    elif stage_id == "F1b":
        io.write(destination/"contacts.json",io.seal({"rows":controls.contact_send(release)}))
        controls.extra_send(release,destination,workers)
    elif stage_id == "F1c":
        # Produce both complete streams before reading any evaluator grades.
        campaign.produce(release,parent,destination,workers)
        evidence.corrected_probes(release,parent,destination)
        io.write(destination/"classification.json",io.seal(campaign.compare(release,parent,destination,workers)))
        io.write(destination/"parent-inventory.json",io.seal({"inventory":evidence.parent_inventory(parent)}))
        evidence.ray_replay(release,parent,destination,write=True)
        command = (sys.executable, str(Path(context["source"])/"scripts/verify_uru_02f5f.py"),
                   "--release",str(release),"--output",str(parent),"--workers",str(workers))
        with (destination/"parent-verification.json").open("xb") as stream:
            subprocess.run(command, check=True, stdout=stream, cwd=Path(context["source"]))
    else:
        raise ValueError("unknown foundation stage")
    return verify(stage_id,destination,context)
