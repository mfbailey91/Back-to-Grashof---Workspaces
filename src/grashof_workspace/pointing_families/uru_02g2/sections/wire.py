"""A plane and its section identity in shoulder coordinates."""
from dataclasses import dataclass
from fractions import Fraction
from math import sqrt

from ...uru_02f.request import digest
from ...uru_02f5e.registry import physical_id

FRAME = "shoulder XYZ"
UNITS = "model"
TASKS = {"R0": "reach", "RL": "reach", "F0": "full-pointing", "FL": "full-pointing"}


def vector(values):
    result = tuple(map(Fraction, values))
    if len(result) != 3:
        raise ValueError("a shoulder coordinate needs three components")
    return result


def dot(left, right):
    return sum(a*b for a,b in zip(left,right,strict=True))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def subtract(a, b):
    return tuple(x-y for x,y in zip(a,b,strict=True))


@dataclass(frozen=True, slots=True)
class Plane:
    normal: tuple
    offset: Fraction

    @classmethod
    def create(cls, normal, offset):
        n = vector(normal)
        first = next((value for value in n if value), None)
        if first is None:
            raise ValueError("zero section normal")
        return cls(tuple(value/first for value in n), Fraction(offset)/first)

    def distance_numerator(self, p):
        return dot(self.normal, p)-self.offset

    def basis(self):
        n = self.normal
        axis = min(range(3), key=lambda i: abs(n[i]))
        norm2 = dot(n,n)
        e = tuple(int(i==axis) for i in range(3))
        u = tuple(x-n[axis]*y/norm2 for x,y in zip(e,n,strict=True))
        return u, cross(n,u)

    def project(self, point):
        u, v = self.basis()
        return dot(u,point), dot(v,point)

    def project_orthonormal(self, point):
        return tuple(float(dot(axis,point))/sqrt(float(dot(axis,axis))) for axis in self.basis())

    def wire(self):
        return {"normal": list(map(str,self.normal)), "offset": str(self.offset),
                "basis": [list(map(str,axis)) for axis in self.basis()]}


def request(case, physical, layer, plane, bounds, source, policy):
    if layer not in TASKS or not case or not source or not policy:
        raise ValueError("incomplete section task")
    domain = tuple(vector(point) for point in bounds)
    if len(domain)!=2 or any(a>b for a,b in zip(*domain,strict=True)):
        raise ValueError("reversed section domain")
    body = {"schema": "uru.02g2.section.v1", "case":case, "physical_id":physical_id(physical),
            "task":TASKS[layer], "layer":layer, "frame":FRAME, "units":UNITS,
            "plane":plane.wire(), "domain":[list(map(str,point)) for point in domain],
            "source":source, "policy":policy}
    return {**body,"request":digest(body)}
