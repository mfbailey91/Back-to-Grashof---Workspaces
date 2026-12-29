#!/usr/bin/env python3
"""Draw analytical Arm 02 section curves and the untessellated trim graph."""

import argparse
from fractions import Fraction as Q
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.lines import Line2D

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g5.patches import bind
from grashof_workspace.pointing_families.uru_02h.brep import arm02

COLORS = {"radial-trim": "#23768c", "rear-join": "#9e5f31", "low-join": "#684c8b",
          "low-equator": "#247c63"}
FILL, BOUNDARY = "#c4e6e1", "#09554f"


def meridian(a, b, c, ri, ro):
    """Closed central XZ outline. Negative X is truncated by the two rear spheres."""
    def rear(r):
        return (r*r+a*a-(b-c)**2)/(2*a)

    limit = np.arcsin(rear(ri)/ri)
    outer_angle = np.linspace(-np.pi/2, np.pi/2, 601)
    inner_angle = np.linspace(np.pi-limit, -np.pi+limit, 801)
    r = np.linspace(ro, ri, 401)
    high = rear(r)
    left = -np.sqrt(np.maximum(0, (r-high)*(r+high)))
    return np.vstack((
        np.column_stack((ro*np.cos(outer_angle), ro*np.sin(outer_angle))),
        np.column_stack((left, high)),
        np.column_stack((ri*np.cos(inner_angle), ri*np.sin(inner_angle))),
        np.column_stack((left[::-1], -high[::-1])),
    ))


def horizontal(a, b, c, ri, ro, z):
    """Closed XY outline on the height range used by the two plates."""
    low = max(ri, abs(z))
    z = abs(z)
    if low >= ro:
        raise ValueError("section plate needs positive radial width")

    def cut_angle(r):
        r = np.asarray(r)
        rho = np.sqrt(np.maximum(0, r*r-z*z))
        t0 = (r*r+a*a-b*b-c*c)/(2*a)
        u = a*(z-t0)/b
        d = np.sqrt(np.maximum(0, c*c-np.maximum(0, u)**2))
        active = u < c
        return np.where(active, np.deg2rad(170) -
                        np.arcsin(np.minimum(1., d/np.maximum(rho, 1e-100))), np.pi)

    def xy(r, theta):
        rho = np.sqrt(np.maximum(0, np.asarray(r)**2-z*z))
        return np.column_stack((rho*np.cos(theta), rho*np.sin(theta)))

    # The side is clipped by t1(r)=z. Its azimuth jumps from a full circle
    # to the rear-join angle, so that particular transition carries a rear arc.
    switch = np.sqrt(max(0., 2*a*z-a*a+(b-c)**2))
    edge_low = min(ro, max(low, switch))
    r = np.linspace(ro, edge_low, 601)
    theta = cut_angle(r)
    if low <= switch < ro:
        theta[-1] = np.deg2rad(170)
    outer = xy(ro, np.linspace(-float(cut_angle(ro)), float(cut_angle(ro)), 701))
    upper, lower = xy(r, theta), xy(r[::-1], -theta[::-1])
    if switch >= ro:
        raise ValueError("the selected plate has no lateral trim")
    if low <= switch < ro:
        rear = xy(switch, np.linspace(np.deg2rad(170), np.deg2rad(190), 181))
        return np.concatenate((outer, upper, rear, lower))
    theta_inner = float(cut_angle(low))
    inside = xy(low, np.linspace(theta_inner, -theta_inner, 601))
    return np.concatenate((outer, upper, inside, lower))


def mark(ax, boundary, title, axes):
    ax.fill(boundary[:, 0], boundary[:, 1], color=FILL, zorder=1)
    ax.plot(*np.vstack((boundary, boundary[0])).T, color=BOUNDARY, lw=1.8, zorder=2)
    ax.set(title=title, xlabel=f"{axes[0]} (model units)", ylabel=f"{axes[1]} (model units)",
           aspect="equal")
    ax.grid(alpha=.24, linewidth=.65)
    ax.axhline(0, color="#688292", lw=.55)
    ax.axvline(0, color="#688292", lw=.55)


def plot_sections(graph, output):
    p = bind(graph["model"]["physical"])
    a, b, c = map(float, p.lengths)
    ri, ro = float((p.inner.lo+p.inner.hi)/2), float(p.outer)
    fig, panels = plt.subplots(2, 2, figsize=(10.7, 8.3), layout="constrained")
    vertical, equator, axial, close = panels.ravel()
    mark(vertical, meridian(a, b, c, ri, ro), "Y = 0 · central section", "XZ")
    vertical.scatter((0, 0), (-ro, ro), s=24, color="#b35d23", zorder=3, label="Pole contacts")
    vertical.legend(loc="lower left", frameon=False, fontsize=8)
    mark(equator, horizontal(a, b, c, ri, ro, 0), "Z = 0 · equatorial section", "XY")
    high = horizontal(a, b, c, ri, ro, a)
    mark(axial, high, f"Z = {a:g} · shoulder-height section", "XY")
    mark(close, high, "Shoulder-height detail · exact tangent and real gap", "XY")
    close.set(xlim=(-1.025, -.955), ylim=(.115, .30))
    circle_x = c - b*np.cos(np.deg2rad(10))
    circle_y = b*np.sin(np.deg2rad(10))
    close.scatter((circle_x,), (circle_y,), color="#075c59", s=30, zorder=3, label="Exact tangent")
    close.axvline(circle_x, color="#075c59", lw=1, linestyle=":", zorder=2)
    close.axvline(-.99, color="#b35d23", lw=1, linestyle="--", zorder=2, label="True-gap request")
    close.legend(loc="upper left", fontsize=8)
    fig.suptitle("Arm 02 Typical90 · sections of the analytical boundary", fontsize=16)
    fig.savefig(output, dpi=175)
    plt.close(fig)


def plot_trims(graph, output):
    fig, axis = plt.subplots(figsize=(8.5, 7), subplot_kw={"projection": "3d"}, layout="constrained")
    grid = np.linspace(0., 1., 97)
    for edge in graph["edges"]:
        route = np.asarray([arm02.edge_point(graph, edge["id"], float(t)) for t in grid])
        axis.plot(*route.T, color=COLORS[edge["curve"]["kind"]], lw=1.7)
    outer = float(Q(graph["model"]["outer_radius"]))
    axis.scatter((0, 0), (0, 0), (-outer, outer), color="#a65425", s=35)
    axis.set(xlabel="X", ylabel="Y", zlabel="Z", box_aspect=(1, 1, 1.3),
             title="Arm 02 · 28 analytical trim edges")
    axis.view_init(elev=17, azim=-135)
    axis.legend(handles=[
        Line2D([], [], lw=2, color=COLORS[key], label=label)
        for key, label in (("radial-trim", "Radial face trims"), ("rear-join", "Rear / middle"),
                           ("low-join", "Middle / low"), ("low-equator", "Low reflection"))
    ], loc="upper left", fontsize=8, frameon=False)
    fig.savefig(output, dpi=175)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", required=True, type=Path)
    parser.add_argument("--sections", required=True, type=Path)
    parser.add_argument("--trims", required=True, type=Path)
    args = parser.parse_args()
    if args.sections.exists() or args.trims.exists():
        raise FileExistsError("preserve prior plates")
    body = records.unseal(records.read(args.graph))
    graph = body["graph"]
    arm02.reopen(graph, body["physical"])
    plot_sections(graph, args.sections)
    plot_trims(graph, args.trims)


if __name__ == "__main__":
    main()
