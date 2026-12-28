"""Versioned physical URU full-pointing lattices with exact indexing."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from fractions import Fraction
from math import prod

from ..uru_02f.request import Request, digest, encoded
from ..uru_02f1.request import physical_input
from ..uru_02f2.engine import Grid, position_input
from ..uru_02f3.full import VERSION as POINTWISE_VERSION
from ..uru_02f3.full import FullPolicy

SCHEMA = "uru.02f4.lattice.v1"
XYZ = "xyz"


def exact_axis(endpoints, n):
    if not isinstance(endpoints, (tuple, list)) or len(endpoints) != 2:
        raise ValueError("a local axis requires its two rational endpoints")
    if not all(type(value) in {int, str} for value in endpoints):
        raise ValueError("local lattice coordinates are exact rational scalars")
    first, last = map(Fraction, endpoints)
    if first >= last:
        raise ValueError("a local lattice axis must increase")
    return tuple(str(first + index * (last - first) / (n - 1)) for index in range(n))


@dataclass(frozen=True)
class Lattice:
    registration: dict
    policy: FullPolicy
    input: dict
    template: Request
    kind: str
    variable: tuple[str, ...]
    axes: dict
    fixed: dict
    native: Grid | None

    @classmethod
    def create(cls, registration, policy=None):
        policy = FullPolicy() if policy is None else policy
        if not isinstance(registration, dict) or set(registration) - {
            "abc",
            "angles",
            "stops",
            "axis",
            "numeric",
            "n",
            "span",
            "offset",
            "kind",
            "endpoints",
        }:
            raise ValueError("unexpected physical grid registration fields")
        kind = registration.get("kind", "canonical")
        if kind == "canonical":
            if "endpoints" in registration:
                raise ValueError(
                    "canonical lattices use the inherited center convention"
                )
            native = Grid.create(registration)
            variable = tuple(x for x in XYZ if x != native.axis)
            axes = {x: native.values for x in variable}
            fixed = {} if native.axis == "volume" else {native.axis: native.offset}
            source = native.source
        elif kind in {"endpoint-plane", "axial-sweep"}:
            native = None
            if set(registration) & {"span", "numeric"}:
                raise ValueError(
                    "endpoints declare their own exact coordinate representation"
                )
            n, axis = registration["n"], registration["axis"]
            limit = 4097 if kind == "axial-sweep" else 1025
            if type(n) is not int or not 2 <= n <= limit or axis not in tuple(XYZ):
                raise ValueError("invalid exact lattice sampling")
            variable = (
                (axis,) if kind == "axial-sweep" else tuple(x for x in XYZ if x != axis)
            )
            endpoints = registration["endpoints"]
            if not isinstance(endpoints, dict) or set(endpoints) != set(variable):
                raise ValueError("local endpoint axes do not match the lattice")
            axes = {x: exact_axis(endpoints[x], n) for x in variable}
            offset = registration.get("offset", "0")
            if type(offset) not in {int, str}:
                raise ValueError("local offset is an exact rational scalar")
            if kind == "axial-sweep" and Fraction(offset):
                raise ValueError("axial sweeps pass through the physical origin")
            fixed = {x: str(Fraction(offset)) for x in XYZ if x not in variable}
            source = position_input(
                {
                    **{
                        key: registration[key]
                        for key in ("abc", "stops", "angles")
                        if key in registration
                    },
                    "p": ["0", "0", "0"],
                }
            )
        else:
            raise ValueError("unrecognized lattice kind")
        template = physical_input(source)
        stable_input = {key: source[key] for key in ("abc", "stops", "angles")}
        return cls(
            registration,
            policy,
            stable_input,
            template,
            kind,
            variable,
            axes,
            fixed,
            native,
        )

    @property
    def total(self):
        return prod(len(self.axes[axis]) for axis in self.variable)

    def metadata(self):
        body = {
            "schema": SCHEMA,
            "input": self.input,
            "kind": self.kind,
            "axis": self.registration.get("axis", "x"),
            "n": len(self.axes[self.variable[0]]),
            "span": (
                float(Fraction(self.native.span))
                if self.native.span is not None
                else sum(self.template.query.lengths)
            )
            if self.native
            else None,
            "axis_order": list(self.variable),
            "axes": self.axes,
            "fixed": self.fixed,
            "total": self.total,
            "frame": self.template.payload()["frame"],
            "position_profile_id": self.template.physical_profile.key,
            "source_profile": self.template.physical_profile.record,
            "pointwise_engine": POINTWISE_VERSION,
            "proof_policy": asdict(self.policy),
            "coordinates": "inherited-binary64-centers"
            if self.native
            else "exact-rational-endpoints",
            "source_grid_id": self.native.metadata()["grid_id"]
            if self.native
            else None,
        }
        return {**body, "id": digest(body)}

    def coordinate(self, index):
        if type(index) is not int or not 0 <= index < self.total:
            raise ValueError("center outside physical lattice")
        result = dict(self.fixed)
        for axis in self.variable:
            index, digit = divmod(index, len(self.axes[axis]))
            result[axis] = self.axes[axis][digit]
        return [result[x] for x in XYZ]

    def physical(self, index):
        return {**self.input, "p": self.coordinate(index)}

    def query(self, index):
        return Request.from_profile(
            tuple(self.input["abc"]),
            tuple(self.coordinate(index)),
            self.template.physical_profile,
        )

    def volume_index(self, coordinate):
        """Find a literal shared XYZ center without snapping or changing representation."""
        coords = dict(zip(XYZ, coordinate, strict=True))
        if any(
            encoded(value) != encoded(coords[axis])
            for axis, value in self.fixed.items()
        ):
            return None
        index = 0
        for axis in reversed(self.variable):
            values = tuple(encoded(value) for value in self.axes[axis])
            try:
                index = len(values) * index + values.index(encoded(coords[axis]))
            except ValueError:
                return None
        return index


def ideal_flags(lengths, target):
    """Exact ideal position and ideal full pointing for an unrestricted URU."""
    a, b, c = lengths
    low = max(Fraction(), 2 * max(lengths) - (a + b + c))
    r2 = sum(value * value for value in target)
    reachable = low**2 <= r2 <= (a + b + c) ** 2
    high = a + b - c
    gap = abs(a - b)
    inner = r2 >= (c + gap) ** 2 or c >= gap and r2 <= (c - gap) ** 2
    full = high >= 0 and r2 <= high**2 and inner
    return {"position": "YES" if reachable else "NO", "full": "FULL" if full else "NO"}


def registered_studies(nominal):
    """Transport released nominal specs and register new W controls without grading."""
    registry = dict(nominal)
    if "W-released-27" in nominal:
        w = nominal["W-released-27"]
        for cap in (90, 89):
            stops = [*w["stops"][:3], [-cap, cap], w["stops"][4]]
            registry[f"w-q4-{cap}-section"] = {
                **w,
                "stops": stops,
                "axis": "x",
                "offset": 0.0,
            }
    for name in ("w5", "wfree"):
        for alpha in (15, 14, 13):
            profile = {
                "abc": [1, 1, 0.25],
                "stops": [
                    [-alpha, alpha],
                    [-170, 170],
                    [[-140, -100], [100, 140]],
                    [-165, 165],
                    [-165, 165],
                ],
            }
            if name == "wfree":
                profile["stops"] = [[-alpha, alpha], None, [80, 140], None, None]
            for n in (27, 41):
                registry[f"{name}-{alpha}-{n}"] = {
                    **profile,
                    "axis": "volume",
                    "n": n,
                    "numeric": "binary64",
                    "span": "2.25",
                }
            if name == "w5":
                registry[f"w5-{alpha}-axial"] = {
                    **profile,
                    "kind": "axial-sweep",
                    "axis": "x",
                    "n": 1501,
                    "endpoints": {"x": ["-3/2", "3/2"]},
                }
            if name == "w5" and alpha == 14:
                registry["w5-14-local"] = {
                    **profile,
                    "kind": "endpoint-plane",
                    "axis": "z",
                    "n": 121,
                    "offset": "0",
                    "endpoints": {
                        "x": ["1031/1000", "1037/1000"],
                        "y": ["-3/1000", "3/1000"],
                    },
                }
                registry["w5-14-local-xz"] = {
                    **registry["w5-14-local"],
                    "axis": "y",
                    "endpoints": {
                        "x": ["1031/1000", "1037/1000"],
                        "z": ["-3/1000", "3/1000"],
                    },
                }
                registry["w5-14-local-yz"] = {
                    **registry["w5-14-local"],
                    "axis": "x",
                    "offset": "517/500",
                    "endpoints": {
                        "y": ["-3/1000", "3/1000"],
                        "z": ["-3/1000", "3/1000"],
                    },
                }
    return registry
