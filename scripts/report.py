"""Generate the Markdown report and reusable figures from recorded experiments."""

import argparse
from collections import defaultdict
import csv
from fractions import Fraction
import json
from pathlib import Path
from os.path import relpath
from statistics import median

from run import details, first_hits, write_csv

LABELS = {"greedy": "Greedy++", "sorting": "GreedySorting++"}
COLORS = {"greedy": "#184F87", "sorting": "#A93A37"}


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def analyze_tolerances(rows, graphs, summary):
    traces = defaultdict(list)
    for row in rows:
        traces[row["graph"], row["algorithm"], int(row["run"])].append({
            key: int(row[key])
            for key in ("round", "best_edges", "best_vertices", "max_load", "time_ns")
        })
    sensitivity = []
    for graph in graphs:
        name = graph["id"]
        for algorithm in LABELS:
            optimum = Fraction(summary[name, algorithm]["optimum"])
            runs = [trace for (g, a, _), trace in traces.items() if (g, a) == (name, algorithm)]
            for target in ("0.95", "0.99", "0.999", "1"):
                epsilon = 1 - Fraction(target)
                actual, certified = zip(*(first_hits(trace, optimum, epsilon) for trace in runs))
                sensitivity.append({
                    "graph": name,
                    "algorithm": algorithm,
                    "target_ratio": target,
                    **details("actual", actual),
                    **details("certified", certified),
                })
    return sensitivity


def plot_trajectories(figures, rows, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    curves = defaultdict(list)
    names = ("bipartite-ring-512", "email-Enron")
    for row in rows:
        if row["graph"] in names and row["run"] == "1":
            curves[row["graph"], row["algorithm"]].append(row)
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True, layout="constrained")
    for axis, name in zip(axes, names):
        for algorithm, label in LABELS.items():
            trace = curves[name, algorithm]
            optimum = float(Fraction(summary[name, algorithm]["optimum"]))
            rounds = [int(row["round"]) for row in trace]
            best = [int(row["best_edges"]) / int(row["best_vertices"]) for row in trace]
            upper = [int(row["max_load"]) / t for row, t in zip(trace, rounds)]
            axis.plot(rounds, [value / optimum for value in best], color=COLORS[algorithm],
                      linewidth=2, label=label + r" $\rho_t/\rho^\star$")
            axis.plot(rounds, [value / bound for value, bound in zip(best, upper)],
                      color=COLORS[algorithm], linestyle="--", linewidth=1.8,
                      label=label + r" $\rho_t/U_t$")
        axis.axhline(0.95, color="#747474", linewidth=1, linestyle=":")
        axis.set_title(name, fontsize=11)
        axis.set_xlabel("Completed rounds")
        axis.set_ylim(0, 1.035)
        axis.set_xscale("log")
        axis.grid(alpha=0.18)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Density ratio")
    axes[0].legend(fontsize=8, loc="lower right")
    fig.savefig(figures / "convergence.png", dpi=200, facecolor="white")
    plt.close(fig)


def plot_real_times(figures, real_graphs, summary):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True, sharex=True)
    fig.subplots_adjust(left=0.2, right=0.98, top=0.91, bottom=0.24, wspace=0.13)
    names = [graph["id"] for graph in real_graphs]
    for axis, (prefix, title) in zip(axes, (("actual", "95% of exact optimum"),
                                           ("certified", "95% certified by own bound"))):
        for offset, (algorithm, label) in zip((-0.13, 0.13), LABELS.items()):
            time, position = [], []
            for index, name in enumerate(names):
                value = summary[name, algorithm][f"{prefix}_ms"]
                if value:
                    time.append(float(value))
                    position.append(index + offset)
            axis.scatter(time, position, color=COLORS[algorithm], s=38, label=label, zorder=3)
        axis.scatter([float(summary[name, "greedy"]["exact_ms"]) for name in names],
                     range(len(names)), label="Exact solver", s=33, color="#53585d",
                     marker="x", zorder=3)
        axis.set_title(title, fontsize=11)
        axis.set_xlabel("Median cumulative time (ms, log scale)")
        axis.set_xscale("log")
        axis.set_yticks(range(len(names)), names)
        axis.grid(axis="x", alpha=0.24)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].invert_yaxis()
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, fontsize=9, loc="lower center", ncol=3, frameon=False)
    fig.savefig(figures / "real-graph-times.png", dpi=200, facecolor="white")
    plt.close(fig)


