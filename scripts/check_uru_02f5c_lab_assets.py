#!/usr/bin/env python3
"""Mutate copies of an offline bundle and test substantive replay rejection."""
from argparse import ArgumentParser
from pathlib import Path
import json
import shutil

from build_uru_02f5c_lab import file_hash, verify
from grashof_workspace.pointing_families.uru_02f.request import encoded


def reject(path, reason):
    try:
        verify(path)
    except ValueError as problem:
        if reason not in str(problem):
            raise
        return str(problem)
    raise RuntimeError(f"accepted a resealed offline mutation at {path}")


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("scratch",type=Path)
    args=p.parse_args()
    source=args.source
    args.scratch.mkdir()
    verify(source)

    gone=args.scratch/"missing"
    shutil.copytree(source,gone)
    asset="data/P047-detail.js"
    (gone/asset).unlink()
    record=json.loads((gone/"manifest.json").read_bytes())
    del record["files"][asset]
    (gone/"manifest.json").write_bytes(encoded(record))
    bulk=reject(gone,"offline asset inventory differs")

    remote=args.scratch/"remote"
    shutil.copytree(source,remote)
    page=remote/"index.html"
    original=page.read_text()
    page.write_text(original.replace("</head>",'<script src="https://example.invalid/remote.js"></script></head>',1))
    record=json.loads((remote/"manifest.json").read_bytes())
    record["files"]["index.html"]=file_hash(page)
    (remote/"manifest.json").write_bytes(encoded(record))
    web=reject(remote,"remote dependence")

    report={"gate":"PASS","test":"M43","positive_control":"Original verified offline bundle",
            "removed":asset,"removed_resealed_result":bulk,"remote_resealed_result":web}
    (args.scratch/"receipt.json").write_bytes(encoded(report))
    print(json.dumps(report))


if __name__=="__main__":
    main()
