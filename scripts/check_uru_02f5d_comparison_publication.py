#!/usr/bin/env python3
"""Reopen resealed balanced comparisons and reject false publication inputs."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from build_uru_02f5d_mesh_atlas import admit_balanced, process
from check_uru_02f5d_comparisons import mutation_checks
from project_uru_02f5c import project
from uru_02f5b_spatial import read_json, seal, write


def rejected(operation, allowed):
    try:
        operation()
    except (ValueError, KeyError) as exc:
        if any(text in str(exc) for text in allowed):
            return {"result":"REJECTED","detail":str(exc)}
        raise
    raise ValueError("mutated evidence unexpectedly passed")


def run(parent, physical, results, output):
    incoming=parent/"inputs/physical/windows.json"
    windows=read_json(incoming)
    sibling=read_json(physical/"windows.json")
    report={}
    with TemporaryDirectory() as name:
        scratch=Path(name)
        for label,replacement in (("append",windows+sibling),("substitute",windows[:-1]+sibling[:1])):
            mixed=scratch/(label+".json")
            write(mixed,replacement)
            args=SimpleNamespace(windows=mixed,registry=parent/"inputs/registry")
            report["M44-"+label]=rejected(lambda:project(args,scratch/"ignored"),
                ("unrecognized or repeated spatial registration","unrecognized window","lattice parameters differ"))

        rows=read_json(results/"balanced.json")["rows"]
        narrow=next(r for r in rows if r["id"]=="B10-S90")
        wide=next(r for r in rows if r["id"]=="B10-S180")
        masks=scratch/"balanced_masks"
        masks.mkdir()
        copy=read_json(results/"balanced_masks"/(wide["grid"]+".json"))
        fake={**copy,"profile":narrow["id"]}
        fake.pop("sha256")
        fake=seal(fake)
        write(masks/(narrow["grid"]+".json"),fake)
        mutant={**narrow,"cohort":"balanced","grid_sha256":fake["sha256"]}
        report["M46"]=rejected(lambda:process((mutant,{"output":scratch,"balanced_masks":masks})),
                               ("balanced exact center authority does not match ordered profile",))

        fake_path=masks/(narrow["grid"]+".json")
        fake_path.unlink()
        for path in (results/"balanced_masks").iterdir():
            if path!=results/"balanced_masks"/fake_path.name:
                (masks/path.name).symlink_to(path)
        (scratch/"controls.json").symlink_to(results/"controls.json")
        source=read_json(results/"balanced_masks"/fake_path.name)
        source.pop("sha256")
        # A resealed packet claims numerical evaluation as its evidence authority.
        # Existing verification must reject even if values happen to agree.
        source["authority"]["reader"]="unrounded float proposal"
        source=seal(source)
        write(fake_path,source)
        report["M49"]=rejected(lambda:mutation_checks(physical,incoming,scratch),
                               ("numerical preview was promoted",))
        reverse=scratch/"reverse_masks"
        reverse.mkdir()
        for path in (results/"reverse_masks").iterdir():
            (reverse/path.name).symlink_to(fake_path if path.name==fake_path.name else path)
        index=read_json(results/"balanced.json")
        index.pop("sha256")
        next(row for row in index["rows"] if row["id"]==narrow["id"])["grid_sha256"]=source["sha256"]
        mutant_index=scratch/"balanced.json"
        write(mutant_index,seal(index))
        replay=SimpleNamespace(physical=physical, forward=masks, reverse=reverse,
                               balanced=mutant_index, independent=results/"independent.json", output=scratch/"mutation.json")
        report["M49-cold-replay"]=rejected(lambda:admit_balanced(replay),
                                           ("cold results differ from independent physical regeneration",))
    write(output,seal({"gate":"PASS","checks":report}))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Replay altered comparison publication inputs")
    for key in ("parent","physical","results","out"):
        parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    run(args.parent,args.physical,args.results,args.out)
