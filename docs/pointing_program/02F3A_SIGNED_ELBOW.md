# 02F.3A signed elbow views

The assembly is determined by the sign of the sine of the source elbow
angle \(Q_3=s_3(q_3-o_3)\). A positive source elbow can therefore
have a negative physical angle or a physical lift beyond one revolution.
The signed inspector retains the full original request and selects the
corresponding inverse branches. Each candidate still has to satisfy the
original physical stops for all five joints.

## Exact projection and contact ownership

The projection names every canonical Q3 component of the physical parent.
Each row records the calibrated literal endpoints and the original endpoint
sides, which exchange roles when \(s_3=-1\). Split the component at all
integer multiples of a half turn. Each regular interval carries its source
sign and turn. Exact collinear contacts are separate points at the split
locations and are admitted in both closed incident views, provided the
physical component contains the point. This includes a lock at a collinear
contact. An unrestricted joint uses the corresponding half-turn parity over
all integer turns.

Rational degree endpoints have exact half-turn indices. A nonzero rational
radian endpoint uses directed bounds for \(\pi\). If those bounds cannot
order the endpoint against a half turn, the whole signed view is
UNCOMPUTED. The same status applies when a finite component exceeds the
documented half-turn inventory bound. The union remains separately
available.

The projection reader checks the physical profile, calibration, endpoint
ownership, adjacency and complete turn inventory directly. A cover embeds
the checked projection and binds it to its own policy and the original
physical request. A signed exclusion describes its signed view only.
Full-pointing NO for the physical parent requires evidence covering the
union of its admissible assemblies.

## Replay

Run the focused source tests with
`PYTHONPATH=src python -m pytest tests/test_uru_02f3a_signed_view.py`.
The following command saves the physical inputs, exact selected-direction
checks, independently reopened FK realizations, signed projections and
union and signed cover certificates. The input is the physical request
contract from the review kit.

```sh
PYTHONPATH=src python scripts/check_uru_02f3a_signed.py \
  --inputs /path/to/URU_02F3A_Codex/contracts/requests.json \
  --output /path/to/fresh-signed-evidence
```
