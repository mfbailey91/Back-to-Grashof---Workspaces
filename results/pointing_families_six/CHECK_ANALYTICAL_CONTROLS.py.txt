#!/usr/bin/env python3
"""Independent planning checks for nominated ideal 5R geometries.

Requires NumPy. Numerical FK/witness/rank checks only; not a certified workspace
solver, continuation implementation, or a test of the user's local repository.
The universal quantifiers are established (where stated) in the plan's proofs.
"""
from __future__ import annotations

import json
import math
import numpy as np

X, Y, Z = np.eye(3)
O = np.zeros(3)
EPS = 1e-9
TOL = 2e-9


def unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def norm(v):
    return float(np.linalg.norm(v))


def perp(v):
    return unit(np.cross(v, np.eye(3)[np.argmin(np.abs(v))]))


def rot(k, t):
    k = unit(k)
    K = np.array([[0., -k[2], k[1]], [k[2], 0., -k[0]], [-k[1], k[0], 0.]])
    return np.eye(3) + math.sin(t)*K + (1-math.cos(t))*(K@K)


def rz(t): return rot(Z, t)
def ry(t): return rot(Y, t)
def rx(t): return rot(X, t)


def axis_data(family, a, b):
    e, w = a*X, (a+b)*X
    return {
        'A': [(O,Z),(O,Y),(e,Y),(w,Z),(w,Y)],
        'B': [(O,Z),(e,Z),(e,Y),(w,Z),(w,Y)],
        'C': [(O,Z),(O,Y),(e,Z),(e,Y),(w,Y)],
        'D': [(O,Z),(O,Y),(O,Z),(e,Y),(w,Y)],
        'F': [(O,Z),(e,Z),(e,Y),(e,X),(w,Y)],
        'G': [(O,Z),(e,Y),(w,Z),(w,Y),(w,Z)],
    }[family]


def fk(family, a, b, c, q):
    # Independent space-frame POE, rather than the inverse's geometric triangles.
    H = np.eye(4)
    for (origin, direction), angle in zip(axis_data(family,a,b),q, strict=True):
        R = rot(direction, angle)
        T = np.eye(4)
        T[:3,:3] = R
        T[:3,3] = origin-R@origin
        H = H@T
    Q=H[:3,:3]
    p=Q@((a+b+c)*X)+H[:3,3]
    return p,Q@X,Q


def zy(v):
    return math.atan2(v[1],v[0]), math.atan2(-v[2], math.hypot(v[0],v[1]))


def zyx(Q):
    b = math.atan2(-Q[2,0],math.hypot(Q[0,0],Q[1,0]))
    if abs(math.cos(b)) < 1e-10:
        return math.atan2(-Q[0,1],Q[1,1]), b, 0.
    return math.atan2(Q[1,0],Q[0,0]),b,math.atan2(Q[2,1],Q[2,2])


def zyz(Q):
    b=math.atan2(math.hypot(Q[0,2],Q[1,2]),Q[2,2])
    if abs(math.sin(b)) < 1e-10:
        if Q[2,2]>0:
            return math.atan2(Q[1,0],Q[0,0]),0.,0.
        return math.atan2(-Q[1,0],-Q[0,0]),math.pi,0.
    return math.atan2(Q[1,2],Q[0,2]),b,math.atan2(Q[2,1],-Q[2,0])


def hinge(v): return math.atan2(-v[2],v[0])


def plane_frame(f,d):
    m=np.cross(f,d)
    m=unit(m) if norm(m)>1e-10 else perp(f)
    return np.column_stack((f,m,np.cross(f,m)))


def base_solution(a,b,w):
    r=math.hypot(w[0],w[1]); phi=math.atan2(w[1],w[0])
    if a*r < 1e-12:
        assert abs(norm(w)**2+a*a-b*b)<TOL
        return 0.
    k=(r*r+w[2]**2+a*a-b*b)/(2*a*r)
    assert -1-EPS<=k<=1+EPS
    return phi+math.acos(np.clip(k,-1,1))


def triangle(a,b,w,d):
    r=norm(w)
    if r<1e-12:
        assert abs(a-b)<EPS
        return d,-d
    wh=w/r; h=(r*r+a*a-b*b)/(2*a*r)
    assert abs(h)<=1+EPS
    v=d-wh*(wh@d)
    e=unit(v) if norm(v)>1e-10 else perp(wh)
    u=unit(h*wh+math.sqrt(max(0,1-h*h))*e)
    return u,(w-a*u)/b


