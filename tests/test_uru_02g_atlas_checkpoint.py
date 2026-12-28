"""Exercise the one-use checkpoint converter without touching a live study."""

import pytest

import reopen_through_02g_checkpoint as audit


def identity(stage, source, deps):
    return audit.run.seal({"stage":stage,"base":audit.run.BASE,"source":source,
                           "dependencies":deps,"workers":4,"inputs":{"kit":"physical"},
                           "numerics":{"policy":"recorded"}})


def record(root, stage, current, disposition="ACCEPT", *, proof=True):
    root.mkdir()
    (root/"proof.txt").write_text("fixed scientific receipt\n")
    value=audit.run.seal({"schema":"uru.through-02g.stage.v1","stage":stage,"identity":current,
                         "result":{"decision":disposition},"verification":proof,
                         "command":["example"],"elapsed_s":42.0,"files":audit.run.inventory(root)})
    audit.run.write(root/"stage.json",value)
    return value["sha256"]


@pytest.fixture
def fixture(tmp_path,monkeypatch):
    graph={"00":(),"H2":("00",),"H3":("H2",)}
    monkeypatch.setattr(audit.run,"DEPENDENCIES",graph)
    root=tmp_path/"study"
    stages,attempts=root/"stages",root/"attempts"
    for path in (stages,attempts):
        path.mkdir(parents=True)
    source={"scientific.py":"unchanged"}
    before={**source,audit.RUNNER:"old-runner"}
    after={**source,audit.RUNNER:"new-runner"}
    authority={"accepted":"verified inputs"}
    kit=tmp_path/"kit"
    kit.mkdir()
    ledger=kit/"SHA256SUMS"
    ledger.write_text("immutable input inventory")
    monkeypatch.setattr(audit,"KIT_LEDGER",audit.run.sha(ledger))
    old0=record(attempts/"00-original","00",identity("00",before,{}))
    new0=record(stages/"00","00",identity("00",after,{}))
    old2=record(attempts/"H2-original","H2",identity("H2",before,{"00":old0}))
    new2=record(stages/"H2","H2",identity("H2",after,{"00":new0}))
    old3=record(stages/"H3","H3",identity("H3",before,{"H2":old2}))
    def fingerprint(stage,context,parents):
        assert parents==authority
        deps={name:audit.run.stage_record(stages/name)["sha256"] for name in graph[stage]}
        return identity(stage,after,deps)

    def independently(stage,path,context):
        return (path/"proof.txt").read_text()=="fixed scientific receipt\n"

    monkeypatch.setattr(audit.run,"inputs",lambda _: authority)
    monkeypatch.setattr(audit.run,"fingerprint",fingerprint)
    monkeypatch.setattr(audit,"independent",independently)
    ctx={"output":root,"workers":4,"kit":kit,"argv":["--fixture"]}
    return ctx,stages/"H3",old3,after,new2


def test_dry_run_and_publish_retain_original_and_raw_measurements(fixture):
    ctx,origin,old,_,_=fixture
    reading=audit.adopt("H3",origin,ctx)
    assert reading["mode"]=="read-only-audit"
    assert reading["provenance"]["produced_new_science"] is False
    assert audit.run.stage_record(origin)["sha256"]==old
    adopted=audit.adopt("H3",origin,ctx,publish=True)
    history=ctx["output"]/adopted["provenance"]["retained_at"]
    assert audit.stage_receipt(history,"H3")["sha256"]==old
    assert audit.run.stage_record(origin)["files"]==audit.stage_receipt(history,"H3")["files"]
    assert adopted["current"]!=old and adopted["provenance"]["original_elapsed_s"]==42.0
    assert {row["stage"] for row in adopted["provenance"]["dependencies"]}=={"00","H2"}
    assert audit.adopt("H3",origin,ctx)["mode"]=="already-current"


def test_changed_science_is_not_adopted(fixture):
    ctx,origin,old,after,_=fixture
    after["scientific.py"]="changed"
    with pytest.raises(ValueError,match=r"H3 scientific source changed: scientific.py"):
        audit.adopt("H3",origin,ctx,publish=True)
    assert audit.run.stage_record(origin)["sha256"]==old


def test_resealed_dependency_outcome_change_is_not_adopted(fixture):
    ctx,origin,old,_,_=fixture
    dependency=ctx["output"]/"stages/H2"
    value=audit.run.stage_record(dependency)
    value["result"]["decision"]="PARTIAL"
    (dependency/"stage.json").unlink()
    audit.run.write(dependency/"stage.json",audit.run.seal({k:v for k,v in value.items() if k!="sha256"}))
    with pytest.raises(ValueError,match=r"H2 scientific files, outcome"):
        audit.adopt("H3",origin,ctx,publish=True)
    assert audit.run.stage_record(origin)["sha256"]==old


def test_false_independent_result_is_not_an_admissible_receipt(fixture,monkeypatch):
    ctx,origin,old,_,_=fixture
    monkeypatch.setattr(audit,"independent",lambda stage,*_: stage!="H3")
    with pytest.raises(ValueError,match=r"H3 did not yield an independent verification"):
        audit.adopt("H3",origin,ctx,publish=True)
    assert audit.run.stage_record(origin)["sha256"]==old


@pytest.mark.parametrize("changed", [b"....... [100%]\n8 passed in 0.40s\n",
                                     b"different assertions [100%]\n7 passed in 0.40s\n"])
def test_focused_footer_does_not_hide_different_counts_or_assertions(tmp_path,changed):
    original = b"....... [100%]\n7 passed in 0.39s\n"
    paths=[tmp_path/"original",tmp_path/"later"]
    states=[]
    for path,text in zip(paths,(original,changed),strict=True):
        path.mkdir()
        (path/audit.FOCUSED_LOG).write_bytes(text)
        states.append({"stage":"F1a","files":audit.run.inventory(path)})
    with pytest.raises(ValueError,match="test results differ"):
        audit.equal_payload(*states,"F1a",*paths)


def test_focused_footer_admits_only_elapsed_measurement_with_both_hashes(tmp_path):
    raw=b"....... [100%]\n7 passed in 0.39s\n"
    paths=[tmp_path/"original",tmp_path/"later"]
    states=[]
    for path,text in zip(paths,(raw,raw.replace(b"0.39s",b"0.47s")),strict=True):
        path.mkdir()
        (path/audit.FOCUSED_LOG).write_bytes(text)
        states.append({"stage":"F1a","files":audit.run.inventory(path)})
    decision=audit.equal_payload(*states,"F1a",*paths)
    assert decision["count"]==7 and decision["before_sha256"]!=decision["current_sha256"]
    with pytest.raises(ValueError,match="scientific files"):
        audit.equal_payload(*states,"H3",*paths)
