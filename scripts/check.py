"""Check the solver and both trajectories against exhaustive answers on small graphs."""

import argparse
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from run import ALGORITHMS, check_trace, run


def brute_force(n, edges):
    return max(
        Fraction(sum((mask >> u & 1) and (mask >> v & 1) for u, v in edges), mask.bit_count())
        for mask in range(1, 1 << n)
    )


def reference(n, edges, algorithm, rounds):
    """Straightforward set-based implementation for detecting incorrect order/update logic."""
    load = [0] * n
    best = Fraction(0)
    for _ in range(rounds):
        remaining = set(range(n))
        order = sorted(remaining, key=lambda v: (load[v], v))
        for i in range(n):
            internal = [(u, v) for u, v in edges if u in remaining and v in remaining]
            best = max(best, Fraction(len(internal), len(remaining)))
            degree = {v: sum(v in edge for edge in internal) for v in remaining}
            v = order[i] if algorithm == "sorting" else min(
                remaining, key=lambda v: (load[v] + degree[v], v)
            )
            load[v] += degree[v]
            remaining.remove(v)
        yield best, max(load)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=Path("build/dss_bench"))
    args = parser.parse_args()
    rng = random.Random(2026)
    with TemporaryDirectory(dir=".") as directory:
        graph = Path(directory) / "test.edges"
        witness = Path(directory) / "solution.txt"
        for trial in range(60):
            n = rng.randrange(2, 11)
            rate = rng.uniform(0.05, 0.95)
            edges = [edge for edge in combinations(range(n), 2) if rng.random() < rate]
            edges = edges or [(0, 1)]
            graph.write_text(f"{n} {len(edges)}\n" + "".join(f"{u} {v}\n" for u, v in edges))
            optimum = brute_force(n, edges)
            result, = run(args.exe, "exact", graph, witness)
            if Fraction(result["best_edges"], result["best_vertices"]) != optimum:
                raise AssertionError(f"Exact optimum mismatch on trial {trial}")
            exact_set = set(map(int, witness.read_text().split()))
            if Fraction(sum(u in exact_set and v in exact_set for u, v in edges), len(exact_set)) != optimum:
                raise AssertionError(f"Exact witness mismatch on trial {trial}")
            for algorithm in ALGORITHMS:
                trace = run(args.exe, algorithm, graph, 12, 60000, witness)
                check_trace(trace, optimum)
                expected = list(reference(n, edges, algorithm, 12))
                actual = [(Fraction(row["best_edges"], row["best_vertices"]), row["max_load"])
                          for row in trace]
                if expected != actual:
                    raise AssertionError(f"Trace mismatch on trial {trial} for {algorithm}")
                solution = set(map(int, witness.read_text().split()))
                if Fraction(sum(u in solution and v in solution for u, v in edges), len(solution)) != actual[-1][0]:
                    raise AssertionError(f"Iterative witness mismatch on trial {trial}")
    print("Passed 60 exhaustive optimum checks and 120 reference trajectory checks.")


if __name__ == "__main__":
    main()
