"""Reopen every signed near-turn addendum packet against the immutable G1 roster."""
from fractions import Fraction as Q
from pathlib import Path
from sys import argv

from grashof_workspace.pointing_families.uru_02f3.directions import verify_heading
from grashof_workspace.pointing_families.uru_02f5f import baseline as io
from grashof_workspace.pointing_families.uru_02f5g.scope import admits


def verify(g1,archive):
    physical=io.reopen(io.read(g1/"physical-roster.json"))
    models={row["physical_id"]:admits(row["physical"]) for row in physical["sweep"]}
    pending={}
    for row in io.read_stream(g1/"points.jsonl.gz"):
        if row["combined"]=="OPEN":
            identity=row["request"]
            if identity in pending:
                raise ValueError("duplicate original analytical OPEN")
            pending[identity]=io.reopen(row)
    packet=io.reopen(io.read(archive))
    if packet["count"]!=len(packet["rows"]) or packet["count"]!=len(pending):
        raise ValueError("missing original OPEN in proposed supplement")
    decisive=0
    for row in packet["rows"]:
        io.reopen(row)
        prior=pending.pop(row["request"],None)
        if (prior is None or row["origin"]!=prior["sha256"] or row["physical_id"]!=prior["physical_id"]
                or row["tip"]!=prior["tip"]):
            raise ValueError("near-turn receipt has a different exact physical identity")
        model=models[row["physical_id"]]
        request=model.query(tuple(map(Q,row["tip"])))
        attempt=row["attempt"]
        if (row["grade"]!="NO" or attempt is None or row["disk_retry"] is not None
                or attempt["proof"]["strict_status"]!="NO"
                or not verify_heading(request,attempt["ray"],attempt["proof"])):
            raise ValueError("a near-turn grade lacks a strict exact heading")
        decisive+=1
    if pending or packet["strict_no"]!=decisive or packet["disk_yes"]!=0:
        raise ValueError("there is no admitted exact accounting for the near-turn supplement")
    return decisive


if __name__=="__main__":
    g1,archive=map(Path,argv[1:])
    print("Verified near-turn strict NO:",verify(g1,archive))
