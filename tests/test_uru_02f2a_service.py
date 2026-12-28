"""Grid job registration is scoped to a running calculation."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from threading import Lock
from types import SimpleNamespace

import pytest

from grashof_workspace.pointing_families.uru_02f2.engine import Engine


SERVER_PATH = Path(__file__).resolve().parents[1]/"scripts"/"serve_uru_02f2.py"
SPEC = spec_from_file_location("serve_uru_02f2", SERVER_PATH)
SERVICE = module_from_spec(SPEC)
SPEC.loader.exec_module(SERVICE)
GRID = SERVICE.API + "grid"
REQUEST = {
    "abc": [1., 1., .25], "axis": "x", "offset": 0., "n": 27,
    "revision": 2, "numeric": "binary64", "start": 0, "count": 1,
    "job": "following-chunk",
}


def test_next_chunk_can_use_the_same_job_as_soon_as_the_reply_starts():
    server = SimpleNamespace(engine=Engine(), bank=None, jobs={}, job_lock=Lock())
    seen = []

    def reply(status, value):
        assert status == 200
        assert value["revision"] == REQUEST["revision"]
        assert value["job"] == REQUEST["job"]
        assert value["canceled"] is False
        seen.append(value["start"])
        if value["start"] == 0:
            SERVICE.LaboratoryHandler.solve(handler, GRID, {**REQUEST, "start": 1})

    handler = SimpleNamespace(server=server, reply=reply)
    SERVICE.LaboratoryHandler.solve(handler, GRID, REQUEST)
    assert seen == [0, 1]
    assert not server.jobs


def test_grid_calculation_failure_releases_the_job():
    server = SimpleNamespace(engine=Engine(), bank=None, jobs={}, job_lock=Lock())
    calls = []
    handler = SimpleNamespace(server=server, reply=lambda status, _: calls.append(status))
    with pytest.raises(ValueError, match="invalid grid chunk"):
        SERVICE.LaboratoryHandler.solve(handler, GRID, {**REQUEST, "count": 0})
    assert not server.jobs
    SERVICE.LaboratoryHandler.solve(handler, GRID, REQUEST)
    assert calls == [200]