def real_table(records, real_graphs):
    names = {graph["id"] for graph in real_graphs}
    lines = []
    for algorithm, label in LABELS.items():
        subset = [row for row in records if row["graph"] in names
                  and row["target_ratio"] == "0.99" and row["algorithm"] == algorithm]
        for metric, title in (("actual", "实际达标"), ("certified", "完成认证")):
            hits = [row for row in subset if row[f"{metric}_round"]]
            rounds = [int(row[f"{metric}_round"]) for row in hits]
            times = [float(row[f"{metric}_ms"]) for row in hits]
            span = elapsed = "—"
            if rounds:
                span = str(min(rounds)) if min(rounds) == max(rounds) else f"{min(rounds)}–{max(rounds)}"
                elapsed = f"{median(times):.2f}"
            lines.append(f"| {label} | {title} | {len(hits)} | {span} | {elapsed} |")
    return "\n".join(lines)


def paired_results(records, prefix):
    pairs = defaultdict(dict)
    for row in records:
        if row["graph"].startswith(prefix):
            size = int(row["graph"].removeprefix(prefix))
            pairs[size][row["algorithm"]] = row
    return dict(sorted(pairs.items()))


def round_cell(row, key="actual_round"):
    if row[key]:
        return f"{int(row[key]):,}"
    budget = int(row.get("budget") or row["round_budget"])
    event = "达标" if key == "actual_round" else "认证"
    return f"{budget:,} 轮内未{event}"


def case_table(pairs, *, show_target):
    lines = []
    for size, pair in pairs.items():
        greedy, sorting = pair["greedy"], pair["sorting"]
        cells = [f"{size:,}"]
        if show_target:
            cells.append(f"{float(greedy['target_ratio']) * 100:g}%")
        cells.extend([round_cell(greedy), round_cell(sorting)])
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def stress_table(records):
    lines = []
    for name, label in (("hub-first-star-8191", "星形图（8,192 个顶点）"),
                        ("close-cliques", "CLOSE-CLIQUES")):
        target = "0.99" if name.startswith("hub") else "0.9999"
        pair = {row["algorithm"]: row for row in records
                if row["graph"] == name and row["target_ratio"] == target}
        for algorithm, method in LABELS.items():
            row = pair[algorithm]
            lines.append(f"| {label} | {float(target) * 100:g}% | {method} | "
                         f"{round_cell(row)} | {round_cell(row, 'certified_round')} |")
    return "\n".join(lines)


