"""Generate the Markdown report and reusable figures from recorded experiments."""

import argparse
from collections import defaultdict
import csv
from fractions import Fraction
import json
from math import ceil, inf
from pathlib import Path
from os.path import relpath
from statistics import median

from run import details, first_hit, write_csv

LABELS = {"greedy": "Greedy++", "sorting": "GreedySorting++"}
COLORS = {"greedy": "#184F87", "sorting": "#A93A37"}


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def analyze_tolerances(rows, graphs, optima):
    names = {graph["id"] for graph in graphs}
    traces = defaultdict(list)
    for row in rows:
        if row["graph"] in names:
            traces[row["graph"], row["algorithm"], int(row["run"])].append({
                key: int(row[key]) for key in ("round", "best_edges", "best_vertices", "time_ns")
            })
    sensitivity = []
    for graph in graphs:
        name = graph["id"]
        for algorithm in LABELS:
            optimum = optima[name]
            runs = [trace for (g, a, _), trace in traces.items() if (g, a) == (name, algorithm)]
            for target in ("0.95", "0.99", "0.999", "1"):
                ratio = Fraction(target)
                actual = [first_hit(trace, optimum, ratio) for trace in runs]
                sensitivity.append({
                    "graph": name,
                    "algorithm": algorithm,
                    "target_ratio": target,
                    **details("actual", actual),
                })
    return sensitivity


def real_table(records, real_graphs):
    names = {graph["id"] for graph in real_graphs}
    lines = []
    for algorithm, label in LABELS.items():
        subset = [row for row in records if row["graph"] in names
                  and row["target_ratio"] == "0.99" and row["algorithm"] == algorithm]
        hits = [row for row in subset if row["actual_round"]]
        rounds = [int(row["actual_round"]) for row in hits]
        times = [float(row["actual_ms"]) for row in hits]
        span = elapsed = "—"
        if rounds:
            first, last = min(rounds), max(rounds)
            span = str(first) if first == last else f"{first}–{last}"
            elapsed = f"{median(times):.2f}"
        lines.append(f"| {label} | {len(hits)} | {span} | {elapsed} |")
    return "\n".join(lines)


def paired_results(records, prefix):
    pairs = defaultdict(dict)
    for row in records:
        if row["graph"].startswith(prefix):
            size = int(row["graph"].removeprefix(prefix))
            pairs[size][row["algorithm"]] = row
    return dict(sorted(pairs.items()))


def round_cell(row):
    if row["actual_round"]:
        return f"{int(row['actual_round']):,}"
    return f"{int(row['budget']):,} 轮内未达标"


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


def random_statistics(records):
    """Keep right-censored trials in rank order, above all observed hits."""
    groups = defaultdict(list)
    if len({r["seed"] for r in records}) != len(records):
        raise ValueError("Duplicate random trial seeds")
    for row in records:
        groups[row["family"]].append(row)
    degrees = sorted((f for f in groups if f.startswith("er")), key=lambda f: float(f[2:]))
    families = degrees + ["trees"]
    if len(degrees) != 8 or set(groups) != set(families) or any(len(groups[f]) != 40 for f in families):
        raise ValueError("Expected 40 trials each for eight independent-edge models and random forests")
    hits = {}
    summary = []
    for family in families:
        for target in (990, 999, 1000):
            for algorithm, label in LABELS.items():
                key = f"{algorithm}_{target}"
                times = sorted(int(r[key]) if r[key] else inf for r in groups[family])
                hits[family, target, algorithm] = times
                middle = median(times)
                p90 = times[ceil(0.9 * len(times)) - 1]
                summary.append({
                    "family": family, "trials": len(times), "vertices": 1200,
                    "target": f"{target / 10:g}%", "algorithm": label,
                    "median_round": middle if middle < inf else ">2000",
                    "p90_round": p90 if p90 < inf else ">2000",
                    "first_round_hits": times.count(1), "unreached_2000": times.count(inf),
                })
    return degrees, hits, summary


def random_tables(degrees, hits):
    def format_round(value):
        return f"{value:,g}" if value != inf else ">2,000"

    def medians(family, label):
        cells = [format_round(median(hits[family, q, a]))
                 for q in (990, 999, 1000) for a in LABELS]
        return "| " + " | ".join([label] + cells) + " |"

    forest = []
    for q in (990, 999, 1000):
        cells = ["最优" if q == 1000 else f"{q / 10:g}%"]
        for algorithm in LABELS:
            times = hits["trees", q, algorithm]
            cells.extend([format_round(median(times)), f"{times[0]}–{times[-1]}"])
        forest.append("| " + " | ".join(cells) + " |")
    return {
        "er_table": "\n".join(medians(f, f[2:]) for f in degrees),
        "forest_table": "\n".join(forest),
    }


