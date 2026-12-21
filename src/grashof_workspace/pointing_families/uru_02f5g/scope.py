"""Physical admission and genuinely exact stop and point identity."""
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache
from json import loads

from ..uru_02f.request import FULL_POINTING, encoded
from ..uru_02f1.request import physical_input
from ..uru_02f5d.balanced import five_axis
from ..uru_02f5e.registry import CLASSES, make_profile, physical_id
from ..uru_02f5f.scope import canonical, vector


ARMS={"02":(Q("1.6"),Q("1.2"),Q(".2")),
      "06":(Q("1.9"),Q(".9"),Q(".2")),
      "10":(Q("1.55"),Q("1.4"),Q(".05"))}
BASE=(Q(170),Q(165),Q(165))


@dataclass(frozen=True, slots=True)
class Model:
    wire: bytes
    identity: str
    lengths: tuple
    half_ranges: tuple

    @property
    def physical(self):
        return loads(self.wire)

    def query(self, tip):
        return physical_input({**five_axis(self.physical),"p":list(map(str,vector(tip)))})

    def key(self, tip):
        return self.query(tip).task_id(FULL_POINTING)

    def anchor(self):
        return profile(self.lengths,BASE)

    @property
    def contains_anchor(self):
        return all(now>=old for now,old in zip(self.half_ranges,BASE,strict=True))

    @property
    def anchor_contains(self):
        return all(now<=old for now,old in zip(self.half_ranges,BASE,strict=True))


def profile(lengths,half_ranges):
    shoulder,swivel,bend=map(Q,half_ranges)
    stops=[[-13,13],[-shoulder,shoulder],[[-175,-120],[120,175]],[-swivel,swivel],[-bend,bend],[-360,360]]
    # Registry writers use strings for exact fractional degrees.
    stops[1]=list(map(str,stops[1]))
    stops[3]=list(map(str,stops[3]))
    stops[4]=list(map(str,stops[4]))
    return make_profile(lengths,stops)


def admits(physical):
    return _admits(encoded(canonical(physical)))


@lru_cache(maxsize=256)
def _admits(wire):
    physical=loads(wire)
    reduced=five_axis(physical)
    lengths=vector(reduced["abc"])
    data=tuple(reduced["stops"])
    roll=tuple(map(Q,physical["stops_deg"][5]))
    if lengths not in ARMS.values():
        raise ValueError("ordered geometry outside the variable-stop roster")
    if (tuple(map(Q,data[0]))!=(-13,13) or roll!=(-360,360)
            or tuple(tuple(map(Q,row)) for row in data[2])!=((-175,-120),(120,175))):
        raise ValueError("changed fixed yaw, elbow or roll")
    stops=tuple(tuple(map(Q,data[i])) for i in (1,3,4))
    if any(lo!=-hi or not 150<=hi<=180 for lo,hi in stops) or stops[0][1]<160:
        raise ValueError("unsupported asymmetric or out-of-range joint stop")
    return Model(wire,physical_id(physical),lengths,tuple(pair[1] for pair in stops))
