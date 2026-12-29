"""Exact unlimited full-pointing torus for one grounded KUKA elbow plane."""

from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class GroundedTorus:
    """Fixed-J1 unlimited control in the local XZ elbow plane.

    The wrist workspace is the closed tube of radius b about the radius-a
    elbow circle. Requiring its containment of the entire wrist sphere
    leaves the tip tube of radius b-c. At c=b only the elbow circle remains.
    """

    major: Fraction = Fraction(400)
    forearm: Fraction = Fraction(390)
    tool: Fraction = Fraction(118)

    def __post_init__(self):
        for name in ("major", "forearm", "tool"):
            object.__setattr__(self, name, Fraction(getattr(self, name)))
        if not self.major > self.forearm > 0 or self.tool < 0:
            raise ValueError("grounded torus requires a > b > 0 and a nonnegative tool")

    @property
    def minor(self) -> Fraction | None:
        return self.forearm - self.tool if self.tool <= self.forearm else None

    @property
    def dimension(self) -> int | None:
        minor = self.minor
        return None if minor is None else 1 if minor == 0 else 3

    def contains(self, tip_mm) -> bool:
        """Test a local point exactly, with the lift along Y normal to the plane."""
        x, y, z = map(Fraction, tip_mm)
        minor = self.minor
        if minor is None:
            return False
        projected2 = x*x + z*z
        residual = projected2 + y*y + self.major**2 - minor**2
        # residual is strictly positive since minor <= b < a. Squaring
        # residual <= 2 a sqrt(projected2) therefore retains the exact set.
        return residual**2 <= 4*self.major**2*projected2

    @property
    def surface_area_over_pi_squared(self) -> Fraction:
        minor = self.minor
        return Fraction(0) if minor is None else 4*self.major*minor

    @property
    def volume_over_pi_squared(self) -> Fraction:
        minor = self.minor
        return Fraction(0) if minor is None else 2*self.major*minor**2
