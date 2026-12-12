"""Run confirmation workers from authenticated bytes, independent of the checkout."""

import hashlib
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import cast

from ..spatial_fourbar_solver.pilot_checkpoint import StalePilotCheckpointError, _atomic_write_bytes

SOURCE = "worker-source.json"
CONFIG = "solver-config.json"
OBSERVATION = "worker-observation.json"

# Python isolated mode excludes the checkout and PYTHONPATH. Project modules
# load from the same in-memory snapshot whose digest was checked below.
BOOTSTRAP = """
import hashlib
import importlib.abc
import importlib.util
import json
import platform
import sys
from pathlib import Path

root, expected_text, input_name, output_name = sys.argv[1:]
root, input_path, output = Path(root), Path(input_name), Path(output_name)
expected = json.loads(expected_text)
observed = {}

def write(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    temporary.replace(path)

try:
    source = (root / "worker-source.json").read_bytes()
    config = (root / "solver-config.json").read_bytes()
    row = json.loads(input_path.read_bytes())
    import numpy
    import scipy
    observed = {
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "solver_config_sha256": hashlib.sha256(config).hexdigest(),
        "input_sha256": hashlib.sha256(json.dumps(
            row, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()).hexdigest(),
        "bootstrap_sha256": hashlib.sha256(
            sys.orig_argv[sys.orig_argv.index("-c") + 1].encode()
        ).hexdigest(),
        "runtime": {
            "python": platform.python_version(), "platform": platform.platform(),
            "numpy": numpy.__version__, "scipy": scipy.__version__,
        },
    }
    if observed != expected:
        raise ValueError("worker source, solver config, input, bootstrap or runtime mismatch")
    if any(name == "grashof_workspace" or name.startswith("grashof_workspace.")
           for name in sys.modules):
        raise ValueError("project code was loaded before frozen source verification")
except (OSError, ImportError, ValueError) as error:
    write(output, {"status": "producer_mismatch", "observed_producer": observed,
                   "reason": str(error)})
    sys.exit(0)

modules = json.loads(source)

class FrozenCode(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        if name != "grashof_workspace" and not name.startswith("grashof_workspace."):
            return None
        base = name.replace(".", "/")
        package = base + "/__init__.py" in modules
        key = base + ("/__init__.py" if package else ".py")
        if key not in modules:
            raise ModuleNotFoundError(f"Frozen producer has no module {name}", name=name)
        return importlib.util.spec_from_loader(name, self, origin=key, is_package=package)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        key = module.__spec__.origin
        exec(compile(modules[key], "frozen:" + key, "exec"), module.__dict__)

sys.meta_path.insert(0, FrozenCode())
if row.get("protocol") == "pa04-reciprocal-development-v1":
    from grashof_workspace.parameter_atlas.uuru_pa04 import worker as _worker
else:
    from grashof_workspace.parameter_atlas.uuru_pilot import _worker

write(output.parent / "worker-observation.json", observed)
_worker(input_path, output, row=row, config_bytes=config, observed_producer=observed)
"""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_bytes(repo: Path) -> bytes:
    root = repo / "src"
    return json.dumps(
        {
            path.relative_to(root).as_posix(): path.read_bytes().decode("utf-8")
            for path in sorted((root / "grashof_workspace").rglob("*.py"))
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def identity(source: bytes) -> dict[str, str]:
    return {"source_sha256": _sha(source), "bootstrap_sha256": _sha(BOOTSTRAP.encode())}


def preserve(path: Path, contents: bytes) -> None:
    if path.exists():
        if path.read_bytes() != contents:
            raise StalePilotCheckpointError(f"Frozen producer bytes differ: {path}")
    else:
        _atomic_write_bytes(path, contents)


def expected(manifest: Mapping[str, object], input_sha: str) -> dict[str, object]:
    producer = cast(Mapping[str, object], manifest["producer"])
    return {
        **cast(Mapping[str, str], manifest["frozen_worker"]),
        "solver_config_sha256": producer["solver_config_sha256"],
        "runtime": producer["runtime"],
        "input_sha256": input_sha,
    }


def command(producer_dir: Path, observation: Mapping[str, object]) -> tuple[str, ...]:
    return (
        sys.executable,
        "-I",
        "-B",
        "-c",
        BOOTSTRAP,
        str(producer_dir),
        json.dumps(observation, sort_keys=True),
    )
