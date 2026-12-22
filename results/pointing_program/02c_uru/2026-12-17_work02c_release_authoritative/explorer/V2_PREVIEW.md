# Pointing Laboratory V2 preview

Open [V2 preview](v2.html) or [the original laboratory](index.html) offline
with this directory intact.

Panel 1 has independent **Reachable** and **Full pointing** overlays.
Both share the scale, shoulder origin and camera of the arm. Gray shows
reachable workspace and teal shows the subset with every pointing direction
available across assemblies. Translucent cutaways expose the shell cavities
and the arm. The dashed gold segment represents virtual ground. The
position and FK residuals occupy fixed fields below the arm.

The requested target and pointing direction stay on the atlas, workspace
and direction-space plots. A green circle marks full pointing, an amber
diamond marks a reachable target with limited pointing, and a red cross
marks an unreachable target. At a reachable target with an infeasible
requested direction, the arm shows the closest feasible heading with a
solid teal arrow. The dashed arrow shows the request. At an unreachable
target, the reference arm uses the closest reachable radius on the target
ray. Its readout names both positions. Turning off **Show nearest feasible
pose** shows the original request without the reference arm.

Under **Animation**, **Move target in 3D** changes radius, azimuth and
elevation in a loop around the shoulder. The physical links and the
requested world heading stay fixed. Use the existing virtual-ground
animation to vary radius alone.

The direction panel shades the full rotatable sphere, with feasible
directions in teal and infeasible directions in gray. The face-on
great-circle section uses the same target and remains beside it.

The preview uses the same analytical classifier, wrist-shell intervals and
source forward kinematics as the original. Each pose is independently
assembled, so the preview does not certify a continuous motion path.

Run the offline checks with Node and Playwright. Set
`PA_POINTING_PLAYWRIGHT` and `PA_POINTING_CHROME` for a local browser.

```sh
lab=docs/paper/interactive/pointing_lab
node "$lab/check_v2_pose.cjs"
node "$lab/check_v2_browser.cjs" /tmp/pointing-lab-v2
PYTHONPATH=src python -B "$lab/check_source_fk.py" /tmp/pointing-lab-v2/displayed-poses.json
```
