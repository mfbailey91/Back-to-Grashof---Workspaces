# Work 02 implementation review · URU

**16 December 2026 · Request changes before publishing joint-limited workspace volumes.**

The integrated lab is reproducible. It also exposes a useful kinematic result. **For the included five-stop profile, every arm in the atlas has an empty full-pointing set.** This finding follows from the geometry. A separate numerical check found a specific forbidden heading at every surviving candidate.

## 1. The reach mesh can lose an entire workspace · P1

In `uru_model.js` lines 120–132 and 231–245, reach with additional stops is inferred by testing a finite set of tool directions at each point. There may be feasible positions at which the admissible directions have zero spherical area. This makes a uniform direction search fundamentally unreliable for reach.

Choose $(a,b,c)=(1,1,0.25)$, restrict only $q_5$ and leave the other joints free. At 52 spatial divisions and 126 directions the results were

| Wrist pitch | Reported reach volume | Guaranteed reach volume, at least |
|---|---:|---:|
| Locked at zero | 0 | 47.64749 |
| ±0.1° | 11.38972 | 47.64749 |
| ±1° | 42.13883 | 47.64749 |

Setting $q_4=q_5=0$ aligns the last two links. The shoulder and elbow sweep the entire spherical shell of radii $0.25$ through $2.25$ with effective lengths $1$ and $1.25$. The lower bound is $4\pi(2.25^3-0.25^3)/3$. With $q_5$ locked at zero it is also exact. In that case the squared radius is $a^2+b^2+c^2+2ab\cos q_3+2c(b+a\cos q_3)\cos q_4$. For $a=b=1$, this is $c^2+2(1+\cos q_3)(1+c\cos q_4)$, bounded below by $c^2$.

The inverse solver accepts $p=(1.25,0,-1)$, $d=+x$ with $q=(0°,90°,-90°,0°,0°)$. Nevertheless the locked mesh has zero reachable triangles at 32, 52, 76 and 100 divisions using 126 directions.

**Change first.** Compute positional existence directly over admissible configurations. Start with the locked-wrist shell as a positive control, and use validated existence or exclusion bounds for general profiles. Keep unresolved cells distinct from empty cells. Increasing the number of direction probes cannot address zero-area feasible direction sets.

## 2. The five-stop preset has a geometric exclusion · P1 for interpretation

The implementation labels purple cells as passing a finite sample. That label is accurate. The physical interpretation is now stronger than the sample result. Use this profile as a negative control for full pointing.

| Joint | Physical interval |
|---|---|
| Shoulder yaw $q_1$ | −60° to 60° |
| Shoulder pitch $q_2$ | −135° to 120° |
| Elbow $q_3$ | 15° to 145° |
| Wrist yaw $q_4$ | −165° to 165° |
| Wrist pitch $q_5$ | −165° to 165° |

### Proof for the current URU axes and positive link lengths

Let $p$ be a putative full-pointing target, $\rho=\lVert p\rVert$, $r=\sqrt{p_x^2+p_y^2}$. Let the allowed wrist radii from the elbow interval be $[L,U]$.

1. Even with the shoulder pitch and both wrist joints freed, the projected wrist disk must fit within the allowed yaw sectors. Hence $r\sin60°\ge c$, so $r>c$. No wrist in the requested sphere is vertical. The radial condition becomes $L+c\le\rho\le U-c$.
2. The elbow excludes both the straight and folded extrema. Thus $L>|a-b|$ and $U<a+b$. The necessary condition $2c\le U-L<2\min(a,b)$ gives $b>c$. It also gives
   $$
   |a-(b-c)|\le |a-b|+c < \rho < a+b-c .
   $$
3. In the yaw plane containing $p$, choose the positive-elbow two-link construction $p=a e+(b-c)f$ with unit upper-arm and forearm directions $e,f$. This is possible by the strict triangle inequalities. Use signed horizontal reach for the opposite yaw sector.
4. Demand $d=-f$. Its required wrist is $w=p-cd=a e+b f$. This wrist has the same horizontal bearing as $p$ because $r>c$ and both are in the same vertical plane. There is at most one allowable yaw modulo a turn because the yaw interval spans less than 180°. The elbow interval admits only the positive sheet. The shoulder pitch is then fixed modulo a turn. If any of these angles violates a stop, the request is already excluded.
5. Otherwise the wrist must point along local $-x$. In these axes the direction is $(\cos q_4\cos q_5,\sin q_4\cos q_5,-\sin q_5)$. Reaching $-x$ requires $(q_4,q_5)=(180°,0°)$ or $(0°,180°)$ modulo turns. Both violate the specified travel.

Every possible target therefore lacks a direction. This proves emptiness for this preset with positive $a,b,c$, allowing every assembly. It says nothing universal about arbitrary five-joint profiles, roll or path connectivity.

### Direct check on the delivered grids

I enumerated the same positive-margin grid nodes as the exporter using 52 divisions and 126 directions. I constructed the missing request independently at each survivor, checked its geometry by forward kinematics with a deliberately forbidden wrist half-turn, and submitted the request to the limited inverse.

| Atlas arm | Nodes passing all samples | Constructed directions rejected |
|---|---:|---:|
| 02 | 27 | 27 |
| 03 | 1 | 1 |
| 06 | 22 | 22 |
| 10 | 260 | 260 |
| Other six | 0 | 0 |
| **Total** | **310** | **310** |

