"""Safe ZIP readers and recovery for the frozen parent and successor."""
from pathlib import Path, PurePosixPath
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .dependencies import ledger


def entries(archive):
    names = {}
    for item in archive.infolist():
        name = item.filename
        path = PurePosixPath(name)
        if (name in names or name != path.as_posix() or path.is_absolute() or
            ".." in path.parts or "\\" in name or not path.parts or item.is_dir() or
            item.external_attr >> 28 == 10):
            raise ValueError(f"duplicate or unsafe archive member: {name}")
        names[name] = item
    return names


def recover(archive, destination, *, member_map=None):
    destination.mkdir(parents=True, exist_ok=True)
    members = entries(archive)
    member_map = member_map if member_map is not None else {name: name for name in members}
    for old, relative in member_map.items():
        target = destination / relative
        if not target.resolve().is_relative_to(destination.resolve()) or target.exists():
            raise ValueError(f"overlapping extraction: {relative}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(members[old]) as inp, target.open("xb") as out:
            copyfileobj(inp, out)


def historical(parent, destination, pins):
    release = parent / "stages/02G.release/inputs"
    with ZipFile(release / "Through_02G_Kit.zip") as archive:
        recover(archive, destination / "kit")
    with ZipFile(release / "Parent_Evidence.zip") as archive:
        recover(archive, destination)
    for name, expected in pins["parent_ledgers"].items():
        from .records import sha
        if sha(destination / name / "SHA256SUMS") != expected:
            raise ValueError(f"historical ledger pin differs: {name}")
        ledger(destination / name)