def c_root(a,b,w,d):
    # Numerical root witnesses only. This intentionally does not certify absence
    # of roots, tangencies, or all-direction coverage; use the plan's exact
    # degree-two trigonometric polynomial/extremum contract for those claims.
    r=norm(w)
    if r<1e-12:
        assert abs(a-b)<EPS
        return d
    wh=w/r; h=(r*r+a*a-b*b)/(2*a*r)
    assert abs(h)<=1+EPS
    h=float(np.clip(h,-1,1)); radius=math.sqrt(max(0,1-h*h))
    # Use span(w,d) when noncollinear so the analytical inner-ball sign
    # brackets are among the checked endpoints. Otherwise use span(w,Z).
    v=d-wh*(wh@d)
    if norm(v)<1e-10: v=Z-wh*(wh@Z)
    e1=unit(v) if norm(v)>1e-10 else perp(wh)
    e2=np.cross(wh,e1)
    def u(t): return h*wh+radius*(e1*math.cos(t)+e2*math.sin(t))
    def g(t):
        v=u(t)
        return float((Z-(Z@v)*v)@np.cross(w-a*v,d))
    ts=np.linspace(0,2*math.pi,129)
    vals=[g(t) for t in ts]
    for j,t in enumerate(ts):
        if abs(vals[j])<1e-12: return u(t)
        if j and vals[j-1]*vals[j]<0:
            lo,hi=ts[j-1],t; sign=g(lo)
            for _ in range(60):
                mid=(lo+hi)/2
                if sign*g(mid)<=0: hi=mid
                else: lo=mid
            return u((lo+hi)/2)
    raise ValueError('no numerical witness bracket; not a certificate of infeasibility')


def inverse(family,a,b,c,p,d):
    w=p-c*d
    if family=='A':
        r=math.hypot(w[0],w[1]); q1=math.atan2(w[1],w[0])
        h=(norm(w)**2-a*a-b*b)/(2*a*b)
        assert abs(h)<=1+EPS
        q3=math.acos(np.clip(h,-1,1))
        q2=math.atan2(-w[2],r)-math.atan2(b*math.sin(q3),a+b*math.cos(q3))
        return [q1,q2,q3,*zy((rz(q1)@ry(q2+q3)).T@d)]
    if family in ('B','F'):
        q1=base_solution(a,b,w); f=(w-a*(rz(q1)@X))/b
        if family=='B':
            q2,q3=zy(rz(q1).T@f)
            Q=rz(q1)@rz(q2)@ry(q3)
            return [q1,q2,q3,*zy(Q.T@d)]
        Q=plane_frame(f,d)
        return [q1,*zyx(rz(q1).T@Q),hinge(Q.T@d)]
    if family=='C':
        u=c_root(a,b,w,d); f=unit((w-a*u)/b)
        q1,q2=zy(u); Q=rz(q1)@ry(q2)
        n=Q@Z
        m=np.cross(f,d)
        if norm(m)<1e-10:
            m=np.cross(n,f)
            if norm(m)<1e-10: m=perp(f)
        # At a vertical shoulder direction yaw can be chosen to satisfy n·m=0.
        if math.hypot(u[0],u[1])<1e-10 and abs(n@unit(m))>1e-10:
            q1=math.atan2(m[1],m[0])+math.pi/2
            Q=rz(q1)@ry(q2); n=Q@Z
        if abs(n@unit(m))>1e-7: raise AssertionError('C plane incompatibility')
        ml=Q.T@unit(m); q3=math.atan2(-ml[0],ml[1]); Q=Q@rz(q3)
        q4=hinge(Q.T@f); Q=Q@ry(q4)
        return [q1,q2,q3,q4,hinge(Q.T@d)]
    if family=='D':
        u,f=triangle(a,b,w,d)
        m=np.cross(u,f)
        if norm(m)<1e-10: m=np.cross(u,d)
        m=unit(m) if norm(m)>1e-10 else perp(u)
        Q=np.column_stack((u,m,np.cross(u,m)))
        q4=hinge(Q.T@f)
        return [*zyz(Q),q4,hinge((Q@ry(q4)).T@d)]
    if family=='G':
        r=math.hypot(w[0],w[1]); phi=math.atan2(w[1],w[0])
        for sign in (1,-1):
            s=sign*r
            if abs((s-a)**2+w[2]**2-b*b)<TOL:
                q1=phi+(math.pi if sign<0 else 0)
                q2=math.atan2(-w[2],s-a)
                Q0=rz(q1)@ry(q2)
                Q=plane_frame(d,perp(d))
                return [q1,q2,*zyz(Q0.T@Q)]
        raise ValueError('no wrist-surface branch matched')
    raise ValueError(family)


