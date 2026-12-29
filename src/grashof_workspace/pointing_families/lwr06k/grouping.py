"""Exact line and frame checks for the admitted 06K.0 regroupings."""

from dataclasses import dataclass
from fractions import Fraction as Q

V = tuple[Q, Q, Q]
Trig = tuple[Q, Q]
ZERO = (Q(0), Q(0), Q(0))
X = (Q(1), Q(0), Q(0))
Y = (Q(0), Q(1), Q(0))
Z = (Q(0), Q(0), Q(1))
MY = (Q(0), Q(-1), Q(0))
ORDERED_HOME_AXES = (Z, MY, Z, Y, Z, MY, Z)
SIGNED_STOPS = tuple((-q, q) for q in (170, 120, 170, 120, 170, 130, 170))
GROUPS = {
    "URU": ((2, 3), (4,), (5, 6)),
    "RUU": ((2,), (3, 4), (5, 6)),
    "UUR": ((2, 3), (4, 5), (6,)),
    "RSR": ((2,), (3, 4, 5), (6,)),
}


def add(a: V, b: V) -> V:
    return tuple(x+y for x, y in zip(a, b, strict=True))


def subtract(a: V, b: V) -> V:
    return tuple(x-y for x, y in zip(a, b, strict=True))


def scale(a: V, value: Q) -> V:
    return tuple(x*value for x in a)


def dot(a: V, b: V) -> Q:
    return sum(x*y for x, y in zip(a, b, strict=True))


def cross(a: V, b: V) -> V:
    x, y, z = a
    i, j, k = b
    return y*k-z*j, z*i-x*k, x*j-y*i


def rotate(v: V, axis: V, trig: Trig) -> V:
    sine, cosine = trig
    return add(add(scale(v, cosine), scale(cross(axis, v), sine)), scale(axis, (1-cosine)*dot(axis, v)))


def apply(basis: tuple[V, V, V], vector: V) -> V:
    return add(add(scale(basis[0], vector[0]), scale(basis[1], vector[1])), scale(basis[2], vector[2]))


def tan_half(parameter: Q) -> Trig:
    """A test chart with exact sine and cosine, without inverse trigonometry."""
    t = Q(parameter)
    return 2*t/(1+t*t), (1-t*t)/(1+t*t)


@dataclass(frozen=True)
class JointLine:
    index: int
    origin: V
    positive_axis: V
    stops_deg: tuple[int, int]

    @property
    def moment(self) -> V:
        return cross(self.origin, self.positive_axis)

    def recenter(self, marker: V) -> "JointLine":
        if cross(subtract(marker, self.origin), self.positive_axis) != ZERO:
            raise ValueError("the proposed joint center does not lie on the physical motor axis")
        return JointLine(self.index, marker, self.positive_axis, self.stops_deg)

    def rotate_point(self, point: V, trig: Trig) -> V:
        return add(self.origin, rotate(subtract(point, self.origin), self.positive_axis, trig))


@dataclass(frozen=True)
class ExactChain:
    joints: tuple[JointLine, ...]
    shoulder: V
    elbow: V
    wrist: V
    tip: V
    direction: V


def exact_chain(joint_trig: tuple[Trig, ...], *, tool_mm: Q = Q(118)) -> ExactChain:
    """Compose the seven signed local axes and two axial translations."""
    if (len(joint_trig) != 7 or any(s*s+c*c != 1 or type(s) not in (int, Q) or type(c) not in (int, Q)
                                   for s, c in joint_trig) or tool_mm < 0 or type(tool_mm) not in (int, Q)):
        raise ValueError("an exact assembly requires seven unit-circle pairs and an inline offset")
    frame = (X, Y, Z)
    center = ZERO
    joints = []
    for i, (home, stops, trig) in enumerate(zip(ORDERED_HOME_AXES, SIGNED_STOPS, joint_trig, strict=True), 1):
        axis = apply(frame, home)
        joints.append(JointLine(i, center, axis, stops))
        frame = tuple(rotate(v, axis, trig) for v in frame)
        if i == 3:
            center = elbow = scale(frame[2], Q(400))
        if i == 5:
            center = wrist = add(elbow, scale(frame[2], Q(390)))
    return ExactChain(tuple(joints), ZERO, elbow, wrist, add(wrist, scale(frame[2], tool_mm)), frame[2])


def regroup(chain: ExactChain, name: str) -> tuple[tuple[JointLine, ...], ...]:
    """Regroup one assembly while preserving every original indexed axis and stop."""
    members = GROUPS[name]
    centers = (chain.shoulder, chain.elbow, chain.wrist)
    groups = tuple(tuple(chain.joints[j-1].recenter(center) for j in indexes)
                   for indexes, center in zip(members, centers, strict=True))
    for kind, group in zip(name, groups, strict=True):
        if kind == "U" and dot(group[0].positive_axis, group[1].positive_axis) != 0:
            raise ValueError("the named universal axes are not orthogonal")
    return groups


def grounded_lift(q1_deg, suffix):
    """Keep the fixed proximal angle and unchanged ordered physical lift."""
    q = (Q(str(q1_deg)), *(Q(str(value)) for value in suffix))
    if len(q) != 7 or any(not low <= v <= high for v, (low, high) in zip(q, SIGNED_STOPS, strict=True)):
        raise ValueError("the reported source pose exceeds a closed physical joint stop")
    return q


def grounding_witness(joint_trig):
    """Check the exact rigid map, independent of a numerical display transform."""
    grounded = exact_chain(((Q(0), Q(1)), *joint_trig[1:]))
    rotated = exact_chain(joint_trig)
    trig = joint_trig[0]
    checks = [(grounded.elbow, rotated.elbow), (grounded.wrist, rotated.wrist),
              (grounded.tip, rotated.tip), (grounded.direction, rotated.direction)]
    for g, s in zip(grounded.joints, rotated.joints, strict=True):
        checks.extend(((g.origin, s.origin), (g.positive_axis, s.positive_axis)))
    return all(rotate(left, Z, trig) == right for left, right in checks)


def nominal_home_columns():
    """Derive a Family A incompatibility in the common home +z frame."""
    state = exact_chain((tan_half(Q(0)),)*7)
    candidate = state.joints[2]
    kuka = (cross(candidate.positive_axis, subtract(state.tip, candidate.origin)),
            cross(candidate.positive_axis, state.direction))
    # Family A home: J2 about +Y, upper link along +X. Align +X to +Z
    # by the exact negative quarter-turn about +Y.
    align = (-Q(1), Q(0))
    family_a = (rotate(cross(Y, scale(X, Q(908))), Y, align), rotate(cross(Y, X), Y, align))
    return {"kuka_effective_second": kuka, "family_a_effective_second": family_a,
            "kuka_elbow_column": cross(candidate.positive_axis, subtract(state.elbow, candidate.origin)),
            "family_a_elbow_column": rotate(cross(Y, scale(X, Q(400))), Y, align),
            "kuka_effective_second_third_axis_dot": dot(candidate.positive_axis, state.joints[3].positive_axis),
            "family_a_effective_second_third_axis_dot": dot(Y, Y)}
