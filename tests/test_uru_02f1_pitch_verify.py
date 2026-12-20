"""Negative evidence remains valid without access to the old pitch rule."""
from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f import predicates
from grashof_workspace.pointing_families.uru_02f.request import Request
from grashof_workspace.pointing_families.uru_02f1.pitch_verify import (
    symmetric_pitch_certificate,
    verify_symmetric_pitch,
)

MIXED_44 = {
    "V2_upper":"22794596353754111049926977022872140529/27562871720596015540533343201973225127936",
    "gaps":[
        "240632800940397165170396515552232064271/139537038085517328673950049959989452210176",
        "240632800940397165105560303053849401841/139537038085517328673950049959989452210176",
        "404976564160250866598224027581956343055/139537038085517328673950049959989452210176",
        "404976564160250866491882640917727189489/139537038085517328673950049959989452210176",
    ],
}


def test_archived_symmetric_pitch_certificate_reopens_without_producer(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("symmetric pitch producer was invoked")

    monkeypatch.setattr(predicates,"symmetric_pitch",fail)
    request = Request.create((1,1,.25),(0,0,0),stops=[None,None,None,None,[-15,15]])
    assert verify_symmetric_pitch(request,MIXED_44)
    shifted = Request.create((1,1,.25),(0,0,0),stops=[None,None,None,None,[-6,24]],
                             signs=(1,1,1,1,-1),offsets=(0,0,0,0,9))
    assert verify_symmetric_pitch(shifted,MIXED_44)
    changed = Request.create((1,1,.25),(0,0,0),stops=[None,None,None,None,[-6,24]])
    assert not verify_symmetric_pitch(changed,MIXED_44)
    assert not symmetric_pitch_certificate(Request.create((1,1,.25),(1,0,1),
                                                          stops=[None,None,None,None,[-15,15]]))


@pytest.mark.parametrize("changed", ["split", "negative_branch", "gap", "pitch"])
def test_verify_rejects_mutation(changed):
    value = deepcopy(MIXED_44)
    if changed == "split":
        value["gaps"].pop(1)
    elif changed == "negative_branch":
        value["gaps"][:2] = value["gaps"][2:]
    elif changed == "gap":
        value["gaps"][0] = "0"
    else:
        value["V2_upper"] = "0"
    request = Request.create((1,1,.25),(0,0,0),stops=[None,None,None,None,[-15,15]])
    assert not verify_symmetric_pitch(request,value)