def jacobian(family,a,b,c,q):
    # Analytic point/direction differential, independent of inverse geometry.
    p,d,_=fk(family,a,b,c,q); H=np.eye(4); cols=[]
    for (origin,k),angle in zip(axis_data(family,a,b),q, strict=True):
        k1=H[:3,:3]@k; o1=H[:3,:3]@origin+H[:3,3]
        cols.append(np.r_[np.cross(k1,p-o1),np.cross(k1,d)])
        R=rot(k,angle); T=np.eye(4); T[:3,:3]=R; T[:3,3]=origin-R@origin; H=H@T
    return np.array(cols).T


def torus_T(a,b,w):
    return (float(w@w)+a*a-b*b)**2-4*a*a*(w[0]**2+w[1]**2)


def distance_bounds(a,b,p):
    r=math.hypot(p[0],p[1]); z=p[2]
    lo=math.hypot(r-a,z); hi=math.hypot(r+a,z)
    return min(abs(lo-b),abs(hi-b)),hi+b


def directions(n=128):
    yield from (X,-X,Y,-Y,Z,-Z)
    for i in range(n):
        z=1-2*(i+.5)/n; phi=i*math.pi*(3-math.sqrt(5)); r=math.sqrt(1-z*z)
        yield np.array([r*math.cos(phi),r*math.sin(phi),z])


