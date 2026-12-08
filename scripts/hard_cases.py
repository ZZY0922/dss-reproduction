"""Verify first density hits on disjoint paths and on a clique with two stars."""

import argparse
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import subprocess
from tempfile import TemporaryFile

from prepare import write_graph
from run import ALGORITHMS, run, write_csv


def paths(sizes):
    offset = 0
    for size in sizes:
        for u in range(offset, offset + size - 1):
            yield u, u + 1
        offset += size


def cases(data):
    for size, copies, target in [(16, 20, "0.95"), (90, 32, "0.99")]:
        sizes = [size] + [size // 2] * copies
        graph = write_graph(data, f"paths-{size}-{copies}", "paths", sum(sizes), paths(sizes))
        yield graph, Fraction(size - 1, size), target, 4 * size
    for size, target, sort_budget in [
        (7, "0.99", 1000), (22, "0.999", 10000), (70, "0.9999", 250000),
        (128, "0.99997", 1300000), (220, "0.99999", 550000),
        (500, "0.999998", 300000),
    ]:
        graph = write_graph(data, f"pair-{size}", "pair", 2 * size - 1, paths([size, size - 1]))
        yield graph, Fraction(size - 1, size), target, sort_budget
    for k in (12, 120, 1200, 12000):
        edges = list(combinations(range(4), 2))
        for hub in (4, 5):
            start = 6 + (hub - 4) * k
            edges.extend((hub, i) for i in range(start, start + k))
        graph = write_graph(data, f"clique-stars-{k}", "clique-stars", 6 + 2 * k, edges)
        yield graph, Fraction(3, 2), "0.99", 2 * (k // 3) + 3


def measure(exe, path, graph, algorithm, optimum, target, budget):
    if algorithm == "greedy":
        if graph["family"] == "pair":
            budget = ((graph["n"] - 1) // 2) ** 2
        if graph["family"] == "clique-stars":
            budget = 2
    ratio = Fraction(target)
    goal = ratio * optimum
    first = certified = exact = None
    previous = None
    events = []
    with TemporaryFile() as output:
        subprocess.run([str(exe.resolve()), algorithm, str(path), str(budget), "150000"],
                       stdout=output, check=True, timeout=180)
        output.seek(0)
        next(output)
        for line in output:
            t, e, v, load, ns = map(int, line.split(b","))
            if e * optimum.denominator > optimum.numerator * v or load * optimum.denominator < optimum.numerator * t:
                raise ValueError(f"Optimum outside primal and dual bounds on {path}")
            changed = previous is None or previous[0] * v != e * previous[1]
            if first is None and e * goal.denominator >= v * goal.numerator:
                first = t
            if certified is None and e * t * ratio.denominator >= v * load * ratio.numerator:
                certified = t
            if exact is None and e * optimum.denominator == optimum.numerator * v:
                exact = t
            if changed or t in (first, certified, exact, budget):
                events.append(dict(graph=graph["id"], algorithm=algorithm, round=t,
                                   best_edges=e, best_vertices=v, max_load=load, time_ns=ns))
            previous = (e, v)
    if t != budget:
        raise RuntimeError(f"Time limit at round {t} for {graph['id']}")
    if graph["family"] == "pair" and algorithm == "greedy" and first != budget:
        raise ValueError("Unexpected path-pair hitting time")
    if graph["family"] == "clique-stars" and algorithm == "sorting" and first != budget:
        raise ValueError("Unexpected clique-stars hitting time")
    summary = dict(graph=graph["id"], algorithm=algorithm, n=graph["n"], m=graph["m"],
                   max_degree=graph["max_degree"], optimum=str(optimum), target_ratio=target,
                   budget=budget, actual_round=first, optimal_round=exact,
                   certified_round=certified, sha256=graph["sha256"])
    return summary, events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=Path("build/dss_bench"))
    parser.add_argument("--data", type=Path, default=Path("data/hard-cases"))
    parser.add_argument("--out", type=Path, default=Path("results/hard-cases"))
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    records, events = [], []
    for graph, optimum, target, budget in cases(args.data):
        path = args.data / graph["file"]
        (result,) = run(args.exe, "exact", path, timeout=60)
        if Fraction(result["best_edges"], result["best_vertices"]) != optimum:
            raise ValueError(f"Exact optimum mismatch on {path}")
        for algorithm in ALGORITHMS:
            row, improvements = measure(args.exe, path, graph, algorithm, optimum, target, budget)
            print(graph["id"], algorithm, "target", target, "first", row["actual_round"],
                  "optimal", row["optimal_round"], "budget", row["budget"], flush=True)
            records.append(row)
            events.extend(improvements)
            write_csv(args.out / "summary.csv", records[0].keys(), records)
            write_csv(args.out / "milestones.csv", events[0].keys(), events)


if __name__ == "__main__":
    main()
