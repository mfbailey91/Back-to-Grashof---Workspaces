"""Global strip and clipping inequalities for the calibrated Typical90 shapes."""

from fractions import Fraction as Q

from ...uru_02g5 import patches
from . import arm_support


def strip_polynomial(lengths, radius, cosine):
    """Exact squared h on the middle strip when r and cos(psi) are rational."""
    a, b, c = lengths
    r, w = Q(radius), Q(cosine)
    t0 = (r*r + a*a - b*b - c*c) / (2*a)
    k = b*c/a
    return r*r - (t0+k*w)**2 - c*c*(1-w*w)


def certify(physical):
    """Read the historical Arm 02 coverage proof, including unit rescaling."""
    profile = patches.bind(physical)
    if (profile.a/profile.c, profile.b/profile.c) != (Q(8), Q(6)) or profile.shell != "NONEMPTY":
        raise ValueError("coverage scope is the admitted Arm 02 pilot shape")
    return _certify(profile, transfer=False)


def certify_transfer(physical):
    """Read coverage for one of the three literal calibrated Typical90 cards."""
    case = arm_support.physical_case(physical)
    if case == "02-typical90":
        return certify(physical)
    return _certify(arm_support.bind(physical), transfer=True)


def _certify(profile, *, transfer):
    """Bind the complete signed radial-domain inequalities to the physical card.

    The interval lower end comes from the inherited outward radial enclosure.
    The monotonic and factorized inequalities hold for every real r and w in
    the stated ranges, including the limiting outer corner.
    """
    a, b, c = profile.lengths
    low = profile.inner.lo
    outer = profile.outer
    rear_radius = b-c
    k = b*c/a
    min_height = (low*low + a*a - b*b - c*c)/(2*a)
    margin = k*min_height - (c*c-k*k)
    if not (0 < a-rear_radius < low <= profile.inner.hi < outer == a+rear_radius
            and 0 < k <= c and min_height > 0 and margin > 0):
        raise ValueError("global strip inequalities are not separated")
    notch_ratio_upper = 2*a*c/(b*low)
    # The notch boundary azimuth is 170°−asin(d_eff/rho). For a
    # strictly rearward notch it suffices that asin(d_eff/rho)<80°.
    # Monotonicity of asin reduces this to the exact squared inequality.
    limit = patches.rear_angles()[0].square().lo if transfer else Q(1, 2)
    if not notch_ratio_upper < limit:
        raise ValueError("the removed angular disk does not stay in the negative-X hemisphere")
    pole_deficit = a*c/(b*outer)
    if not (0 < pole_deficit < 1 and strip_polynomial((a, b, c), outer, 1) == 0
            and strip_polynomial((a, b, c), outer, 0) > 0):
        raise ValueError("outer pole cancellation failed")
    answer = {
        "schema": "uru.02h2.arm02-coverage.v1",
        "physical_id": profile.identity, "frame": "shoulder XYZ", "units": "model",
        "authority": "closed calibrated Typical90 chart and exact rational inequalities",
        "radial": {"inner_enclosure": profile.inner.json(), "outer": str(outer),
                   "strict_lower_margin_to_rear_sphere": str(low-(a-rear_radius))},
        "middle_strip": {
            "parameters": ["r", "w=cos(psi)"], "cosine_range": ["0", "1"],
            "k": str(k), "minimum_height": str(min_height),
            "decrease_margin": str(margin),
            "square": "D=r^2-(t0+(bc/a)*w)^2-c^2*(1-w^2)",
            "derivative_bound": "dD/dw <= -2*(k*t0_lower-(c^2-k^2)) < 0",
            "minimum_factorization": "D(r,1)=(r+t1)*(r-(a-b+c))*(a+b-c-r)/(2*a)",
            "zero_set": "r=a+b-c and w=1 only, on each signed outer corner",
        },
        "angular_clip": {
            "reflection_variables": ["abs(y)", "abs(z)"],
            "azimuth_convention": "theta measured from +X, acute branch of arcsine",
            "half_width_below_t1": "170deg-asin(d_eff/sqrt(r^2-Z^2))",
            "low": "d_eff=c when Z<=t0",
            "middle": "d_eff=sqrt(c^2-u^2) when t0<=Z<t1",
            "high": "all azimuths at Z>=t1, including the rear arc at Z=t1",
            "strict_carrier_clip": "0<=d_eff<sqrt(r^2-Z^2) below t1",
            "omitted_region": "a single rear angular disk for each admitted radius",
        },
        "exposed_sides": {
            "radial-inner": "r>=r_inner at a strict admitted angular point, outward toward origin",
            "radial-outer": "r<=r_outer at a strict admitted angular point, outward away from origin",
            "rear-cap": "2*a*(Z-t1)>=0 in the omitted-yaw sector",
            "middle-lateral": "d>=sqrt(c^2-u^2), with decreasing d as absolute azimuth grows",
            "low-lateral": "d>=c, with decreasing d as absolute azimuth grows",
        },
        "pole": {
            "sine_squared_of_azimuth_deficit": str(pole_deficit),
            "cancelled_ratio": "(c^2-u^2)/(r_outer^2-Z^2)=(a/b)*(c+u)/(r_outer+Z)",
            "sector_half_angle": "170deg-asin(sqrt(a*c/(b*r_outer)))",
            "rim": "one physical point per signed pole, with no azimuth at the point",
            "local_disk_coordinates": "radial stereographic chart (y,z)/(r+x), with excluded -X center",
        },
    }
    if transfer:
        extrema_margin = 3*margin-(c*c-k*k)
        if extrema_margin <= 0:
            raise ValueError("the supported middle trim extrema guard could not be transferred")
        answer["schema"] = "uru.02h4.typical90-coverage.v1"
        answer["angular_clip"].update({
            "d_eff_squared_over_rho_squared_upper": str(notch_ratio_upper),
            "cosine_10_degrees_squared_lower": str(limit),
            "rear_range_bound": "d_eff/rho < cos(10deg) implies omitted azimuth has x < 0",
            "bound_source": "r−Z >= (b/a)(c−u) below t1; the low strip attains its largest ratio at u=0",
            "radial_disk_star_shaped": "Along a ray in YZ in the rear hemisphere, h is nonnegative and d and Z increase. "
                                       "The removed region ends at a single boundary point in that angular direction.",
        })
        answer["middle_strip"]["middle_trim_extrema_monotonic_margin"] = str(extrema_margin)
        answer["pole"]["local_link_guards"] = arm_support.domain_proof(profile)
    return answer