The earlier Work 02 control at 54 directions also rejected the constructed direction at all 1,339 surviving nodes. The 126-direction control had no survivors.

For a direct example use case 03 with lengths $(1.4,1.1,0.5)$, $p=(0.5971153846153845,0,-1.194230769230769)$ and $d=(0.8375864460328166,0,0.5463048099935744)$. The sample mask returns 3, indicating that all tests passed. The inverse returns NO for the displayed request.

**Change.** Add the proof-based exclusion and the case 03 witness as tests. Keep the sampled data available for diagnosing resolution. Give the analytic result precedence when reporting physical coverage for this profile.

## 3. The reconstructed full mesh can exceed the reach mesh · P1

All physical full-pointing sets must be contained in reach. In `uru_model.js` lines 231–245, the two surfaces use different discretizations. A narrow normalized shell can fit between grid samples.

Set $(a,b,c)=(1,1,0.001)$, yaw ±45° and elbow 45° to 46°, other joints free. The independent full-volume integral is approximately 0.101402.

| Divisions | Reach mesh | Full mesh |
|---|---:|---:|
| 32 | 0.000649 | 0.100688 |
| 52 | 0.000947 | 0.101133 |
| 76 | 0.002426 | 0.101277 |
| 100 | 0.005256 | 0.101329 |

At 52 divisions the full mesh has about **107 times** the reported reachable volume. Even the highest UI setting violates containment. The existing opposing-edge test can pass for both meshes.

**Change.** Split the reach construction at radial and yaw events, refine narrow bands, and add geometric inclusion and volume checks before export. Flag an unresolved reconstruction if the check fails. Simply adding the full mesh to the reach mesh would still omit partial-only regions.

## 4. Boundary decisions disagree · P1

For the broad two-stop profile and $(1,1,0.1)$, compare the authored decimal requests in `uru_inverse.js` lines 89–99 and 124–158.

| Target | Direction | Expected | Observed |
|---|---|---|---|
| $(0.0801,0.0601,1)$ | $(0.8,0.6,0)$ | YES | NO |
| $(0.0601,0.08010000000000002,1)$ | $(0.6,0.8,0)$ | NO | YES |

The first wrist has equal horizontal components of 0.0001, exactly on the closed 45° stop. The second wrist has $y>x$ by $2\times10^{-17}$. Subtracting before the angle comparison reverses these decisions. Small residuals alone cannot establish which side of a physical stop is admissible.

A second inconsistency uses $(1,1,0)$ with free travel. Rotate a radius-2 target to azimuth 90° using `v3_base.js` line 22. The resulting Cartesian array gives FULL in the sphere layer and NO for $+x$ in the inverse. `pointing_math.js` line 117 and the inverse apply different interpretations to the same small component.

**Change.** Carry authored and derived input provenance across panels. Use signed Cartesian tests for yaw sectors and bound subtraction error before declaring an exhaustive NO or accepting a boundary witness.

## 5. Topology and reproducibility · P2

- **Reach topology.** The image of a connected five-dimensional joint box under continuous FK is connected. Seven of ten exported five-stop any-hit meshes had multiple positive-volume boundary components. Cases 01, 03, 04, 05, 07, 08 and 09 had 3, 2, 12, 11, 8, 13 and 5 respectively. The W control had 4. These are sampling artifacts or unresolved connections. Do not infer physical islands from them. The argument applies to reach, with no collisions or disjoint joint intervals.
- **Resolution changes.** `uru_ui.js` lines 54 and 120 send the chosen resolution and direction count. `lab_workspace_view.js` lines 71 and 77 force 40 and 126. `enhancements.js` lines 544–550 drop both on return. W at 52/54 gives 0.866159 candidate volume and 15,956 triangles. The lab at 40/126 gives zero. Preserve the original query or explicitly identify the separate preview.
- **Stale queries.** `uru_ui.js` lines 149, 173 and 213 apply geometry and target forms separately. With the narrow control, change the target from $(1,0,0)$ to $(0,1,0)$ and press Rebuild. The shown fields can differ from the request behind the badges, link and JSON until Test request runs. Mark the request pending or apply both forms together.
- **Custom geometry.** On the older atlas route, `enhancements.js` line 548 sets the gallery URL before adding custom lengths. `workspace_atlas/gallery.js` line 392 defaults to case 03 if no preset matches. This can replace the Work 02 arm on return.

## Scope and reproduction

I reviewed the integrated copy in `outputs/Pointing_Lab_02` and checked it against the separate corrective worktree. The patch still applies. The worktree itself lacks the integrated URU files. No project files were edited.

All 222 checksum entries matched. The 34 OBJ files, volume table and profiles regenerated byte-for-byte. The corrective Work 01A–05 tree passed the 25 earlier review groups. The patched Python overlay passed 403 targeted tests. The Work 02 JavaScript regression suite passed. These checks do not include a fresh live-browser session.

Run the companion diagnostic with Node from the integrated package folder or pass the package folder as the first argument. It reads the lab source and exported OBJ files and writes a JSON ledger to standard output. Its numeric comparisons supplement the argument above.

```sh
node /path/to/review_uru_02.cjs "/path/to/Pointing_Lab_02"
```

The reviewed patch SHA-256 is `96c89840409c9093062ed5debb311e2d4b3ad4482a93f3a39cf2859822771acd`.
