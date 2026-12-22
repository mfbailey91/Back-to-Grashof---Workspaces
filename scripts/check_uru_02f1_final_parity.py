"""Check full repeated runs and the saved one-worker final sample shards."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def index(root):
    rows=read(root/"candidates.json")
    seal=read(root/"seal.json")
    if digest(rows)!=seal["candidates_sha256"]:
        raise ValueError("bad candidate seal")
    return {r["id"]:digest(r) for r in rows}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    root=a.run
    main=root/"fresh-final"
    base=index(main/"candidates")
    other=index(root/"final-reverse")
    if base!=other:
        raise ValueError("final four-worker reversal changed the records")
    score=read(main/"score.json")
    if (main/"score.json").read_bytes()!=(root/"final-serial-score.json").read_bytes():
        raise ValueError("one-worker independent readback changed the score")
    independent=[row["receipt_sha256"] for row in score["rows"] if row.get("receipt_sha256")]
    inputs=read(main/"requests.json")
    expect={row["id"]:(row["population"],row["block"]) for row in read(main/"scoring/expected.json")}
    serial=root/"final-serial"
    registration=read(serial/"registration.json")
    step=registration["shard_size"]
    checked={}
    strata=Counter()
    for f in sorted((serial/"shards").glob("*.json")):
        i=int(f.stem)
        shard=read(f)
        if digest(inputs[i*step:(i+1)*step])!=shard["input_sha256"] or digest(shard["records"])!=shard["sha256"]:
            raise ValueError("final serial checkpoint hash changed")
        for row in shard["records"]:
            name=row["id"]
            if name in checked or base[name]!=digest(row):
                raise ValueError("final serial candidate changed")
            checked[name]=True
            strata["/".join(expect[name])]+=1
    if len(strata)!=24 or len(checked)<1024:
        raise ValueError("final one-worker supplement omits a registered stratum")
    report={"schema":"uru.02f1.repaired-parity.v1","gate":"PASS",
            "full_reverse_four_worker_rows":len(other),"full_independent_one_worker_readbacks":len(independent),
            "one_worker_candidate_rows":len(checked),"one_worker_full":len(checked)==len(base),
            "serial_candidate_counts":dict(sorted(strata.items())),"changed":0}
    with a.output.open("xb") as f:
        f.write(canonical(report))
    print(json.dumps(report))


if __name__=="__main__":
    main()
