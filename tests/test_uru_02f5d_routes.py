from copy import deepcopy
from fractions import Fraction as Q
from math import asin,degrees
import pytest

from grashof_workspace.pointing_families.uru_02f.request import Request,digest
from grashof_workspace.pointing_families.uru_02f5c import boundary
from grashof_workspace.pointing_families.uru_02f5d import (
    axial,contact,dispatch,families,scope,symmetry,verify_contact,verify_transport,
)


@pytest.mark.parametrize("xyz",[(Q(89,100),0,Q(1,25)),(Q(-89,100),0,Q(1,25))])
def test_reflections_preserve_signed_sheet_and_reopen(xyz):
    q=boundary.profile(xyz)
    target=boundary.profile((xyz[0],xyz[1],-xyz[2]))
    a=dispatch.Dispatcher("combined").run(q).receipt
    base={**a,"kind":"ray","proof":a["proof"]["proof"]} if a["kind"]=="fallback" else a
    trans=symmetry.transport(q,target,base)
    assert verify_transport.verify(q,target,trans,base)
    assert symmetry.transport(q,boundary.profile((-xyz[0],0,xyz[2])),base) is None
    broken=deepcopy(trans)
    broken["reflections"]=[-1,1]
    assert not verify_transport.verify(q,target,broken,base)


def test_x_reflection_merges_conflicting_actual_physical_cases():
    solver=dispatch.Dispatcher("direct")
    a=boundary.profile((-Q(89,100),0,Q(1,25)))
    b=boundary.profile((Q(89,100),0,Q(1,25)))
    assert [solver.run(q).receipt["grade"] for q in (a,b)]==["NO","YES"]
    assert verify_transport.symmetry_axes(a,b) is None


def test_calibrated_scope_and_axial_surviving_rays():
    abc=(Q(4,3),Q(2,3),Q(1,5))
    altered=Request.create(abc,(Q(9,10),0,0),stops=boundary.STOPS,offsets=(0,0,0,1,0))
    assert scope.centered(altered) is None
    assert contact.classify(altered) is None
    original=boundary.profile((Q(9,10),0,0))
    assert axial.rays(original)==([-1,0,0],[1,0,0])
    assert axial.exclude(original) is None
    assert not axial.rays(boundary.profile())


@pytest.mark.parametrize("r",[".89",".90",".91",".93",".95"])
def test_contact_unsquared_root_at_exact_radii(r):
    radius2=Q(r)**2
    _,bound,residue=contact.evaluate_squared(radius2)
    alt=verify_contact.monotone_height(radius2)
    assert max(bound.lo,alt.lo)<=min(bound.hi,alt.hi)
    assert bound.hi-bound.lo<Q(1,10**16)
    assert 0 in residue
    assert all(v.lo>0 for v in contact.constants()[-1].values())


def test_strict_family_obstruction_and_guard_mutations():
    raw=(Q(2,9),Q(16,9),Q(1,25))
    q=Request.create(raw,(0,0,0),stops=boundary.STOPS)
    result=families.classify(q)
    assert result["grade"]=="NO" and families.verify(q,result)
    assert families.classify(Request.create((raw[1],raw[0],raw[2]),(0,0,0),stops=boundary.STOPS)) is None
    stops=(*boundary.STOPS[:3],(-180,180),(-180,180))
    assert families.classify(Request.create(raw,(0,0,0),stops=stops)) is None
    gate=float(families.sin(15).lo)
    for ratio,expected in ((gate-1e-6,True),(gate+1e-6,False)):
        req=Request.create((Q(str(ratio)),1,Q(1,10)),(0,0,0),stops=boundary.STOPS)
        assert (families.classify(req) is not None)==expected


def test_w5_signed_lobes_critical_bound_and_outside_wrist():
    radial=families.w5_constants()[0]
    critical=degrees(asin(float(Q(1,4)/radial.lo)))
    for yaw,want in ((13,"EMPTY"),(14,"NONEMPTY"),(15,"NONEMPTY"),
                     (Q(str(critical-1e-7)),"EMPTY"),(Q(str(critical+1e-7)),"NONEMPTY")):
        assert families.w5_domain(yaw)["status"]==want
    stops=((-14,14),(-170,170),((-140,-100),(100,140)),(-165,165),(-165,165))
    for x in (Q(517,500),-Q(517,500)):
        q=Request.create((1,1,Q(1,4)),(x,0,0),stops=stops)
        result=families.classify(q)
        assert result["grade"]=="YES" and families.verify(q,result)
    wrong=Request.create((1,1,Q(1,4)),(Q(517,500),0,0),stops=(*stops[:4],(-160,165)))
    assert families.classify(wrong) is None


def test_archived_pole_preserves_exact_signed_square_ray():
    q=Request.create((Q(2,3),Q(4,3),Q(1,5)),(0,0,-Q(91,100)),stops=boundary.STOPS)
    solver=dispatch.Dispatcher("analytical")
    result=dispatch.admitted(q,solver,solver.run(q))
    assert result.receipt["grade"]=="NO"
    assert result.receipt["method"]=="signed-reflection"
    assert result.receipt["ray"]["squares"]==["0","-1","0"]
    assert verify_transport.verify(result.source,q,result.receipt,result.original)
