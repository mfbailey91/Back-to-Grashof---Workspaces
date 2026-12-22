#!/usr/bin/env python3
"""Independent scalar guards for the exact P155 contact minimizer.

This evaluates the proof's scalar bounds over the entire supported physical
radius interval. It imports neither quadratic producer nor bisection reader.
"""
import argparse
from fractions import Fraction as Q
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval, root, trig
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded


def exact(value):
    return Interval.point(Q(value))


def inv(value):
    if value.lo<=0:
        raise ValueError("a positive denominator is required")
    return Interval(1/value.hi,1/value.lo)


def q_radius(s,a,b):
    # Divide through by s first. This independently bounds q(s) using K/s - s.
    k=a*a-b*b
    return (exact(k)*inv(s)-s).scale(1/(2*b))


def check():
    a,b,c=map(Q,("4/3","2/3","1/5"))
    k=a*a-b*b
    h=a*a+b*b
    l=2*a*b
    c15,s15=trig(Q(15),True)
    c10,_=trig(Q(10),True)
    c20,s20=trig(Q(20),True)
    _,sy=trig(Q(13),True)
    hs=inv(sy).scale(c)
    upper=root(exact(k))-exact(c)
    lower_wrist=hs-exact(c)
    low_q=q_radius(lower_wrist,a,b)
    low_t=root(exact(1)-low_q.square())

    # Coarse rational brackets differ from the original diagnostic scalars.
    q_bound=Q(117,125)
    t_bound=Q(71,200)
    guard_hi=(upper.square()-c15.square().scale(c*c))
    cap_wrist=root(guard_hi)+s15.scale(c)
    q_on_cap=q_radius(cap_wrist,a,b)
    t_on_cap=root(exact(1)-q_on_cap.square())
    minimum_A=q_on_cap*c15.square()-t_on_cap*s15
    improved_cap=root(upper.square()-exact(c*c))
    improved_q=q_radius(improved_cap,a,b)
    rate_q=(exact(1)+inv(lower_wrist.square()).scale(k)).scale(1/(2*b))
    d_limited=exact(1)-(rate_q*(exact(1)+s15.scale(q_bound/t_bound))).scale(c)
    height_diagonal=root(hs.square()-exact(c*c))
    cd_min=c20
    sd_max=s20
    z_factor=height_diagonal*cd_min-sd_max.scale(c)
    low_cos_gamma=(lower_wrist+inv(lower_wrist).scale(k)).scale(1/(2*a))
    square_cg_min=k/(a*a)
    narrow_radius=exact(Q(4,5))
    narrow_q=q_radius(narrow_radius,a,b)
    narrow_t=root(exact(1)-narrow_q.square())
    straight_root_guard=(narrow_radius.square()+exact(c*c)
                          +(narrow_radius*(narrow_q*c15.square()+narrow_t*s15)).scale(2*c)
                          -upper.square())
    narrow_q_exact=Q(13,20)
    if narrow_q.lo!=narrow_q_exact or narrow_q.hi!=narrow_q_exact or square_cg_min!=Q(3,4):
        raise ValueError("literal exact geometry did not algebraically reproduce the elbow datum")
    s_over_b=lower_wrist.scale(1/b)
    exact_p_floor=Q(93,100)
    derivative=upper.scale(2*narrow_q_exact**2-1)+exact(c*(1+narrow_q_exact)*exact_p_floor)-s20*inv(c20).scale(c)

    # Algebraic sign branch. Interval-wide strict inequality excludes the
    # spurious positive square-root choice after the unsquared check.
    m=exact(1)-c15.scale(c/b)
    n=s15.scale(c/b)
    r2=Interval(hs.lo**2,upper.hi**2)
    j=r2-exact(c*c)-c15.scale(c*k/b)-m.scale(h)
    correct_root_sign=m.square().scale(l*l)-j.square()

    guards={
        "q_decreases_positive_radius":lower_wrist,
        "q_at_lower_below_rational_bound":exact(q_bound)-low_q,
        "t_at_lower_above_rational_bound":low_t-exact(t_bound),
        "alpha_at_lower_above_20deg":c20-low_q,
        "gamma_at_lower_above_10deg":c10-low_cos_gamma,
        "A_positive_at_each_root":minimum_A,
        "q_above_sin20deg_at_each_root":improved_q-s20,
        "D_s_positive_at_each_root":d_limited,
        "height_Z_s_last_factor_positive":z_factor,
        "straight_side_F_at_0p8_positive":straight_root_guard,
        "P_above_0p93":c15.square()-exact(exact_p_floor),
        "s_above_b_at_every_root":s_over_b-exact(1),
        "straight_side_dZ_ds_scaled_positive":derivative,
        "gap_radius_nonempty":upper-hs,
        "quadratic_m_positive":m,
        "quadratic_n_positive":n,
        "quadratic_J_negative":-j,
        "quadratic_unsquared_minus_branch_guard":correct_root_sign,
    }
    for key,value in guards.items():
        if value.lo<=0:
            raise ValueError(f"{key}: independent directed strict bound unresolved")
    result={
        "schema":"uru.02f5d.contact-minimum-independent.v1",
        "supported_ordered_lengths":[str(a),str(b),str(c)],
        "required_scope":"closed matched yaw wedge and elbow shell on the negative X sheet",
        "radius":{"lower":hs.json(),"upper":upper.json()},
        "zero_contact_policy":"legal, strict wrist/shoulder failures only",
        "guard_bounds":{key:value.json() for key,value in guards.items()},
        "guard_measured_lower_for_review":{key:float(value.lo) for key,value in guards.items()},
    }
    return {**result,"sha256":digest(result)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    result=check()
    with args.out.open("xb") as stream:
        stream.write(encoded(result))
    print(f"PASS {len(result['guard_bounds'])} independent strict continuum scalar inequalities.")


if __name__=="__main__":
    main()
