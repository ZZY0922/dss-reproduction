"""Reproduce the slow-certification stars and the published CLOSE-CLIQUES graph."""

import argparse
from fractions import Fraction
from itertools import combinations
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from prepare import write_graph
from run import ALGORITHMS, check_trace, first_hit, run, write_csv


STAR_LEAVES = (127, 511, 2047, 8191)
STAR_TARGETS = ("0.95", "0.99")
CLIQUE_TARGETS = ("0.99", "0.999", "0.9999", "1")


def graph_cases(data):
    for leaves in STAR_LEAVES:
        graph = write_graph(
            data, f"hub-first-star-{leaves}", "star", leaves + 1,
            ((0, v) for v in range(1, leaves + 1))
        )
        yield graph, Fraction(leaves, leaves + 1), leaves + 1, STAR_TARGETS

    left, right, clique_size, copies = 30, 2000, 60, 20
    boundary = left + right
    edges = [(u, v) for u in range(left) for v in range(left, boundary)]
    for i in range(copies):
        begin = boundary + i * clique_size
        edges.extend(combinations(range(begin, begin + clique_size), 2))
    graph = write_graph(
        data, "close-cliques", "close-cliques", boundary + clique_size * copies, edges
    )
    yield graph, Fraction(left * right, boundary), 2048, CLIQUE_TARGETS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=Path("build/dss_bench"))
    parser.add_argument("--data", type=Path, default=Path("data/stress"))
    parser.add_argument("--out", type=Path, default=Path("results/local/stress"))
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    traces, summaries = [], []
    for graph, optimum, rounds, targets in graph_cases(args.data):
        name = graph["id"]
        path = args.data / graph["file"]
        (exact,) = run(args.exe, "exact", path, timeout=120)
        if Fraction(exact["best_edges"], exact["best_vertices"]) != optimum:
            raise ValueError(f"Exact optimum mismatch on {name}")
        for algorithm in ALGORITHMS:
            print(f"{name}: {algorithm}, {rounds} rounds", flush=True)
            trace = run(args.exe, algorithm, path, rounds, 120000, timeout=150)
            check_trace(trace, optimum)
            if len(trace) != rounds:
                raise ValueError(f"Round budget incomplete on {name} with {algorithm}")
            traces.extend({"graph": name, "algorithm": algorithm, **row} for row in trace)
            for target in targets:
                ratio = Fraction(target)
                actual = first_hit(trace, optimum, ratio)
                certified = next((
                    row for row in trace
                    if Fraction(row["best_edges"], row["best_vertices"])
                    >= ratio * Fraction(row["max_load"], row["round"])
                ), None)
                if graph["family"] == "star" and algorithm == "sorting":
                    if not certified or certified["round"] != math.ceil(ratio * graph["n"]):
                        raise AssertionError(f"Star certification does not match formula on {name}")
                summaries.append({
                    "graph": name, "n": graph["n"], "m": graph["m"], "optimum": str(optimum),
                    "max_degree": graph["max_degree"], "algorithm": algorithm,
                    "target_ratio": target, "round_budget": rounds, "sha256": graph["sha256"],
                    "actual_round": actual["round"] if actual else "",
                    "certified_round": certified["round"] if certified else "",
                })
        write_csv(args.out / "rounds.csv", traces[0].keys(), traces)
        write_csv(args.out / "summary.csv", summaries[0].keys(), summaries)


if __name__ == "__main__":
    main()
