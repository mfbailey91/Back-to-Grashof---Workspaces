"""Continuous rim-segment wrist-pitch turn, with explicit free-family dwells."""

from math import atan2, cos, hypot, pi, sin, sqrt

from .model import Angles, Query
from .motion import MotionEvent, Path, axis_path
from .wrist import wrist_lifts, wrist_rim


def wrist_pitch_path(query: Query) -> Path | None:
    """One turn with singular configurations and pauses allowed on the driven axis."""
    if not query.c:
        lifts = wrist_lifts(query, 0., 0.)
        return axis_path(query, lifts[0], 5) if lifts else None
    rim = wrist_rim(query)
    if rim is None:
        return None
    azimuth = atan2(rim.y, rim.x)
    midpoint = pi/2
    elbow_pause = 1. if rim.zero_forearm else 0.
    first_end = pi + elbow_pause
    second_start = first_end + 1.
    second_end = second_start + first_end
    end = second_end + 1.
    first_rim = (midpoint, midpoint + elbow_pause) if elbow_pause else (midpoint,)
    anchors = first_rim
    if rim.horizontal == 0. and rim.y and query.z and not rim.zero_forearm:
        # Around a strip contact, H = |v_y sin(q5)|. Resolve the
        # azimuthal change as H crosses the fixed |z| scale of G.
        width = abs(query.z) / rim.y
        anchors = tuple(sorted({*anchors, *(midpoint + direction * multiple * width
                                            for direction in (-1, 1)
                                            for multiple in (.25, .5, 1., 2., 4.)
                                            if 0. < multiple * width < midpoint)}))
    breakpoints = (*anchors, first_end, second_start,
                   *(second_end - t for t in reversed(anchors)), second_end)
    events = [
        MotionEvent(first_end, "wrist-pole-dwell", "Rotate free wrist yaw at fixed pitch.",
                    (4,), second_start),
        MotionEvent(second_end, "wrist-pole-dwell", "Rotate wrist yaw back to its starting lift.",
                    (4,), end),
    ]
    if rim.zero_forearm:
        events.extend((
            MotionEvent(midpoint, "zero-forearm-dwell", "Effective forearm vanishes.",
                        (3,), midpoint + elbow_pause),
            MotionEvent(second_end - midpoint - elbow_pause, "zero-forearm-dwell",
                        "Retrace the free elbow rotation.", (3,), second_end - midpoint),
        ))
    elif rim.zero_ground:
        events.extend(MotionEvent(time, "zero-ground-contact", "Projected ground vanishes.",
                                  (2,)) for time in (midpoint, second_end - midpoint))
    elif rim.horizontal == 0.:
        events.extend(MotionEvent(time, "yaw-sheet-contact",
                                  "Rim meets the lateral strip. The chosen yaw sheet continues.")
                      for time in (midpoint, second_end - midpoint))

    def outbound(t: float) -> Angles:
        if rim.zero_forearm and midpoint <= t <= midpoint + elbow_pause:
            yaw = (query.theta or 0.) - atan2(rim.y, rim.horizontal)
            return yaw, atan2(-query.z, rim.horizontal), pi*(t-midpoint), azimuth+pi, pi

        phase = t if t <= midpoint else t - elbow_pause
        delta = phase - midpoint
        if phase == 0.:
            radial, sine = 0., 1.
        elif phase == pi:
            radial, sine = 0., -1.
        else:
            radial, sine = cos(delta), -sin(delta)
        q5 = pi/2 + phase
        H = hypot(rim.horizontal, rim.y * sine)
        yaw = (query.theta or 0.) - atan2(rim.y * radial, H) if query.r else 0.
        bearing = atan2(-query.z, H)

        # Express changes from the selected rim directly in sin(q5)^2.
        # This avoids subtracting nearly equal O(1) terms at h=0 or g=0.
        inward = sine*sine / (1. + radial)
        ds = -rim.x * inward
        vx, vy = rim.forearm_x + ds, query.c * sine
        correction = (rim.y * sine)**2 - ds*(2*rim.forearm_x + ds) - vy*vy
        if rim.zero_ground and delta == 0.:
            return yaw, -pi/2, 0. if rim.negative_forearm else pi, azimuth+pi, q5
        # The ellipse slack on the center–rim segment is the chord of
        # the two exact endpoint slacks plus its nonnegative curvature.
        # Twice its square root is the triangle cross term at both angles.
        margin = (inward * rim.center_margin + radial * rim.rim_margin
                  + radial * inward * rim.curved_term)
        cross = 2 * sqrt(margin)
        elbow = atan2(cross, rim.elbow_numerator + correction)
        shoulder = bearing - atan2(cross, rim.shoulder_numerator + correction)
        forearm_phase = atan2(vy, vx)
        if rim.negative_forearm and delta >= 0.:
            forearm_phase += 2*pi
        return yaw, shoulder, elbow - forearm_phase, azimuth + pi, q5

    def at(t: float) -> Angles:
        if t <= first_end:
            return outbound(t)
        if t <= second_start:
            q1, q2, q3, q4, q5 = outbound(first_end)
            return q1, q2, q3, q4 - pi*(t-first_end), q5
        if t <= second_end:
            q1, q2, q3, _, q5 = outbound(second_end-t)
            return q1, q2, q3, azimuth, 3*pi-q5
        q1, q2, q3, _, q5 = outbound(0.)
        return q1, q2, q3, azimuth + pi*(t-second_end), 3*pi-q5

    # In the yaw frame, q1 contributes lateral derivative H. The planar
    # derivatives of q2 and q3 have determinant a*h*sin(delta).
    return Path(5, at, (0, 0, 0, 0, 1), "M-wrist-rim", dwell=True,
                regular=True if rim.strict_segment else None,
                parameter_end=end, breakpoints=breakpoints,
                events=tuple(sorted(events, key=lambda event: event.parameter)))
