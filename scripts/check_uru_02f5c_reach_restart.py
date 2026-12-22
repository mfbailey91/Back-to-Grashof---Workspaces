#!/usr/bin/env python3
"""Cause a real worker to terminate during a reach shard and verify exact recovery."""
from argparse import ArgumentParser, Namespace
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
import multiprocessing as mp
from os import _exit
import json

import uru_02f5c_reach as reach


def interrupted(data):
    group, folder, _, _ = data
    path, _, _ = reach.files(folder, group["key"])
    path.with_name(path.stem+".writing.npz").write_bytes(b"interrupted")
    _exit(91)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--windows",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    opts = parser.parse_args()
    # The local fault process inherits only one monkeypatch. The real solver
    # and verifier run immediately afterward with the original implementation.
    mp.set_start_method("fork")
    opts.out.mkdir()
    run = opts.out/"run"
    original = reach.visit
    args = Namespace(windows=opts.windows,out=run,reverse=False,window="W5-14-lens",
                     run_nonce="fault-injection-not-a-production-run",workers=1,resume=False)
    reach.visit = interrupted
    try:
        reach.solve(args)
    except BrokenProcessPool:
        pass
    else:
        raise ValueError("interrupted worker was erroneously accepted")
    reach.visit = original
    if (run/"manifest.json").exists() or len(list(run.glob("*.writing.npz")))!=1:
        raise ValueError("no unsealed interrupted bytes to test")
    args.resume = True
    reach.solve(args)
    if len(list(run.glob("*.writing.npz.partial")))!=1:
        raise ValueError("recovery did not preserve interrupted bytes")
    report_path = opts.out/"readback"
    reach.verify(Namespace(windows=opts.windows,run=run,out=report_path,workers=1))
    report = json.loads((report_path/"manifest.json").read_bytes())
    assert report["totals_distinct"] == {"Y":3549}
    print(json.dumps({"gate":"PASS","interruption":"worker exit after partial bytes before seal",
                      "reopened":report["totals_distinct"],"retained_interrupted_bytes":True}))


if __name__=="__main__":
    main()