def main():
    counts={k:0 for k in 'ABCDFG'}; max_pos=0.; max_dir=0.; max_J=0.
    def witness(f,a,b,c,p,d):
        nonlocal max_pos,max_dir
        q=inverse(f,a,b,c,p,d); pp,dd,_=fk(f,a,b,c,q)
        max_pos=max(max_pos,norm(pp-p)); max_dir=max(max_dir,norm(dd-d))
        assert norm(pp-p)<TOL and norm(dd-d)<TOL,(f,p,d,q,pp,dd)
        counts[f]+=1
        return q
    # Equal full-workspace pair: independent geometric witnesses + common POE.
    for d in directions():
        for f in 'AD': witness(f,1.,.8,.3,np.array([1.,0.,0.]),d)
        for f in 'BF': witness(f,.5,1.,.2,np.array([.8,0.,0.]),d)
        witness('C',1.,1.,.5,.1*unit(np.array([1.,2.,3.])),d)
        witness('G',0.,1.,1.,O,d)
        witness('G',1.,.6,0.,1.6*X,d)
    # C analytic negative witness and positive direction at same p.
    d=np.array([-112.,15.,0.])/113.; p=1.99*X+.5*d; h=.995; r=math.sqrt(1-h*h)
    bound=h*d[1]*(1-2*r*r)-r*abs(d[0]); assert bound>0.0304 and norm(p)<1.5
    for f in 'AD': witness(f,1.,1.,.5,p,d)
    witness('C',1.,1.,.5,p,unit(p))
    for f in 'BF': witness(f,.5,1.,.2,1.4*X,X)
    assert norm(1.4*X+.2*X)>.5+1.
    # G regular fixture: verify physical FK, numerical rank and regular leaf.
    a,b,c=1.,.6,.3; d=np.array([1.,2.,2.])/3.; p=np.array([1.7,.2,.2])
    q0=np.array([0.,0.,math.atan2(2.,1.),-math.asin(2/3),0.]); pp,dd,Q0=fk('G',a,b,c,q0)
    assert norm(pp-p)<TOL and norm(dd-d)<TOL
    J=jacobian('G',a,b,c,q0); assert np.linalg.matrix_rank(J[:3],tol=1e-8)==3 and np.linalg.matrix_rank(J,tol=1e-8)==4
    dlambda=(d[0]*J[4]-d[1]*J[3])/(d[0]**2+d[1]**2)
    rank_leaf=np.linalg.matrix_rank(np.vstack([J[:3],dlambda]),tol=1e-8); assert rank_leaf==4
    min_gimbal=1.; max_virtual_frame_error=0.
    for s in np.linspace(0,2*math.pi,129):
        Q=Q0@rx(s); aa,bb,cc=zyz(Q)
        q=np.array([0.,0.,aa+math.pi,-bb,cc-math.pi]); pp,dd,QQ=fk('G',a,b,c,q)
        if s==0 or abs(s-2*math.pi)<1e-12:
            assert norm(np.arctan2(np.sin(q-q0),np.cos(q-q0)))<TOL
        assert norm(pp-p)<TOL and norm(dd-d)<TOL and norm(QQ-Q)<TOL
        min_gimbal=min(min_gimbal,abs(math.sin(q[3])))
        # Explicit world ZYZ pointing frame, with +z aligned to source +x.
        lam,beta,alpha=zyz(QQ@ry(math.pi/2))
        assert abs(math.atan2(math.sin(lam-math.atan2(2.,1.)),math.cos(lam-math.atan2(2.,1.))))<TOL
        assert abs(beta-math.acos(2/3))<TOL
        V=rz(lam)@ry(beta)@rz(alpha)
        max_virtual_frame_error=max(max_virtual_frame_error,norm(V-QQ@ry(math.pi/2)))
        assert max_virtual_frame_error<TOL
        J=jacobian('G',a,b,c,q)
        assert np.linalg.matrix_rank(J[:3],tol=1e-8)==3 and np.linalg.matrix_rank(J,tol=1e-8)==4
        dlambda=(d[0]*J[4]-d[1]*J[3])/(d[0]**2+d[1]**2)
        assert np.linalg.matrix_rank(np.vstack([J[:3],dlambda]),tol=1e-8)==4
    assert min_gimbal>0.66
    witness('G',a,b,c,p,d); assert abs(torus_T(a,b,p+c*X))>EPS
    assert distance_bounds(a,b,3*X)[0]>c
    assert abs(torus_T(a,b,1.5*X))>EPS
    for aa,bb,cc,pp,dd in [(0.,1.,1.,O,X),(1.,.6,0.,1.6*X,Y)]:
        qq=inverse('G',aa,bb,cc,pp,dd)
        assert np.linalg.matrix_rank(jacobian('G',aa,bb,cc,qq)[:3],tol=1e-8)<=2
    witness('G',0.,1.,1.,X,np.array([.5,math.sqrt(.75),0.]))
    assert abs(torus_T(0.,1.,X-X))>EPS
    for t in np.linspace(0,2*math.pi,65):
        witness('G',1.,.6,.6,X,np.array([math.cos(t),0.,math.sin(t)]))
    assert abs(torus_T(1.,.6,X-.6*Y))>EPS
    # Both radial branches: specifically choose negative signed wrist radius.
    witness('G',.4,1.,.2,.8*X,X)  # w=.6*x, obtained via negative radius
    # Verify distance bounds vs actual wrist samples and explicit extrema.
    rng=np.random.default_rng(61212)
    for a,b in [(1.,.6),(.4,1.),(1.,1.),(0.,1.)]:
        for _ in range(20):
            p=rng.uniform(-2,2,3); lo,hi=distance_bounds(a,b,p)
            for q1,q2 in rng.uniform(-math.pi,math.pi,(32,2)):
                w=rz(q1)@np.array([a+b*math.cos(q2),0.,-b*math.sin(q2)])
                dist=norm(p-w); assert lo-EPS<=dist<=hi+EPS and abs(torus_T(a,b,w))<1e-9
            # Witness extrema from circles in the two aligned meridional planes.
            r=math.hypot(p[0],p[1]); az=math.atan2(p[1],p[0]); v=np.array([r,0.,p[2]])
            ds=[]
            for center in (a*X,-a*X):
                radial=unit(v-center) if norm(v-center)>EPS else X
                for sign in (1,-1):
                    w=rz(az)@(center+sign*b*radial); assert abs(torus_T(a,b,w))<1e-9; ds.append(norm(p-w))
            assert abs(min(ds)-lo)<TOL and abs(max(ds)-hi)<TOL
    # Cross-check analytic Jacobian of every source geometry via FD.
    for f in 'ABCDFG':
        for q in rng.uniform(-2,2,(8,5)):
            a,b,c=1.,.8,.3; J=jacobian(f,a,b,c,q); h=1e-6; fd=[]
            for j in range(5):
                e=np.eye(5)[j]*h; p1,d1,_=fk(f,a,b,c,q+e); p2,d2,_=fk(f,a,b,c,q-e)
                fd.append(np.r_[p1-p2,d1-d2]/(2*h))
            max_J=max(max_J,float(np.max(np.abs(J-np.array(fd).T))))
    assert max_J<1e-8
    out={
        'status':'PASS', 'scope':'standalone numerical fixture checks only; no repository, certification, continuation or Pointing Lab acceptance',
        'physical_fk_witnesses':counts, 'g_regular_internal_roll_frames':129,
        'max_position_error':max_pos,'max_direction_vector_error':max_dir,'max_jacobian_fd_error':max_J,
        'C_negative_bound':float(bound),'C_negative_target_radius':norm(1.99*X+.5*np.array([-112.,15.,0.])/113.),
        'G_regular_ranks':{'position':3,'position_plus_direction':4,'position_plus_lambda':int(rank_leaf)},
        'G_regular_min_abs_sin_physical_wrist_middle_angle':min_gimbal,
        'G_regular_max_world_zyz_frame_error':max_virtual_frame_error,
    }
    print(json.dumps(out,indent=2))

if __name__=='__main__': main()
