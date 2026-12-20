#!/usr/bin/env python3
"""Regenerate and bind the original challenge draw outside candidate solving."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import subprocess
import sys

from uru_02f5b_spatial import checked_seal, file_hash, read_json, seal, write

STRATA = {"lost-direction neighborhoods", "P155 transition", "P047 and P155 contacts",
          "asymmetric wrists", "W controls", "ordered geometry and alternate bands"}


def reopen(generator, freeze, physical, audit):
    method=read_json(freeze)
    claimed=read_json(audit)
    if not checked_seal(method) or method["design_files"]["generator"]!=file_hash(generator):
        raise ValueError("draw generator differs from the frozen design")
    if (set(claimed)!={"mode","seed","inputs_sha256","manifest_sha256","strata"}
            or claimed["mode"]!="post-freeze draw" or claimed["manifest_sha256"]!=file_hash(freeze)
            or type(claimed["seed"]) is not str or not re.fullmatch("[0-9a-f]{32}",claimed["seed"])
            or Counter(claimed["strata"])!=dict.fromkeys(STRATA,16)
            or claimed["inputs_sha256"]!=file_hash(physical)):
        raise ValueError("draw seed, immutable physical bytes or six strata do not bind the manifest")
    with TemporaryDirectory(prefix="uru-5d-draw-replay-") as temporary:
        output=Path(temporary)/"regenerated"
        subprocess.run([sys.executable,"-IB",str(generator.resolve()),"--freeze",str(freeze.resolve()),
                        "--out",str(output),"--replay-seed",claimed["seed"]],check=True)
        regenerated=read_json(output/"audit.json")
        both={**claimed,"mode":"replay"}
        if (regenerated!=both or (output/"physical.json").read_bytes()!=physical.read_bytes()):
            raise ValueError("seed replay differs from ordered physical bytes or corresponding strata")
    return seal({"schema":"uru.02f5d.challenge-retrospective.v1","gate":"PASS",
                 "draw":file_hash(audit),"freeze":file_hash(freeze),"generator":file_hash(generator),
                 "physics":file_hash(physical),"stratum_counts":Counter(claimed["strata"]),
                 "count":96,"seed_replayed":claimed["seed"]})


def main():
    parser=ArgumentParser(description=__doc__)
    for name in ("generator","freeze","physical","audit","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    write(args.out,reopen(args.generator,args.freeze,args.physical,args.audit))


if __name__=="__main__":
    main()
