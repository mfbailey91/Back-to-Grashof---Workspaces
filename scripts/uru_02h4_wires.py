#!/usr/bin/env python3
"""Export and audit transferred Typical90 wires with the 02H.3 geometry reader."""

from pathlib import Path

import uru_02h3_wires as common

from grashof_workspace.pointing_families.uru_02f5e.registry import make_profile, physical_id
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g3.endpoints import ROSTER

STAGE = "02H.4"


def read_scope(case, models, digest):
    row = models[case]
    physical = make_profile(row["ordered_lengths"], row["literal_stops_deg"])
    identity = physical_id(physical)
    if identity != row["physical_id"]:
        raise ValueError(f"detached transfer model: {case}")
    return common.WireScope(STAGE, case, identity, digest)


def main():
    parser = common.command_parser(STAGE, __doc__)
    parser.add_argument("--case", required=True, choices=sorted(ROSTER))
    parser.add_argument("--models", type=Path, required=True)
    args = parser.parse_args()
    scope = read_scope(args.case, records.read(args.models), records.sha(args.models))
    common.execute(parser, args, scope=scope)


if __name__ == "__main__":
    main()
