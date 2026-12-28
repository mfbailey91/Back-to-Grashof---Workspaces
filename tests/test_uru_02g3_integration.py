"""End to end checks for the review's false acceptances and false exclusions."""
import copy
import gzip
import itertools
import json
import os
import shutil
import subprocess
from fractions import Fraction as Q
from pathlib import Path

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5e import typical_verify, typical_verify_grid
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS, profile
from grashof_workspace.pointing_families.uru_02g2 import (
    gallery_stage,
    point_stage,
    point_timing,
    records,
)
from grashof_workspace.pointing_families.uru_02g2.sections import typical
from grashof_workspace.pointing_families.uru_02g3 import point_query as query
from grashof_workspace.pointing_families.uru_02g3 import signed_refinement as signed


@pytest.fixture(scope="module")
def prior():
    if not os.getenv("URU02G2_TEST_RUN"):
        pytest.skip("requires the frozen 02G.2 handoff")
    return Path(os.environ["URU02G2_TEST_RUN"])/"stages"


def paired(prior, cohort):
    with gzip.open(prior/f"D02/{cohort}-candidate.jsonl.gz") as a, \
            gzip.open(prior/f"D02/{cohort}-comparison.jsonl.gz") as b:
        yield from zip(map(json.loads, a), map(json.loads, b), strict=True)


def test_dispatch_stays_on_the_verified_side_of_contact(monkeypatch):
    physical = profile(ARMS["06"], (180, 150, 150))
    monkeypatch.setattr(point_stage, "_narrow", lambda *_: pytest.fail("unexpected fallback"))
    for sign in (-1, 1):
        for r, answer in (("1.267634", "NO"), ("1.267635", "YES")):
            p = [Q(r)*sign, 0, 0]
            packet = query.solve(physical, p)
            assert packet["method"] == "double-wrist-strip"
            assert query.read(physical, p, packet) == answer
            with pytest.raises(ValueError):
                query.read(physical, [Q(r)*sign, 1, 0], packet)
    other = profile(ARMS["06"], (179, 150, 150))
    assert query.chart(other, ["1.267635", 0, 0])[0] == "OPEN"
    with pytest.raises(ValueError):
        query.read(other, p, packet)
    wrong = copy.deepcopy(physical)
    wrong["stops_deg"][5] = ["0", "0"]
    with pytest.raises(ValueError):
        query.chart(wrong, p)


def test_cleared_cap_and_prior_route():
    p = ["-.894", "0", ".86"]
    wide = profile(ARMS["02"], (170, 150, 165))
    assert query.chart(wide, p)[:2] == ("YES", "arm02-clear-cap")
    other = profile(ARMS["02"], (170, 165, 150))
    packet = query.solve(other, [0, 0, 0])
    assert packet["prior"] and query.read(other, [0, 0, 0], packet) == "NO"


def test_against_both_readers_on_contacts_and_adjacent_ticks(prior):
    cases = records.read(prior/"D09/atlas/atlas.json")["cases"]
    count = 0
    for arm in ("01", "02", "03", "06", "10"):
        physical = next(row["physical"] for row in cases if row["case"] == arm+"-typical90")
        chart = typical.bind(physical)
        a, b, c = chart.lengths
        contacts = set()
        for i in range(1, 41):
            for j in range(i):
                t = Q(j, i)
                p = (-(b-c)*(1-t*t)/(1+t*t), Q(0), a+2*t*(b-c)/(1+t*t))
                if sum(k*k for k in p) >= chart.lower.hi**2 and all((10**8*k).denominator == 1 for k in p):
                    contacts.add(p)
        count += len(contacts)
        for p in contacts:
            assert typical.classify(chart, p) == typical_verify.read_point(physical, p)[1] == "YES"
        for d in (10**8, 3*10**8, 10**10):
            grid = np.array([[int(x*d)+dx, 0, int(z*d)] for x, _, z in sorted(contacts)
                             for dx in (-1, 0, 1)], dtype=np.int64)
            grades = typical.float_prediction(chart, grid, d)
            exact = [ord(typical.classify(chart, tuple(Q(int(k), d) for k in xyz))[0]) for xyz in grid]
            assert list(grades) == exact
            if d < 10**10:
                assert np.array_equal(grades, typical_verify_grid.read_grid(physical, grid, d)[1])
    assert count == 43


