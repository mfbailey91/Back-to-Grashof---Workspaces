"""Independent regular-case algebra check. Run with PYTHONPATH pointing at the reviewed src.
Known wrist angles only. This deliberately does not solve completeness over a wrist box.
"""
import math
import random
from grashof_workspace.pointing_families.source import fk

rng = random.Random(20261216)
tested = skipped = 0
max_error = 0.0
max_angle = 0.0
for _ in range(4096):
    a,b,c = (rng.uniform(0.2, 2.0) for _ in range(3))
    angles = tuple(rng.uniform(-math.pi,math.pi) for _ in range(5))
    q4,q5 = angles[-2:]
    x,y,z = map(float, fk("A",(a,b,c),angles).position)
    vx = b+c*math.cos(q4)*math.cos(q5)
    vy = c*math.sin(q4)*math.cos(q5)
    vz = -c*math.sin(q5)
    A = math.hypot(vx,vz)
    D = (x*x+y*y+z*z-a*a-vx*vx-vy*vy-vz*vz)/(2*a)
    h2 = x*x+y*y-vy*vy
    if A < 1e-6 or A-abs(D)<1e-8 or h2 < 1e-8:
        skipped += 1
        continue
    nearest = math.inf
    for sign in (-1,1):
        q3 = math.atan2(vz,vx)+sign*math.acos(D/A)
        ux = a+math.cos(q3)*vx+math.sin(q3)*vz
        uz = -math.sin(q3)*vx+math.cos(q3)*vz
        for h in (-math.sqrt(h2),math.sqrt(h2)):
            q1 = math.atan2(y,x)-math.atan2(vy,h)
            q2 = math.atan2(uz,ux)-math.atan2(z,h)
            recovered = (q1,q2,q3,q4,q5)
            pose = fk("A",(a,b,c),recovered)
            max_error = max(max_error, math.dist((x,y,z),pose.position))
            nearest = min(nearest,max(abs(math.remainder(i-j,math.tau)) for i,j in zip(angles,recovered)))
    tested += 1
    max_angle = max(max_angle,nearest)
print(dict(regular=tested, skipped=skipped, max_position_error=max_error, max_angle_error=max_angle))
if tested<4000 or max_error>1e-9 or max_angle>1e-8:
    raise SystemExit("Regular-case reduction check failed")
