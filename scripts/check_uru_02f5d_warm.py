#!/usr/bin/env python3
"""Replay an already frozen physical pilot in a process with and without warmed caches."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from time import perf_counter,process_time

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5d import dispatch
from uru_02f5c_disk import physical,roster,sealed,store_json
from uru_02f5d_benchmark import choose


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--inputs",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--route",choices=dispatch.ROUTES,required=True)
    a=p.parse_args()
    rows=choose(roster(a.inputs,"forward"),384)
    queries=[physical(r["request"]) for r in rows]
    phases=[]
    d=dispatch.Dispatcher(a.route)
    expected=None
    for order,requests in (("cold",queries),("warm-reverse",list(reversed(queries)))):
        start,cpu=perf_counter(),process_time()
        prior=d.work.copy()
        answers={}
        for q in requests:
            accepted=dispatch.admitted(q,d,d.run(q))
            answers[q.identity]=accepted.receipt["grade"]
        if expected is None:
            expected=answers
        elif answers!=expected:
            raise ValueError("warm method changed a scientific result")
        phases.append({"conditions":order,"wall_s":perf_counter()-start,"cpu_s":process_time()-cpu,
                       "work":dict(d.work-prior),"verified":digest(answers),"counts":Counter(answers.values())})
    store_json(a.out,sealed({"route":a.route,"same_physical_pilot":len(queries),"phases":phases}))


if __name__=="__main__":
    main()
