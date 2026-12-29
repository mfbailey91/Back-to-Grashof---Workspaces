# KUKA LWR axial length law

This proof covers the static geometry transcribed from Zacharias Table B.2 and Figure B.2. It uses the shoulder origin, upper link a = 400 mm, forearm b = 390 mm and a tool offset c along the marked terminal direction. J1–J7 have independent closed intervals of ±170°, ±120°, ±170°, ±120°, ±170°, ±130° and ±170°. The task specifies a tip and a direction with free roll. The model assumes rigid links and excludes collision constraints. The nominal tool is 118 mm. [Physical source and verification](SOURCES_06K0.md)

## Necessary bounds in every spatial direction

Write ρ = |p| for the tip radius, w = p − cd for the requested wrist and s = |w|. The elbow stop requires

```text
s² ≥ m² = a² + b² − ab = 156100 mm².
```

For an outward heading, s = |ρ − c|. If 0 ≤ c < m, this gives ρ ≥ m + c. The origin has s = c for every heading and fails the same floor. For the opposite heading, s = ρ + c. The triangle law gives the same angle γ between the forearm and w for every elbow at this wrist.

```text
cos γ = (s² + b² − a²) / (2sb).
```

The tool is antiparallel to w. Its required angle to the forearm is 180° − γ, so the wrist stop requires γ ≥ 50°. Since a > b, the quadratic s² − 2b cos(50°)s + b² − a² has one positive root, X. The inequality is equivalent to s ≤ X. Hence every all-heading tip obeys m + c ≤ ρ ≤ X − c. For the nominal c = 118 mm, the necessary lower and upper radii are 513.094925 and 398.664716 mm. Their separation proves emptiness. Alternate elbows and prefix settings obey the same two bounds.

## Sufficiency on the upper axis

Let p = ρ ẑ with m + c ≤ ρ ≤ X − c. For each d choose a J1 representative in [−90°, 90°] with the vertical plane containing d. A pole can use J1 = 0°. In this plane let θ be the signed wrist polar angle measured from +z, δ the signed tool angle, and β = wrap(δ − θ). Choose σ = sign(β), with +1 at zero. Then m ≤ s ≤ X, and define α by cos α = (s² + a² − b²)/(2sa).

The signed home axes for J2, J4 and J6 are −y, +y and −y at J1 = 0°. Set J3 and J5 to zero. The physical solution is

```text
q2 = σ α − θ
q4 = σ (α + γ)
q6 = σ γ − β
```

The upper-link, forearm and tool angles are then θ − σα, θ + σγ and θ + β. The triangle identities a sin α = b sin γ and a cos α + b cos γ = s give the requested wrist, and adding cd gives the tip. J7 may take any legal value. It changes terminal roll while preserving tip and direction.

Both cosines are increasing on the wrist interval. For γ the derivative is positive since a > b. For α it is positive because m² > a² − b². At m, γ < 90° and α < 60°. At X, γ = 50°. Therefore |q6| = ||β| − γ| ≤ 130°. The same triangle with the elbow radius inequality gives |q4| ≤ 120°. The wrist lies on a sphere of radius c centered at ρ ẑ, with ρ > c, so

```text
sin |θ| ≤ c / ρ ≤ C* / (m + C*) < sin 8°.
```

Thus |q2| < 68°. Together these prove every heading at all positive-axis radii in the closed interval and establish existence for 0 ≤ c < m exactly when c ≤ C* = (X − m)/2. The all-heading quantifier permits a different prefix and a different elbow for different directions.

At C* ≈ 60.784895282925 mm, the axis interval reduces to R* = (m + X)/2 ≈ 455.879820585693 mm. Its outward pole is on the elbow stop and its inward pole on the wrist stop. The tests preserve both contacts and cover exact symbolic C* − 1/1000 and C* + 1/1000 mm. At c = 0 and ρ = m all headings share the elbow-radius contact. A rounded radius near an exact event only receives a decisive comparison when the enclosing bounds separate.

## Two spatial exclusions

A strict off-axis counterexample inside the radial bounds has c = 40 mm, p = 450e and e = (40, 0, −399)/401. The inward heading d = −e fixes w = 490e. Every elbow lies in a circle centered at (k/490)e, with k = (490² + a² − b²)/2. Its perpendicular displacement has norm at most a, so every elbow satisfies

```text
E_z ≤ (k/490)(−399/401) + a(40/401) < −200 mm.
```

The shoulder prohibits E_z < a cos 120° = −200 mm. The independent reader uses the actual circle radius and squared projected extent to verify the exclusion. This example limits spatial use of the radial bounds.

A separate theorem covers c ≥ m. The two radial requirements still hold. At the origin, choose any direction to obtain both. The outward inequality permits ρ ≥ c + m or ρ ≤ c − m. The first branch would give ρ + c ≥ 3m > X, impossible under the inward requirement. In the remaining branch choose a unit tool direction with horizontal components d_xy = p_xy/c and positive d_z. Since ρ < c, cd has greater vertical coordinate than p and the wrist lies on the lower axis. The reverse triangle inequality gives s = |p − cd| ≥ c − ρ ≥ m. The wrist equation fixes the same vertical elbow coordinate for all azimuths,

```text
E_z = −(s² + a² − b²)/(2s) ≤ −(m² + a² − b²)/(2m) < −a/2.
```

The first inequality follows from the positive derivative for s ≥ m. A squared comparison verifies the final strict inequality, including the c = m endpoint.

## Reopening the evidence

The producer encloses cos 50° as the unique root of 4(4u³ − 3u)² − 3 on (1/2, 3/4) and uses integer square-root rounding for m and X. The reader uses independent rational Taylor bounds for sine and cosine and checks the exact squared guards again. The symbolic inequalities establish the universal and exclusion claims. The finite controls and 20,001-heading screw-FK sweep are replayed separately and measure agreement with the constructed poses.

Run from the 06K.2 source checkout with its Python dependencies available. Set `run` to a new local run directory.

```sh
PYTHONPATH=src python scripts/pointing_06k2_axial.py build --output "$run/axial"
PYTHONPATH=src python scripts/pointing_06k2_axial.py verify --output "$run/axial"
PYTHONPATH=src python -m pytest -q tests/test_pointing_06k2_axial.py
```
