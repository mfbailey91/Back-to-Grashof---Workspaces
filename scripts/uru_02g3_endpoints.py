"""Build or independently replay the scoped Typical90 edge audit."""

from argparse import ArgumentParser
from pathlib import Path

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g3 import endpoints


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True, help="Verified 02G.2 run")
    parser.add_argument("--kit", type=Path, required=True, help="Extracted 02G.2 kit")
    parser.add_argument("--output", type=Path, required=True, help="Dedicated endpoint directory")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    common = args.previous.resolve(), args.kit.resolve(), output
    if not args.verify:
        for source in (*common[:2], Path(__file__).resolve().parents[1]):
            if output == source or source in output.parents:
                parser.error("Use a new output outside source and input directories")
        endpoints.generate(*common)
    for name, reader in (
        ("endpoints.json", endpoints.evaluate),
        ("regressions.json", endpoints.regression),
    ):
        value = reader(*common)
        if args.verify:
            if records.member(output, name).read_bytes() != records.encoded(value):
                raise ValueError(f"Reopened endpoint evidence differs in {name}")
        else:
            records.write(output / name, value)
        if name == "endpoints.json":
            for fmt in ("JS", "OBJ"):
                totals = [
                    sum(levels[i]["summary"][fmt]["pass"] for levels in value["cases"].values())
                    for i in range(len(value["refinement_rounds"]))
                ]
                print(fmt, "passing endpoint and probe checks across levels", totals)
        else:
            for fmt in ("JS", "OBJ"):
                successes = sum(
                    r["recovered"] for case in value.values() for r in case["controls"][fmt]
                )
                print(fmt, "prior discrepancy tips recovered", successes, "of 17")
    print("Finite regressions only. Engineering export remains held.")


if __name__ == "__main__":
    main()
