"""Exact y=0 outer radial contact of the equal-link Narrow reach task."""
from fractions import Fraction as Q

from ..uru_02f.request import REACH,Profile
from ..uru_02f5d.balanced import TASK
from ..uru_02f5e.registry import calibration,physical_id



def original_identity(physical):
    return calibration(physical)["physical"]


def scoped_angles(physical):
    raw=original_identity(physical)
    expected=[[[-13,13]], [[-170,170]], [[-175,-120],[120,175]],
              [[-165,165]], [[-165,165]], [[-360,360]]]
    shape=[[list(map(str,endpoints)) for endpoints in group] for group in expected]
    return (raw["family"]=="A" and raw["task"]==TASK and raw["axes"]==["Z","Y","Y","Z","Y","X"]
            and raw["slots"]==[0,0,1,2,2,3] and raw["stops_deg"]==shape
            and raw["flange"]=="coaxial with local +X at the tip, no lateral offset")


def propose(physical,request,idx):
    a,b,c=request.query.exact_lengths
    x,y,z=request.query.exact_target
    if a!=b or y!=0 or x*x+z*z!=(a+c)**2 or not scoped_angles(physical):
        return None
    tip=list(map(str,(x,y,z)))
    packet={"physical_id":physical_id(physical),"tip":tip,"task":REACH,
            "task_id":request.task_id(REACH),"outer_radius":str(a+c),
            "branch_pairs":[{"elbow":-120,"bend":60,"shoulder_shift":60},
                            {"elbow":120,"bend":-60,"shoulder_shift":-60}],
            "shared_angles":[0,0,0],"wrist_radius":str(a),
            "shoulder_arcs":{"pair_separation":120,"forbidden_length":20}}
    return {"index":idx,"tip":tip,"request":request.identity,"task":REACH,
            "task_id":request.task_id(REACH),"grade":"Y","proof":{"outer_contact":packet}}


def independently_read(physical,request,idx,record):
    packet=record["proof"]["outer_contact"]
    a,b,c=map(Q,physical["abc"])
    x,y,z=request.query.exact_target
    tip=list(map(str,(x,y,z)))
    profile=Profile.create(physical["stops_deg"][:5],units="degrees")
    if (not scoped_angles(physical) or a<=0 or c<=0 or (a,b,c)!=request.query.exact_lengths
        or request.physical_profile.key!=profile.key or y!=0 or a*a+b*b-a*b!=a*a or x*x+z*z!=(a+c)**2
        or set(record["proof"])!={"outer_contact"}
        or (record["index"],record["tip"],record["request"],record["task"],record["task_id"],record["grade"])!=
           (idx,tip,request.identity,REACH,request.task_id(REACH),"Y")
        or set(packet)!={"physical_id","tip","task","task_id","outer_radius","branch_pairs","shared_angles",
                         "wrist_radius","shoulder_arcs"}
        or (packet["physical_id"],packet["tip"],packet["task"],packet["task_id"])!=
           (physical_id(physical),tip,REACH,request.task_id(REACH))):
        raise ValueError("outer contact detached from original exact reach request")
    pairs=packet["branch_pairs"]
    shifts={entry["shoulder_shift"] for entry in pairs}
    signed=[entry["elbow"] for entry in pairs]
    compatible=(len(pairs)==2 and sorted(signed)==[-120,120] and
                all(Q(entry["elbow"],2)==-entry["bend"]==-entry["shoulder_shift"] for entry in pairs))
    # Angle between shoulders is 120°, strictly larger than the unique
    # forbidden arc of length 20°. The half-angle identity cos(60°)=1/2
    # places the wrist at radius a, and the tool points in the same direction.
    if (not compatible or max(shifts)-min(shifts)!=packet["shoulder_arcs"]["pair_separation"]
        or packet["shoulder_arcs"]["forbidden_length"]!=360-2*170
        or not 20<max(shifts)-min(shifts)<180 or not all(-165<=i["bend"]<=165 for i in pairs)
        or packet["shared_angles"]!=[0,0,0] or Q(packet["wrist_radius"])!=a
        or Q(packet["outer_radius"])!=a+c):
        raise ValueError("invalid elbow, wrist, lift or radius evidence at outer contact")
    return "Y"


def one_sided_rays(physical,request):
    """Inward angle and radius proposals next to the reach-circle contacts."""
    from math import cos,hypot,radians,sin,sqrt

    if not scoped_angles(physical):
        return
    a,b,c=map(float,request.query.exact_lengths)
    x,y,z=map(float,request.query.exact_target)
    m=sqrt(a*a+b*b+2*a*b*cos(radians(175)))
    M=sqrt(a*a+b*b-a*b)
    # Same fixed policy at either yaw limit and either circle radius.
    # Ray signs remain in the global shoulder frame.
    for side in (1,-1):
        for inset in (1e-6,1e-7,1e-5):
            theta=radians(side*(13-inset))
            cu,su=cos(theta),sin(theta)
            radial=x*cu+y*su
            lateral=y*cu-x*su
            in_plane=hypot(radial,z)
            if abs(lateral)>=c or not in_plane:
                continue
            disk2=c*c-lateral*lateral
            disk=sqrt(disk2)
            lo,hi=max(m,abs(in_plane-disk)),min(M,in_plane+disk)
            if lo>=hi:
                continue
            for weight in (1e-6,1e-5,1e-4,1-1e-6,1-1e-5,1-1e-4):
                s=lo+(hi-lo)*weight
                parallel=(in_plane*in_plane+s*s-disk2)/(2*in_plane)
                crossing=s*s-parallel*parallel
                if crossing<=0:
                    continue
                for side_of_circle in (-1,1):
                    transverse=side_of_circle*sqrt(crossing)
                    wx=(radial*parallel-z*transverse)/in_plane
                    wz=(z*parallel+radial*transverse)/in_plane
                    dx,dy,dz=(radial-wx)/c,lateral/c,(z-wz)/c
                    yield [round(v*10**12) for v in (cu*dx-su*dy,su*dx+cu*dy,dz)]
