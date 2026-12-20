from copy import deepcopy
from fractions import Fraction as Q
import gzip

import pytest

from build_uru_02f5a_atlas import boxes, grid_fields, grid_job, loss, reopen_grid
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from run_uru_02f5a_campaign import check, initialize
from score_uru_02f5a_campaign import RegradeError, campaign_manifest, open_campaign, totals

W5={"id":"W5-14","abc":["1","1","1/4"],
    "stops":[[-14,14],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]}


@pytest.mark.parametrize(("reference","finite","expected"),[
    ("Y","N","L"),("Y","O","?"),("Y","Y","K"),("N","N","-")])
def test_proved_loss_is_separate(reference,finite,expected):
    assert loss(reference,finite)==expected


def test_pairs_keep_the_exact_43444_coordinate():
    left=boxes({"id":"P046"},"detail")
    assert left==boxes({"id":"P154"},"detail")
    nx,ny=len(left["x"]),len(left["y"])
    index=43444
    assert (left["x"][index%nx],left["y"][(index//nx)%ny],left["z"][index//(nx*ny)])==(-7200,0,0)


def test_off_grid_thin_pin_does_not_change_the_nearest_centers():
    registration={"window":"detail","axes":{"x":[10250,10375],"y":[0],"z":[0]}}
    sample={"input":{"p":["517/500","0","0"]},"full":"YES","position":"YES","method":"spatial"}
    packed,known,_,_=grid_fields(W5,registration,[sample])
    assert packed["finite"]=="NN"
    assert not known


def test_correct_grid_cannot_be_reopened_as_another_section(tmp_path,monkeypatch):
    import build_uru_02f5a_atlas as atlas

    monkeypatch.setattr(atlas,"boxes",lambda profile,window:{"x":[10000,11000],"y":[0],"z":[0]})
    (tmp_path/"data").mkdir()
    _,_,info=grid_job((tmp_path,W5,"detail",[]))
    assert reopen_grid((tmp_path,W5,"detail",info,[]))[1]==2
    with pytest.raises(ValueError,match="identity changed"):
        reopen_grid((tmp_path,W5,"overview",info,[]))
    with pytest.raises(ValueError,match="registration"):
        reopen_grid((tmp_path,{**W5,"stops":[[-15,15],*W5["stops"][1:]]},"detail",info,[]))


@pytest.mark.parametrize(("yaw","before","after"),[(14,"NO","YES"),(15,"YES","NO")])
def test_decisive_5a_grade_mutations_fail_under_new_seals(tmp_path,yaw,before,after):
    initialize()
    item={"id":"native-5a","profile":"native-5a","condition":"finite",
          "request":{"abc":W5["abc"],"p":["1","0","0"],"stops":[[-yaw,yaw],*W5["stops"][1:]]}}
    summary,receipt=check(item)
    assert summary["native"]==before
    source=digest([item])
    (tmp_path/"input-seal.json").write_bytes(encoded({"requests":1,"physical_inputs":source}))
    with gzip.open(tmp_path/"receipts.jsonl.gz","wb") as out:
        out.write(encoded(receipt))
    from score_uru_02f5a_campaign import NATIVE_POLICY

    def write(row):
        (tmp_path/"summary.json").write_bytes(encoded({"role":"5a","policy":NATIVE_POLICY,"order":"forward",
             "input_seal":source,"rows":[row],"counts":totals([row])}))
        (tmp_path/"manifest.json").write_bytes(encoded(campaign_manifest(tmp_path,[item],"5a",False)))

    write(summary)
    assert open_campaign(tmp_path,[item],"5a",False)["native-5a","finite"]["native"]==before
    forged=deepcopy(summary)
    forged["native"]=after
    write(forged)
    with pytest.raises(RegradeError,match="native declared"):
        open_campaign(tmp_path,[item],"5a",False)
