"""Numerical cross-check for section 4 of 03_FAMILY_ATLASES.md.

Run at the repository root with the six-family source (c48dfd9) and dependencies.

    PYTHONPATH=src python docs/pointing_program/c_polar_probe.py

The physical UUR chain has unrestricted joints and no collisions. Fix one
noncollinear angle between target and heading, a positive tool offset, a
noncollapsed wrist triangle, and a strict-sign G. Estimate the critical r/|z|
for a missing heading at this angle. Below the estimate, sample headings.
Above it, reconstruct a predicted exclusion. Compare each against the
repository's two-chart direction solver, which checks feasible lifts by FK.

This is a floating-point experiment. It omits near-contact and degenerate
cases, makes no interval guarantees and never certifies a full pointing set.
The different angles tested belong to different queries. No search over all
angles, component tracing, changes to evidence or output files are involved.
"""

from dataclasses import dataclass
from math import hypot, sqrt

import numpy as np
from numpy.polynomial import Polynomial
from scipy.optimize import minimize_scalar

from grashof_workspace.pointing_families.c import direction

SEED = 914
TRIALS = 75
T = Polynomial([0.0, 1.0])


@dataclass(frozen=True)
class Trial:
    lengths: tuple[float, float, float]
    wrist_radius: float
    alpha: float  # dot product of the unit wrist vector with the heading


def roots_in_interval(poly: Polynomial) -> list[float]:
    return [float(v.real) for v in poly.roots() if abs(v.imag) < 1e-9 and abs(v.real) < 1.0]


def inner_max(lin: Polynomial, g: Polynomial) -> float:
    # Derivative of (1-t²)L²/G² factors into 2L/G³ times the polynomial below.
    # The discarded L roots and both endpoints have value zero. This also
    # handles L identically zero. G has a positive lower bound on its modulus.
    stat = (1 - T * T) * (lin.deriv() * g - lin * g.deriv()) - T * lin * g
    return max([0.0] + [(1 - t * t) * (lin(t) / g(t)) ** 2 for t in roots_in_interval(stat)])


def probe(trial: Trial) -> tuple[float, float] | None:
    """Return (critical ratio, minimizing nu), or skip outside the probe domain."""
    a, b, c = trial.lengths
    w, alpha = trial.wrist_radius, trial.alpha
    if not (abs(a - b) < w < a + b and abs(alpha) < 1 and c > 0):
        return None
    h = (w * w + a * a - b * b) / (2 * a * w)
    s, eta = sqrt(1 - h * h), sqrt(1 - alpha * alpha)
    rho = hypot(w + c * alpha, c * eta)
    x, y = (w + c * alpha) / rho, c * eta / rho
    g = (w - a * h) * eta + a * s * alpha * T - w * eta * s * s * (1 - T * T)
    # Check endpoints and the interior vertex. Skip all sign changes, roots
    # and small margins in the length units of this seeded experiment.
    values = [g(t) for t in [-1.0, 1.0, *roots_in_interval(g.deriv())]]
    if min(values) <= 1e-6 and max(values) >= -1e-6:
        return None

    f = s * eta * (a - h * w)
    lin_h = -s * (a * alpha + s * w * eta * T)
    lin_a, lin_b = f * x + lin_h * y, lin_h * x - f * y

    def objective(nu: float) -> float:
        return nu * nu + inner_max(lin_a + lin_b * nu, g)

    bound = sqrt(objective(0.0))  # objective(nu) >= nu²
    if bound < 1e-5:
        return None
    result = minimize_scalar(
        objective, bounds=(-bound, bound), method="bounded", options={"xatol": 1e-11}
    )
    if not result.success:
        raise RuntimeError(f"Minimization failed for {trial}: {result.message}")
    critical = sqrt(result.fun)
    if not 1e-5 < critical < 500:
        return None
    nu = float(result.x)

    # In the target frame (p_hat, ell, e3) the scaled vertical is (1,nu,N).
    # Picking a ratio fixes p_hat. Rotating ell about p_hat then varies the
    # heading while keeping the same angle mu and wrist radius.
    mu = x * alpha + y * eta
    perpendicular = x * eta - y * alpha
    for factor, expected in [(0.95, True), (1.05, False)]:
        ratio = factor * critical
        scale = hypot(ratio, 1)
        p_hat = np.array([ratio, 0.0, 1.0]) / scale
        tangent = np.array([-1.0, 0.0, ratio]) / scale
        if expected:
            # Eleven grid points and the projected minimizer, possibly repeated.
            cosines = [*np.linspace(-1, 1, 11), np.clip(nu / ratio, -1, 1)]
        else:
            cosines = [nu / ratio]
        for cosine in cosines:
            ell = cosine * tangent + np.array([0.0, sqrt(1 - cosine**2), 0.0])
            d = mu * p_hat + perpendicular * ell
            target = rho * p_hat
            if abs(np.linalg.norm(target - c * d) - w) > 1e-11:
                raise ArithmeticError(f"Wrist radius changed for {trial}")
            actual = direction(trial.lengths, target, d).feasible
            if actual is not expected:  # UNKNOWN is also a failed cross-check.
                raise AssertionError(
                    f"{trial} ratio={ratio} nu={nu} p={target} d={d} "
                    f"expected={expected} got={actual}"
                )
    return critical, nu


def main() -> None:
    # Existing partial-control wrist and direction from POINTING_FAMILY_C.md.
    control = Trial((1.0, 1.0, 0.5), 1.99, -112 / 113)
    estimate = probe(control)
    if estimate is None:
        raise AssertionError("The nondegenerate C control was skipped")
    rng = np.random.default_rng(SEED)
    count = 0
    for draws in range(1, 3001):
        a, b, c = map(float, rng.uniform(0.2, 1.7, 3))
        w = float(rng.uniform(abs(a - b), a + b))
        alpha = float(rng.uniform(-1, 1))
        if probe(Trial((a, b, c), w, alpha)) is not None:
            count += 1
            if count == TRIALS:
                break
    if count != TRIALS:
        raise AssertionError(f"Only {count} eligible trials")
    print(f"C control, fixed angle only: critical r/|z| ≈ {estimate[0]:.8g}")
    print(f"Seed {SEED}: {count} eligible random cases in {draws} draws plus 1 control")
    print(f"At 0.95 times each estimate: {12 * (count + 1)} feasible checks passed")
    print(f"At 1.05 times each estimate: {count + 1} excluded headings confirmed numerically")
    print("Zero mismatches or unknowns. No whole-sphere or boundary certification.")


if __name__ == "__main__":
    main()