@pytest.mark.parametrize("arm, expected", [("06", "NO"), ("10", "YES")])
def test_signed_strips_have_full_physical_covers(arm, expected):
    result = signed.certify(arm)
    slabs = result["subintervals_and_strict_margins"]
    assert result["grade"] == expected
    assert [slabs[0][0], slabs[-1][1]] == result["x"]
    assert all(l[1] == r[0] for l, r in itertools.pairwise(slabs))
    assert all(Q(v) > 0 for _, _, v in slabs)
    a, b = map(Q, result["x"])
    assert signed.agrees([(a-1, b+1)], result) == (expected == "YES")
    assert signed.agrees([(a, b)], result) is False


def test_missing_confirmation_for_shoulder(prior):
    dropped = 0
    for receipt, ref in paired(prior, "c03"):
        job = point_stage._job(receipt["task"])
        point_stage._read_shoulder((job, receipt, ref))
        if "retry" in ref:
            del ref["retry"]
            with pytest.raises(ValueError, match="retries"):
                point_stage._read_shoulder((job, receipt, ref))
            dropped += 1
    assert dropped == 12


def test_fresh_policy_rejects_reindexed_channel_swap_and_wrong_budget(prior):
    rejected = 0
    for row, blind in paired(prior, "fresh"):
        raw = row["candidate"]
        if raw["analytical"]["grade"] != "OPEN" or raw["combined"] != "YES":
            continue
        job = point_stage._job(row["task"])
        assert point_stage._read_narrow((job, row, blind))[2] == "YES"
        for mode in ("swap", "budget"):
            changed = copy.deepcopy(row)
            base = changed["candidate"]
            if mode == "swap":
                base["supplemental"] = base["first"]
                base["first"] = {"grade": "OPEN", "method": "no-strict-directed-proof"}
            else:
                disk = base["first"]["proof"]
                disk["work_budget"] = 120000
                disk["sha256"] = records.digest({k: v for k, v in disk.items() if k != "sha256"})
            for part in (base, changed):
                part["sha256"] = records.digest({k: v for k, v in part.items() if k != "sha256"})
            with pytest.raises(ValueError, match="channel order"):
                point_stage._read_narrow((job, changed, blind))
        rejected += 1
    assert rejected == 87


def test_serial_cost_includes_hybrid_setup(prior):
    checked = 0
    with gzip.open(prior/"D02/timings.jsonl.gz") as stream:
        for trial in map(json.loads, stream):
            for data in trial["measurements"].values():
                point_timing.require_serial_cost(data)
            data = trial["measurements"]["hybrid"]
            label, prep = next(iter(data["preparation"].items()))
            batch = next(b for b in data["batches"] if b["name"] == label)
            batch["wall_s"] -= prep["producer_s"] + prep["readback_s"]
            with pytest.raises(ValueError, match="serial wall"):
                point_timing.require_serial_cost(data)
            checked += 1
    assert checked