def plot_random(figures, degrees, hits):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter, ScalarFormatter

    fig, (er, forest) = plt.subplots(1, 2, figsize=(11, 4.2))
    fig.subplots_adjust(left=0.075, right=0.98, top=0.88, bottom=0.25, wspace=0.27)
    x = [float(f[2:]) for f in degrees]
    for (algorithm, label), marker in zip(LABELS.items(), ("o", "s")):
        color = COLORS[algorithm]
        samples = [hits[f, 999, algorithm] for f in degrees]
        er.fill_between(x, [v[3] for v in samples], [v[35] for v in samples],
                        color=color, alpha=0.13, linewidth=0)
        er.plot(x, [median(v) for v in samples], marker=marker, markersize=5,
                label=label, color=color, linewidth=1.8)
        times = hits["trees", 999, algorithm]
        forest.step([40, *times, 650], [0, *range(1, len(times) + 1), len(times)],
                    color=color, where="post", linewidth=2)
    er.set_title("Independent edges  ·  99.9% of optimum", pad=10)
    er.set_xlabel("Expected average degree")
    er.set_ylabel("First-hit round")
    er.set_yscale("log")
    er.set_yticks([1, 3, 10, 30, 100, 300, 600])
    er.yaxis.set_major_formatter(ScalarFormatter())
    er.set_xticks([1.1, 1.5, 2, 2.5, 3, 4])
    forest.set_title("Random forests  ·  99.9% of optimum", pad=10)
    forest.set_xlabel("Completed rounds")
    forest.set_ylabel("Fraction of graphs reaching target")
    forest.set_xlim(40, 650)
    forest.set_xscale("log")
    forest.set_xticks([50, 70, 100, 200, 300, 500])
    forest.set_yticks([0, 10, 20, 30, 40])
    forest.xaxis.set_major_formatter(ScalarFormatter())
    forest.yaxis.set_major_formatter(PercentFormatter(40))
    for axis in (er, forest):
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(alpha=0.2)
        axis.minorticks_off()
    fig.legend(*er.get_legend_handles_labels(), loc="lower center", ncol=2, frameon=False)
    fig.savefig(figures / "random-graphs.png", dpi=180, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("results/wsl-baseline"))
    parser.add_argument("--hard-cases", type=Path, default=Path("results/hard-cases"))
    parser.add_argument("--random", type=Path, default=Path("results/random"))
    parser.add_argument("--output", type=Path, default=Path("report.md"))
    parser.add_argument("--figures", type=Path, default=Path("figures"))
    parser.add_argument("--reuse-figures", action="store_true",
                        help="Use the existing figures and regenerate only the tables and report")
    args = parser.parse_args()
    args.figures.mkdir(parents=True, exist_ok=True)
    info = json.loads((args.results / "manifest.json").read_text(encoding="utf-8"))
    real_graphs = [graph for graph in info["graphs"] if "source" in graph]
    if not real_graphs:
        parser.error("The baseline results must include the SNAP networks")
    rows = read_csv(args.results / "rounds.csv")
    optima = {row["graph"]: Fraction(int(row["best_edges"]), int(row["best_vertices"]))
              for row in read_csv(args.results / "exact.csv")}
    sensitivity = analyze_tolerances(rows, real_graphs, optima)
    sensitivity_path = args.results / "sensitivity.csv"
    write_csv(sensitivity_path, sensitivity[0].keys(), sensitivity)
    hard = read_csv(args.hard_cases / "summary.csv")
    stars = paired_results(hard, "clique-stars-")
    paths = paired_results(hard, "pair-")
    trials = read_csv(args.random / "all_trials.csv")
    degrees, hits, statistics = random_statistics(trials)
    write_csv(args.random / "summary.csv", statistics[0].keys(), statistics)
    if args.reuse_figures:
        for filename in ("hard-cases.png", "random-graphs.png"):
            if not (args.figures / filename).is_file():
                parser.error(f"Missing existing figure: {args.figures / filename}")
    else:
        import matplotlib
        matplotlib.use("Agg")

        plot_cases(args.figures, stars, paths)
        plot_random(args.figures, degrees, hits)

    def link(path):
        return Path(relpath(path, args.output.parent)).as_posix()

    values = {
        **random_tables(degrees, hits),
        "random": link(args.random),
        "real_table": real_table(sensitivity, real_graphs),
        "star_table": case_table(stars, show_target=False),
        "path_table": case_table(paths, show_target=True),
        "real_count": str(len(real_graphs)),
        "repeats": str(info["repeats"]),
        "budget": str(info["round_budget"]),
        "baseline": link(args.results),
        "hard": link(args.hard_cases),
        "figures": link(args.figures),
        "repo": link(Path(__file__).resolve().parents[1]),
    }
    report = Path(__file__).with_name("report-template.md").read_text(encoding="utf-8")
    for name, value in values.items():
        report = report.replace("@@" + name + "@@", value)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
