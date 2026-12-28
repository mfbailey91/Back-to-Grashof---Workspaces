"""Open only the required members of the authenticated 02G source inputs."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from . import records


RELEASES = (
    "release5e/prepared/registry.json",
    "release5f/topology/topology_package.json",
    "release5f/baseline/registrations.jsonl.gz",
    "release5f/baseline/reference-labels.jsonl.gz",
)
CONTRACTS = ("contracts/holdouts.json",)


@contextmanager
def open_inputs(context):
    archive_dir = context.parent / "stages/02G.release/inputs"
    pins = records.read(context.kit / "contracts/parent.json")["archives"]
    with TemporaryDirectory(prefix="uru-02g1-point-inputs-") as temporary:
        scratch = Path(temporary)
        for name, members, destination in [
            ("Parent_Evidence.zip", RELEASES, scratch),
            ("Through_02G_Kit.zip", CONTRACTS, scratch / "kit"),
        ]:
            archive_path = archive_dir / name
            if records.sha(archive_path) != pins[f"inputs/{name}"]:
                raise ValueError(f"historical point authority changed: {name}")
            with ZipFile(archive_path) as archive:
                for path in members:
                    if archive.namelist().count(path) != 1:
                        raise ValueError(f"ambiguous archive entry: {path}")
                    target = destination / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(path))
        yield {"release5e": scratch / "release5e", "release5f": scratch / "release5f",
               "kit": scratch / "kit", "workers": context.workers, "output": context.parent}