def test_downloads_reopen_against_the_requested_task_and_mesh(tmp_path, prior):
    base = prior/"D09"
    atlas = base/"atlas"
    shutil.copytree(base/"browser", tmp_path/"browser")
    shutil.copyfile(base/"browser.json", tmp_path/"browser.json")
    gallery_stage.checked_browser(tmp_path, atlas)
    wire = tmp_path/"browser/downloaded"
    def reject(name, data, reason):
        original = (wire/name).read_bytes()
        (wire/name).write_bytes(data)
        records.write(tmp_path/"browser/downloaded.json", records.inventory(wire))
        with pytest.raises(ValueError, match=reason):
            gallery_stage.checked_browser(tmp_path, atlas)
        (wire/name).write_bytes(original)

    point = records.read(wire/"point.json")
    model = next(i for i in records.read(atlas/"atlas.json")["cases"] if i["case"] == "10-narrow")
    other = next(i["pose"] for i in model["inspections"] if i["p"] == ["-23117/100000","0","-111111/100000"]
                 and i.get("pose") and i["pose"]["q_deg"][2] < 0)
    point["pose"].update({k: other[k] for k in ("q_deg", "tip", "tool_axis")})
    reject("point.json", json.dumps(point).encode(), "detached")
    reject("section.csv", (wire/"section.csv").read_bytes().splitlines(True)[0], "CSV")
    # Even a newly recomputed internal digest must not legitimize invented geometry.
    script = """const d=JSON.parse(require('fs').readFileSync(0,'utf8'));delete d.sha256;
    d.sections.FL.geometry.segments.pop();
    d.sha256=require('crypto').createHash('sha256').update(JSON.stringify(d)).digest('hex');
    process.stdout.write(JSON.stringify(d));"""
    modified = subprocess.check_output(["node", "-e", script], input=(wire/"section.json").read_bytes())
    reject("section.json", modified, "intersections")


def test_empty_atlas_cases_and_conflict(prior):
    src = Path(__file__).resolve().parents[1]/gallery_stage.WEB/"atlas.js"
    subprocess.run(["node", "-e", r"""
    const fs=require("fs"),assert=require("node:assert/strict");
    const src=fs.readFileSync(process.argv[1],"utf8");
    const atlas=JSON.parse(fs.readFileSync(process.argv[2],"utf8"));
    const start=src.indexOf("  function asNumber(");
    const end=src.indexOf("    if(!selected||selected.case!==row.case||tick!==queryEpoch)",start);
    assert.ok(start>0&&end>start);
    const query=new Function("selected","xyz",src.match(/  const norm=.*;/)[0]+
        "\nlet queryEpoch=0,position,selectedRay;\n"+src.slice(start,end)+
        "return {reach,full};} return query(xyz);");
    (async()=>{
        const cases=atlas.cases.filter(r=>r.layers.FL.qualification==="exact-empty");
        assert.equal(cases.length,16);
        for(const row of cases){
            const p=["123457/1000000","1/1000","1/1000"];
            assert.equal((await query(row,p)).full,"NO");
            row.positions=[{p,full:"YES",reach:"YES"}];
            assert.equal((await query(row,p)).full,"CONFLICT");
            row.positions=[]; row.layers.FL.physical_id="wrong";
            assert.equal((await query(row,p)).full,"OPEN");
        }
    })().catch(e=>{console.error(e);process.exitCode=1});
    """, str(src), str(prior/"D09/atlas/atlas.json")], check=True)



def test_swap_wrist_limit_while_reach_stays_yes():
    from scripts.uru_02g3_query import answer
    for z in (".86", "-.86"):
        for stops, full in [((170, 150, 150), "NO"), ((170, 165, 150), "NO"), ((170, 150, 165), "YES")]:
            result = answer("02", stops, ["-.894", "0", z])
            assert result["full_pointing"] == full and result["reach"] == "YES"
            if full == "NO":
                assert result["reach_basis"] == "verified-heading"


def test_fresh_chords_have_certified_roots(prior):
    from scripts.uru_02g3_holdout import DEPTHS, chord
    cases = records.read(prior/"D09/atlas/atlas.json")["cases"]
    for arm in ("01", "02", "06"):
        physical = next(row["physical"] for row in cases if row["case"] == arm+"-typical90")
        a, b, c = map(Q, physical["abc"])
        for sign in (-1, 1):
            for depth in DEPTHS:
                p, q, _, brackets = chord(physical, Q(-71,1000), depth, sign)

                def residual(t, p=p, q=q, sign=sign, a=a, b=b, c=c):
                    x, y, z = [i+(j-i)*t for i, j in zip(p, q)]
                    return x*x + y*y + (z-sign*a)**2 - (b-c)**2

                assert brackets[0][1] < brackets[1][0]
                for lo, hi in brackets:
                    assert 0 <= hi-lo <= Q(1, 10**9)
                    assert residual(lo)*residual(hi) <= 0
