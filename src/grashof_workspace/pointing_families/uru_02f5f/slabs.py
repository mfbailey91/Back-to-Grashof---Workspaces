"""Small certified radial slab table with checked reuse at exact radii."""
from fractions import Fraction as Q

from . import baseline as io
from .edges import produce
from .verify_edges import check


def table_for(topology):
    result={}
    withheld={}
    for arm,row in topology["profiles"].items():
        data=row["cover"]
        physical=row["common_guard"]["physical"]
        from .verify_topology import reopen
        verified=reopen(physical,data)
        lower,upper=map(lambda interval:tuple(map(Q,interval)),verified["radius"])
        low=lower[1]**2+Q(1,10**10)
        high=upper[0]**2-Q(1,10**10)
        grid=[low+(high-low)*Q(i,20) for i in range(21)]
        lengths=physical["abc"]
        result[arm]=[]
        withheld[arm]=[]
        for lo,hi in zip(grid,grid[1:]):
            radii=(lo,hi)
            packet=produce(lengths,radii,budget=48)
            certified=check(lengths,radii,packet)
            if certified:
                # The independent global topology proof bounds the entire
                # double-shoulder envelope by 0.3 on 06 and excludes double
                # shoulder failure on 02 and 10.
                shoulder=["0","3/10"] if arm=="06" else ["0","0"]
                result[arm].append({"radius_squared":list(map(str,radii)),"edge_cover":packet,
                                    "L":certified["L"],"U":certified["U"],"B":shoulder,
                                    "topology_admission":verified["proof"]})
            else:
                withheld[arm].append(list(map(str,radii)))
    return io.seal({"schema":"uru.02f5f.radial-slabs.v1","certified":result,"withheld":withheld})
