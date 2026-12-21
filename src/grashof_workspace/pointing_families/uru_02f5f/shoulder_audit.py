"""Compare the closed-form shoulder maximum to the original interval objective."""
from fractions import Fraction as Q

from . import baseline as io
from .shoulders import ARM_06, propose_query
from .verify_shoulders import audit_original_interval, shoulder_bound


def run(out):
    radii=map(Q,("1.21634","1.22000","1.2220683","1.2220685","1.22500","1.2337905","1.2337907"))
    results=[]
    for radius in radii:
        proposal=propose_query(ARM_06,radius**2)
        mode,verified=shoulder_bound(ARM_06,radius**2)
        if verified is None or proposal["height"] is None or mode!=proposal["case"]:
            raise ValueError(f"shoulder control {radius} lost its prior mode")
        low,high=map(Q,proposal["height"])
        if max(verified.lo,low)>min(verified.hi,high):
            raise ValueError(f"closed form disagrees with independent shoulder reader at {radius}")
        cover=None
        if mode!="past-transition":
            cover=audit_original_interval(radius**2)
            if not cover.lo<=verified.lo<=verified.hi<=cover.hi:
                raise ValueError(f"original objective excludes the closed-form maximum at {radius}")
        results.append({"r":str(radius),"proposal":proposal,"mode":mode,"reopened":verified.json(),
                        "full_original_interval":None if cover is None else cover.json()})
    io.write(out,io.seal({"case":"06 Narrow","levels":8,"results":results}))
