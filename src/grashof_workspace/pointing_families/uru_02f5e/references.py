"""Import immutable history as an explicitly separate reference cohort."""
import re
import shutil

from ..uru_02f5d.reconstruct.mesh_manifest import digest_file
from .model import pose_receipt
from .registry import choose_pose, load, make_profile


def import_references(out,source,admitted):
    legacy=load(source/"manifest.json")
    for name,hash_value in legacy["files"].items():
        if digest_file(source/name)!=hash_value:
            raise ValueError(f"detached historical reference asset {name}")
    legacy_data=load(source/"atlas.json")
    from ..uru_02f.request import digest
    if legacy["atlas"]!=digest(legacy_data):
        raise ValueError("detached historical atlas inventory")
    result=[]
    root=out/"reference"
    root.mkdir()
    for folder in ("mesh","geometry","lookup"):
        (root/folder).mkdir()
    for row in legacy_data["rows"]:
        name=row["id"]
        if not re.fullmatch(r"[A-Za-z0-9-]+",name):
            raise ValueError("invalid historical profile link")
        physical=make_profile(row["abc"],row["stops"][:5]+[[-360,360]])
        if row["cohort"]=="sweep":
            expected=admitted["historical_sweep"][name]
            if physical!=expected["physical"]:
                raise ValueError("reference elbow identity changed")
        layers={}
        for tag,layer in row["layers"].items():
            path=layer["asset"]
            target="reference/"+path
            script=(source/path).read_bytes().replace(b"UruAsset(",b"UruMesh(",1)
            (out/target).write_bytes(script)
            layers[tag]={**layer,"key":name+"-"+tag,"mesh":target,"dimensions":layer.get("dimensions",[]),
                         "bounds":layer["topology"]["bounds"],"evidence":layer.get("evidence",[]),
                         "region_status":"EMPTY" if layer["geometry"]=="empty" else "REFERENCE"}
        geometry="reference/"+row["geometry"]
        sections="reference/"+row["sections"]
        mtl=geometry.replace(".obj",".mtl")
        for target in (geometry,sections,mtl):
            shutil.copyfile(source/target.removeprefix("reference/"),out/target)
        joints=choose_pose(physical["stops_deg"])
        poses=[pose_receipt(physical,joints),pose_receipt(physical,tuple(-v for v in joints))]
        result.append({"case":name,"arm":row["arm"],"cohort":row["cohort"],"profile":name,
                       "physical":physical,"poses":poses,"layers":layers,"geometry":geometry,"sections":sections,
                       "existence":layers["FL"]["region_status"],"inspections":[]})
    return result
