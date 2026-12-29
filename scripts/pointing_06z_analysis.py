#!/usr/bin/env python3
"""Summarize matched KUKA pose bins per voxel without promoting OPEN observations."""

import argparse
from collections import defaultdict
from fractions import Fraction as Q
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

import numpy as np
from pointing_06k1_figures import INK, matplotlib, plt

from grashof_workspace.pointing_families.uru_02g2 import records

STAGE = "06Z"
CODES = {"NO":0, "YES":1, "OPEN":2}
METHODS = ("direction-circle-plus-roll", "independent-pose-reference")
TASKS = ("center", "surface")
METRICS = ("D", "Do", "sampled_heading")
SEED = 603199
RESAMPLES = 4096
TITLES = {"inner-exclusion":"Inner exclusion", "outer-extent":"Outer extent",
          "directional-transition":"Transition", "interior":"Interior"}
COLORS = {"center":"#08796e", "surface":"#bd632d", METHODS[0]:"#08796e", METHODS[1]:"#bd632d"}


def case_identity(physical_id, tool, task, voxel):
    return records.digest({"physical_id":physical_id,"tool_mm":tool,"task":task,"voxel":voxel})


def metric(witnessed, unresolved):
    witnessed, unresolved = map(np.asarray, (witnessed, unresolved))
    if not witnessed.size or witnessed.shape != unresolved.shape or np.any(witnessed & unresolved):
        raise ValueError("invalid sampled outcome masks")
    yes, opened, size = int(witnessed.sum()), int(unresolved.sum()), witnessed.size
    return {"yes":yes, "no":size-yes-opened, "open":opened, "denominator":size,
            "lower_pct":100*yes/size, "upper_pct":100*(yes+opened)/size}


def metrics(roll_grades, heading_grades):
    if (roll_grades.ndim != 2 or roll_grades.shape[1] != 12
            or heading_grades.shape != roll_grades.shape[:1]):
        raise ValueError("per-voxel metrics require each direction and its 12 roll bins")
    yes = roll_grades == CODES["YES"]
    opened = roll_grades == CODES["OPEN"]
    any_yes = np.any(yes, axis=1)
    any_open = np.any(opened, axis=1)
    return {
        "D":metric(any_yes, ~any_yes & any_open),
        "Do":metric(yes, opened),
        "sampled_heading":metric(heading_grades == CODES["YES"], heading_grades == CODES["OPEN"]),
    }


def validate_identity(roster, science):
    rays = [tuple(map(Q,ray)) for ray in roster["inward_exact_unit_directions"]]
    if (roster["physical_id"] != science["physical_id"]
            or roster["stage"] != STAGE or science["stage"] != STAGE
            or science["grade_codes"] != CODES or tuple(science["methods"]) != METHODS
            or tuple(roster["tasks"]) != TASKS or tuple(roster["roll_deg"]) != tuple(range(0,360,30))
            or len(rays) != 200 or len(set(rays)) != 200
            or any(len(ray) != 3 or sum(v*v for v in ray) != 1 for ray in rays)):
        raise ValueError("pilot identity or fixed 200-by-12 registration differs")
    planned = {}
    for offset, group in roster["tools"].items():
        tool = int(offset)
        seen_centers = set()
        for voxel in group["grid"]+roster["auxiliary_centers"]:
            center = tuple(map(Q,voxel["center_mm"]))
            if center in seen_centers:
                raise ValueError("ambiguous physical voxel pair")
            seen_centers.add(center)
            for task in TASKS:
                identity = case_identity(roster["physical_id"], tool, task, voxel)
                if identity in planned:
                    raise ValueError("duplicate planned physical case")
                planned[identity] = {"tool":tool,"task":task,"voxel":voxel,"case_id":identity}
    actual = {case["case_id"]:case for case in science["cases"]}
    if len(actual) != len(science["cases"]) or actual != planned:
        raise ValueError("physical pilot case identity differs from the frozen matched-pair roster")
    if len(science["solid_angle_bounds"]) != len(science["cases"]):
        raise ValueError("solid-angle bounds lost a case binding")