def plot_cases(figures, stars, paths):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import StrMethodFormatter

    fig, axes = plt.subplots(1, 2, figsize=(10.6, 4.5))
    fig.subplots_adjust(left=0.085, right=0.975, top=0.87, bottom=0.25, wspace=0.28)
    for ax, pairs in zip(axes, (stars, paths)):
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.grid(which="major", alpha=0.24)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_xticks(list(pairs))
        ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.tick_params(which="minor", length=0)
        ax.tick_params(labelsize=9)
        for algorithm, marker in (("greedy", "o"), ("sorting", "s")):
            hits = [(size, int(pair[algorithm]["actual_round"])) for size, pair in pairs.items()
                    if pair[algorithm]["actual_round"]]
            if hits:
                x, y = zip(*hits)
                ax.plot(x, y, color=COLORS[algorithm], marker=marker, markersize=6,
                        linewidth=1.8, label=LABELS[algorithm])
            for size, pair in pairs.items():
                row = pair[algorithm]
                if not row["actual_round"]:
                    budget = int(row["budget"])
                    ax.annotate("", xy=(size, budget * 2.1), xytext=(size, budget),
                                arrowprops=dict(arrowstyle="->", color=COLORS[algorithm],
                                                lw=2, shrinkA=0, shrinkB=0))
    axes[0].set_title(r"$K_4 \sqcup 2K_{1,k}$  ·  99% of optimum", pad=12)
    axes[0].set_xlabel(r"Leaves per star  $k$")
    axes[0].set_ylabel("Rounds to first hit")
    axes[0].set_ylim(0.65, 20000)
    axes[1].set_title(r"$P_s \sqcup P_{s-1}$  ·  exact optimum required", pad=12)
    axes[1].set_xlabel(r"Longer path size  $s$")
    axes[1].set_ylim(18, 2500000)
    handles, labels = axes[1].get_legend_handles_labels()
    handles.append(plt.Line2D([], [], color=COLORS["sorting"], marker=r"$\uparrow$",
                              markersize=12, linestyle="none"))
    labels.append("Budget exhausted")
    fig.legend(handles, labels, loc="lower center", ncol=3, frameon=False,
               bbox_to_anchor=(0.5, 0.015))
    fig.savefig(figures / "hard-cases.png", dpi=180, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("results/wsl-baseline"))
    parser.add_argument("--hard-cases", type=Path, default=Path("results/hard-cases"))
    parser.add_argument("--stress", type=Path, default=Path("results/stress"))
    parser.add_argument("--output", type=Path, default=Path("report.md"))
    parser.add_argument("--figures", type=Path, default=Path("figures"))
    parser.add_argument("--reuse-figures", action="store_true",
                        help="Use the existing figures and regenerate only the tables and report")
    args = parser.parse_args()
    args.figures.mkdir(parents=True, exist_ok=True)
    info = json.loads((args.results / "manifest.json").read_text(encoding="utf-8"))
    graphs = info["graphs"]
    real_graphs = [graph for graph in graphs if "source" in graph]
    rows = read_csv(args.results / "rounds.csv")
    summaries = read_csv(args.results / "summary.csv")
    summary = {(row["graph"], row["algorithm"]): row for row in summaries if row["epsilon"] == "0.05"}
    sensitivity = analyze_tolerances(rows, graphs, summary)
    sensitivity_path = args.results / "sensitivity.csv"
    write_csv(sensitivity_path, sensitivity[0].keys(), sensitivity)
    hard = read_csv(args.hard_cases / "summary.csv")
    stress = read_csv(args.stress / "summary.csv")
    stars = paired_results(hard, "clique-stars-")
    paths = paired_results(hard, "pair-")
    if args.reuse_figures:
        for filename in ("convergence.png", "real-graph-times.png", "hard-cases.png"):
            if not (args.figures / filename).is_file():
                parser.error(f"Missing existing figure: {args.figures / filename}")
    else:
        plot_trajectories(args.figures, rows, summary)
        plot_real_times(args.figures, real_graphs, summary)
        plot_cases(args.figures, stars, paths)

    def link(path):
        return Path(relpath(path, args.output.parent)).as_posix()

    values = {
        "real_table": real_table(sensitivity, real_graphs),
        "stress_table": stress_table(stress),
        "star_table": case_table(stars, show_target=False),
        "path_table": case_table(paths, show_target=True),
        "real_count": str(len(real_graphs)),
        "repeats": str(info["repeats"]),
        "budget": str(info["round_budget"]),
        "baseline": link(args.results),
        "hard": link(args.hard_cases),
        "stress": link(args.stress),
        "figures": link(args.figures),
        "repo": link(Path(__file__).resolve().parents[1]),
    }
    report = Path(__file__).with_name("report-template.md").read_text(encoding="utf-8")
    for name, value in values.items():
        report = report.replace("@@" + name + "@@", value)
    args.output.write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