def check_readback(receipt, science, grade):
    expected = {
        "tensor_sha256":science["tensor_sha256"], "cases":len(science["cases"]),
        "requests":int(grade.size//len(METHODS)),
        "witnesses":int((grade == CODES["YES"]).sum()),
    }
    if any(receipt.get(key) != value for key,value in expected.items()):
        raise ValueError("independent readback does not bind the actual pilot tensor")


def load_pilot(directory, verification):
    roster_packet = records.read(directory/"requests.json")
    roster = records.unseal(roster_packet)
    science_packet = records.read(directory/"science.json")
    science = records.unseal(science_packet)
    if science["requests_sha256"] != roster_packet["sha256"] or science["tensor_sha256"] != records.sha(directory/"tensor.npz"):
        raise ValueError("the pilot roster or pose tensor differs from its science seal")
    validate_identity(roster, science)
    with np.load(directory/"tensor.npz",allow_pickle=False) as archive:
        grade, head = archive["grade"], archive["heading"]
    shape = (len(science["cases"]),len(METHODS),200,12)
    if (grade.shape != shape or head.shape != shape[:-1]
            or any(a.dtype.kind not in "iu" or not np.isin(a,list(CODES.values())).all() for a in (head, grade))):
        raise ValueError("pilot grade tensor includes an invalid shape or grade")
    check_readback(records.read(verification), science, grade)
    return roster, science_packet, grade, head


def _bounds_delta(first, second, metric_name):
    a, b = first[metric_name], second[metric_name]
    if a["denominator"] != b["denominator"]:
        raise ValueError("paired percentages require equal denominators")
    return (a["lower_pct"]-b["lower_pct"],
            a["lower_pct"]-b["upper_pct"],
            a["upper_pct"]-b["lower_pct"])


def clustered_deltas(pairs, resamples, seed):
    """Resample whole voxels, using identical row draws for both methods/tasks."""
    values = np.array(pairs,dtype=float)
    if (values.ndim != 2 or values.shape[1] != 3 or not len(values)
            or np.any(values[:,1] > values[:,0]) or np.any(values[:,0] > values[:,2])):
        raise ValueError("invalid paired voxel intervals")
    mean = values.mean(axis=0)
    intervals = None
    if len(values) > 1:
        rng = np.random.default_rng(seed)
        draws = rng.integers(0, len(values), size=(resamples,len(values)))
        replicates = values[draws].mean(axis=1)
        bounds = np.quantile(replicates, (0.025,0.975),axis=0,method="linear")
        intervals = {
            "witness_difference_95_pct":bounds[:,0].tolist(),
            "compatible_difference_outer_95_pct":[float(bounds[0,1]),float(bounds[1,2])],
        }
    return {"voxel_pairs":len(values), "witness_difference_pp":float(mean[0]),
            "compatible_difference_pp":mean[1:].tolist(), "voxel_bootstrap":intervals}


def _canonical_pair(case):
    voxel = case["voxel"]
    return case["tool"], voxel["stratum"], voxel["index"], tuple(map(Q,voxel["center_mm"]))


def make_metrics(cases, grade, head, solid_angle):
    return [
        {**case, "methods":{method:metrics(g[j],h[j]) for j,method in enumerate(METHODS)},
         "independent_continuous_direction_area":angle}
        for case, g, h, angle in zip(cases,grade,head,solid_angle,strict=True)
    ]


def make_strata(rows, roster):
    groups = defaultdict(list)
    for case in rows:
        tool, stratum, _, _ = _canonical_pair(case)
        if stratum in roster["tools"][str(tool)]["population_counts"]:
            groups[tool,stratum,case["task"]].append(case)
    output = []
    for tool_key, group in roster["tools"].items():
        tool = int(tool_key)
        for stratum, population in group["population_counts"].items():
            for task in TASKS:
                items = groups[tool,stratum,task]
                means = {}
                for method in METHODS:
                    means[method] = {
                        key:{
                            "equal_voxel_mean_lower_pct":float(np.mean([c["methods"][method][key]["lower_pct"] for c in items])),
                            "equal_voxel_mean_upper_pct":float(np.mean([c["methods"][method][key]["upper_pct"] for c in items])),
                            "open_bins":sum(c["methods"][method][key]["open"] for c in items),
                        } for key in METRICS
                    } if items else None
                output.append({
                    "tool_mm":tool,"task":task,"stratum":stratum,"geometry_selected_voxels":population,
                    "sampled_voxels":len(items),"unvisited_voxels":population-len(items),"methods":means,
                })
    return output


def make_contrasts(rows, selected, resamples):
    at_voxel = defaultdict(dict)
    for row in rows:
        key = _canonical_pair(row)
        if row["task"] in at_voxel[key]:
            raise ValueError("duplicate paired task at one physical voxel")
        at_voxel[key][row["task"]] = row
    pairs = defaultdict(list)
    details = []
    for (tool,stratum,_,_), task_cases in sorted(at_voxel.items()):
        center, surface = (task_cases[task] for task in TASKS)
        if stratum not in selected[str(tool)]["population_counts"]:
            continue
        record = {"tool_mm":tool,"stratum":stratum,"case_ids":{task:task_cases[task]["case_id"] for task in TASKS},
                  "voxel":center["voxel"],"differences":[]}
        for task, row in ((task,task_cases[task]) for task in TASKS):
            first, second = (row["methods"][method] for method in METHODS)
            for key in METRICS:
                delta = _bounds_delta(first,second,key)
                pairs[tool,stratum,"reduction-minus-reference",task,key].append(delta)
                record["differences"].append({"contrast":"reduction-minus-reference","series":task,
                                              "metric":key,"witness_pp":delta[0],"compatible_pp":list(delta[1:])})
        for method in METHODS:
            for key in METRICS:
                delta = _bounds_delta(center["methods"][method],surface["methods"][method],key)
                pairs[tool,stratum,"center-minus-surface",method,key].append(delta)
                record["differences"].append({"contrast":"center-minus-surface","series":method,
                                              "metric":key,"witness_pp":delta[0],"compatible_pp":list(delta[1:])})
        details.append(record)

    summary = []
    for (tool,stratum,name,series,metric_name), observations in sorted(pairs.items()):
        seed = SEED+int(records.digest([tool,stratum])[:8],16)
        summary.append({"tool_mm":tool,"stratum":stratum,"contrast":name,"series":series,
                        "metric":metric_name,**clustered_deltas(observations,resamples,seed)})
    return summary, details


def disagreements(grade, head, cases):
    differences = []
    evidence = {"heading_matrix":np.zeros((3,3),dtype=int),"pose_matrix":np.zeros((3,3),dtype=int)}
    for case, g, h in zip(cases,grade,head,strict=True):
        row = {"case_id":case["case_id"]}
        for key, values in (("heading",h),("pose",g)):
            first, second = values
            evidence[key+"_matrix"] += np.bincount((first*3+second).ravel(),minlength=9).reshape(3,3)
            indices = np.argwhere(first != second)
            row[key+"_delta"] = [[*map(int,index),int(first[tuple(index)]),int(second[tuple(index)])]
                                 for index in indices]
        if row["heading_delta"] or row["pose_delta"]:
            differences.append(row)
    return {**{key:data.tolist() for key,data in evidence.items()}, "ordinal_grade_order":["NO","YES","OPEN"],
            "rows":differences,
            "heading_entry":"direction_index, reduction_grade, reference_grade",
            "pose_entry":"direction_index, roll_index, reduction_grade, reference_grade"}


def cost_summary(path, science):
    if not path.is_file():
        return None
    timing = records.read(path)
    phases = timing["phases"]
    fields = timing["count_fields"]
    measured = np.asarray(timing["worker_phase_seconds"],dtype=float)
    counts = np.asarray(timing["counts"])
    case_seconds = np.asarray(timing["case_solve_s"],dtype=float)
    queries = timing["queries"]
    if (queries != len(science["cases"])*200 or measured.shape != (len(science["cases"]),2,len(phases))
            or counts.shape != (len(science["cases"]),2,len(fields)) or counts.dtype.kind not in "iu"
            or not np.isfinite(measured).all() or np.any(measured < 0) or np.any(counts < 0)
            or case_seconds.shape != (len(science["cases"]),) or not np.isfinite(case_seconds).all()
            or np.any(case_seconds < 0)):
        raise ValueError("pilot costs do not match the same exact denominator")
    total_phases = measured.sum(axis=0)
    total_counts = counts.sum(axis=0)
    return {
        "timing_file_sha256":records.sha(path), "full_pilot_wall_s":timing["wall_s"],
        "parallel_workers":timing["workers"],"identical_heading_queries_per_method":queries,
        "tested_pose_bins_per_method":queries*12,"shared_worker_seconds":max(0.0,float(case_seconds.sum()-measured.sum())),
        "cold_peak_rss_bytes":timing.get("cold_peak_rss_bytes"),
        "repeat_query_wall_s":timing.get("repeat_query_wall_s"),
        "methods":{
            method:{
                "worker_phase_seconds":dict(zip(phases,total_phases[j].tolist(),strict=True)),
                "attempts":dict(zip(fields,total_counts[j].tolist(),strict=True)),
                "worker_ms_per_heading":1000*float(total_phases[j].sum())/queries,
            } for j,method in enumerate(METHODS)
        },
        "scope":"Parallel pilot wall time is shared. Phase times are summed worker time.",
    }


def analysis(roster, science, grade, head, resamples):
    rows = make_metrics(science["cases"],grade,head,science["solid_angle_bounds"])
    strata = make_strata(rows,roster)
    groups, voxel_deltas = make_contrasts(rows,roster["tools"],resamples)
    sampled_totals = {
        method:{key:{label:sum(row["methods"][method][key][label] for row in rows)
                     for label in ("yes","no","open","denominator")} for key in METRICS}
        for method in METHODS
    }
    return {
        "schema":"pointing.06z.stratified-analysis.v1","stage":STAGE,
        "physical_id":science["physical_id"],"science_sha256":science["sha256"],
        "cases":rows,"strata":strata,"paired_voxel_differences":voxel_deltas,"contrast_groups":groups,
        "producer_holds":science.get("held",[]),"sampled_totals":sampled_totals,
        "bootstrap":{"base_seed":SEED,"resamples":resamples,"sampling_unit":"paired physical voxel within tool and stratum",
                     "interval":"equal-tail percentiles; common draw indices across paired tasks, methods and metrics",
                     "scope":"Pilot grid voxels only. Named non-grid axial controls are kept as individual results."},
        "scope":"D and Do apply only to registered bins. Continuous directional solid angles come from separate proofs.",
    }


def paired_capability_figure(path, body):
    metrics_list = ("D","Do")
    tools = sorted({row["tool_mm"] for row in body["strata"]})
    fig, axes = plt.subplots(len(tools), len(metrics_list), figsize=(12,7.1), layout="constrained", squeeze=False)
    base_rows = [row for row in body["cases"] if row["voxel"]["stratum"] in TITLES]
    for i,tool in enumerate(tools):
        rows = [row for row in base_rows if row["tool"] == tool]
        centers = sorted((r for r in rows if r["task"] == "center"),key=_canonical_pair)
        surfaces = {_canonical_pair(r):r for r in rows if r["task"] == "surface"}
        x = np.arange(len(centers))
        firsts = [j for j,row in enumerate(centers)
                  if j==0 or row["voxel"]["stratum"] != centers[j-1]["voxel"]["stratum"]]
        for ax,m in zip(axes[i],metrics_list,strict=True):
            for task,shift in (("center",-.12),("surface",.12)):
                items = centers if task == "center" else [surfaces[_canonical_pair(r)] for r in centers]
                bounds = [r["methods"][METHODS[0]][m] for r in items]
                low = [b["lower_pct"] for b in bounds]
                high = [b["upper_pct"] for b in bounds]
                ax.vlines(x+shift,low,high,color=COLORS[task],alpha=.4,linewidth=1.15)
                ax.scatter(x+shift,low,s=13,color=COLORS[task],label=task.capitalize())
            for index in firsts[1:]:
                ax.axvline(index-.5,color=INK,alpha=.14,linestyle="--",linewidth=.7)
            stops = [*firsts,len(centers)]
            ax.set_xticks([(a+b-1)/2 for a,b in pairwise(stops)],
                          [TITLES[centers[j]["voxel"]["stratum"]] for j in firsts],fontsize=8)
            label = "$D_o$" if m == "Do" else "$D$"
            ax.set(ylim=(-4,104),ylabel="Sampled percentage",title=f"Tool {tool} mm · {label}")
            ax.grid(axis="y",alpha=.15)
    fig.suptitle("KUKA pilot · matched center and sphere-surface registrations\n"
                 "Direction-circle method · each dot is one voxel",fontweight="bold",color=INK)
    fig.legend(*axes[0,0].get_legend_handles_labels(),loc="outside lower center",ncols=2,frameon=False,
               title="Dots show witnessed percentages. Stems extend through OPEN bins.")
    fig.savefig(path,dpi=165)
    plt.close(fig)


def spatial_map_figure(path, body):
    grid_rows = [row for row in body["cases"] if row["voxel"]["stratum"] in TITLES]
    tools = sorted({row["tool"] for row in grid_rows})
    fig, axes = plt.subplots(len(tools),2,figsize=(9.8,8.3),layout="constrained",
                             sharex=True,sharey=True,squeeze=False)
    color = matplotlib.colors.LinearSegmentedColormap.from_list("D",("#e3ebef", "#76bba9", "#08796e"))
    scale = matplotlib.colors.Normalize(vmin=0, vmax=100)
    for i,tool in enumerate(tools):
        for j,task in enumerate(TASKS):
            ax = axes[i,j]
            rows = [row for row in grid_rows if (row["tool"],row["task"]) == (tool,task)]
            positions = [(float(Q(row["voxel"]["center_mm"][0])),float(Q(row["voxel"]["center_mm"][2])))
                         for row in rows]
            bounds = [row["methods"][METHODS[0]]["D"] for row in rows]
            sides = np.array(positions).reshape(-1,2)
            lower = [d["lower_pct"] for d in bounds]
            edges = ["#b86826" if d["open"] else "#273f50" for d in bounds]
            ax.scatter(sides[:,0],sides[:,1],c=lower,cmap=color,norm=scale,s=33,edgecolors=edges,
                       linewidths=.8,zorder=3)
            ax.axhline(0,color=INK,alpha=.18,linewidth=.7)
            ax.axvline(0,color=INK,alpha=.18,linewidth=.7)
            task_label = "Fixed center" if task == "center" else "Sphere-surface requests"
            ax.set_title(f"{task_label} · {tool} mm tool",color=INK,fontsize=11,fontweight="bold")
            ax.set(xlim=(-960,960),ylim=(-960,960),aspect="equal",xticks=(-800,-400,0,400,800),
                   yticks=(-800,-400,0,400,800))
            if i == len(tools)-1:
                ax.set_xlabel("Shoulder X (mm)")
            if j == 0:
                ax.set_ylabel("Shoulder Z (mm)")
    mapping = matplotlib.cm.ScalarMappable(norm=scale,cmap=color)
    fig.colorbar(mapping,ax=axes,location="right",shrink=.73,label="Witnessed $D$ (%)")
    fig.suptitle("Matched KUKA voxel registrations · shoulder XZ projection\n"
                 "Direction-circle method · amber borders mark OPEN directional bins",
                 fontweight="bold",color=INK)
    fig.savefig(path,dpi=165)
    plt.close(fig)


def contrast_figure(path, body):
    metrics_list = ("D","Do")
    contrasts = ("reduction-minus-reference","center-minus-surface")
    groups = body["contrast_groups"]
    strata = sorted({(row["tool_mm"],row["stratum"]) for row in groups})
    fig, axes = plt.subplots(2,2,figsize=(12.8,8),layout="constrained",sharey=True)
    for i,metric_name in enumerate(metrics_list):
        for j,contrast in enumerate(contrasts):
            ax = axes[i,j]
            series = TASKS if j==0 else METHODS
            for layer,label in enumerate(series):
                matches = {(r["tool_mm"],r["stratum"]):r for r in groups
                           if (r["metric"],r["contrast"],r["series"])==(metric_name,contrast,label)}
                marks = [(k+(layer-.5)*.31,matches[key]) for k,key in enumerate(strata) if key in matches]
                color = COLORS[label]
                for k,(y,row) in enumerate(marks):
                    boot = row["voxel_bootstrap"]
                    lo,hi = boot["compatible_difference_outer_95_pct"] if boot else row["compatible_difference_pp"]
                    ax.hlines(y,lo,hi,color=color,alpha=.27,linewidth=4)
                    if boot:
                        lower,upper = boot["witness_difference_95_pct"]
                        ax.hlines(y,lower,upper,color=color,linewidth=1.1)
                    ax.scatter(row["witness_difference_pp"],y,color=color,s=14,label=label if not k else None)
            ax.axvline(0,color=INK,alpha=.35,linewidth=.8)
            ax.grid(axis="x",alpha=.13)
            label = "$D_o$" if metric_name == "Do" else "$D$"
            ax.set(title=f"{label} · {contrast.replace('-', ' ')}",xlabel="Paired difference (percentage points)")
            ax.set_yticks(range(len(strata)),[f"{tool} mm · {TITLES.get(stratum,stratum)}" for tool,stratum in strata])
            ax.legend(loc="best",frameon=False,fontsize=8)
    fig.suptitle("Paired voxel differences · 95% within-stratum bootstrap\n"
                 "Thin bars use witnessed bins. Wide bars include unresolved outcomes.",fontweight="bold",color=INK)
    fig.savefig(path,dpi=165)
    plt.close(fig)


def run(args, output):
    roster, science, grade, head = load_pilot(args.pilot, args.verified)
    body = analysis(roster,science,grade,head,args.resamples)
    discordance = disagreements(grade,head,science["cases"])
    costs = cost_summary(args.pilot/"timing.json",science)
    records.write(output/"stratified.json",records.sealed(body))
    records.write(output/"discordance.json",records.sealed({"science_sha256":science["sha256"],**discordance}))
    records.write(output/"cost.json",records.sealed({"science_sha256":science["sha256"],"costs":costs}))
    with matplotlib.rc_context({"font.family":"DejaVu Sans","legend.fontsize":8}):
        paired_capability_figure(output/"paired-capability.png",body)
        spatial_map_figure(output/"paired-voxel-map.png",body)
        contrast_figure(output/"paired-contrasts.png",body)
    records.write(output/"manifest.json",records.sealed({
        "stage":STAGE,"schema":"pointing.06z.analysis-manifest.v1",
        "science_sha256":science["sha256"],"tensor_sha256":science["tensor_sha256"],
        "independent_pilot_replay_sha256":records.sha(args.verified),"files":records.inventory(output),
    }))
    return {"cases":len(body["cases"]),"strata":len(body["strata"]),"contrast_groups":len(body["contrast_groups"]),
            "jointly_indexed_disagreement_cases":len(discordance["rows"]),
            "heading_matrix":discordance["heading_matrix"],"pose_matrix":discordance["pose_matrix"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("operation", choices=("build","verify"))
    ap.add_argument("--pilot", type=Path, required=True)
    ap.add_argument("--verified", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--resamples",type=int,default=RESAMPLES)
    args = ap.parse_args()
    if not 1000<=args.resamples<=100000:
        ap.error("the fixed-seed analysis needs 1000 to 100000 bootstrap draws")
    if args.operation == "build":
        if args.output.exists():
            raise FileExistsError(args.output)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        attempt = Path(mkdtemp(prefix=args.output.name+"-attempt-",dir=args.output.parent))
        result = run(args,attempt)
        attempt.rename(args.output)
    else:
        with TemporaryDirectory(prefix="pointing-06z-analysis-readback-") as scratch:
            result = run(args,Path(scratch))
            if records.inventory(Path(scratch)) != records.inventory(args.output):
                raise ValueError("paired voxel results did not replay byte-for-byte")
    print(records.encoded(result).decode().strip())


if __name__ == "__main__":
    main()
