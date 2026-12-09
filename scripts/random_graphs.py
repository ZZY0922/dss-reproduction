"""Reproduce the 360 paired random-graph and random-forest trials."""

import argparse
import heapq
import random
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path

import numpy as np

from run import ALGORITHMS, check_trace, run, write_csv

N = 1200
TRIALS = 40
# Keep seed ranges fixed when adding or reordering models.
SEEDS = {
    "er2": 20261208, "er4": 20271208, "trees": 20301208, "er1.1": 20311208,
    "er1.25": 20321208, "er1.5": 20331208, "er1.75": 20341208,
    "er2.5": 20351208, "er3": 20361208,
}


def random_tree(start, size, rng):
    """Decode a uniform Prüfer sequence on the given interval of labels."""
    code = [rng.randrange(size) for _ in range(size - 2)]
    degree = [1] * size
    for v in code:
        degree[v] += 1
    leaves = [v for v in range(size) if degree[v] == 1]
    for v in code:
        yield start + heapq.heappop(leaves), start + v
        degree[v] -= 1
        if degree[v] == 1:
            heapq.heappush(leaves, v)
    yield start + leaves[0], start + leaves[1]


def make_graph(family, seed):
    rng = random.Random(seed)
    if family == "trees":
        edges = set(random_tree(0, 120, rng))
        for start in range(120, N, 45):
            edges.update(random_tree(start, 45, rng))
    else:
        u, v = np.triu_indices(N, 1)
        probability = float(family[2:]) / (N - 1)
        keep = np.random.default_rng(seed).random(len(u)) < probability
        edges = zip(u[keep].tolist(), v[keep].tolist())
    order = list(range(N))
    random.Random(seed + 5000000).shuffle(order)
    return sorted(tuple(sorted((order[u], order[v]))) for u, v in edges)


def experiment(job):
    folder, family, seed = job
    edges = make_graph(family, seed)
    path = folder / f"{family}-{seed}.edges"
    path.write_text(f"{N} {len(edges)}\n" + "".join(f"{u} {v}\n" for u, v in edges))
    exe = folder / "dss_bench"
    exact, = run(exe, "exact", path)
    optimum = Fraction(exact["best_edges"], exact["best_vertices"])
    if family == "trees" and optimum != Fraction(119, 120):
        raise ValueError(f"Unexpected optimum for {path.name}")
    result = dict(family=family, seed=seed, edges=len(edges), optimum=str(optimum),
                  full_ratio=float(Fraction(len(edges), N) / optimum))
    for algorithm in ALGORITHMS:
        # Reruns have identical prefixes because tie-breaking is deterministic.
        for budget in (40, 250, 2000):
            trace = run(exe, algorithm, path, budget, 120000)
            check_trace(trace, optimum)
            if len(trace) != budget:
                raise TimeoutError(f"{algorithm} timed out on {path.name}")
            if Fraction(trace[-1]["best_edges"], trace[-1]["best_vertices"]) == optimum:
                break
        ratios = [Fraction(r["best_edges"], r["best_vertices"]) / optimum for r in trace]
        result[f"{algorithm}_first"] = float(ratios[0])
        for q in (990, 999, 1000):
            threshold = Fraction(q, 1000)
            hit = next((t for t, ratio in enumerate(ratios, 1) if ratio >= threshold), "")
            result[f"{algorithm}_{q}"] = hit
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results/local/random"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        shutil.copy("build/dss_bench", folder / "dss_bench")
        jobs = [(folder, family, start + i) for family, start in SEEDS.items()
                for i in range(TRIALS)]
        with ProcessPoolExecutor(max_workers=4) as pool:
            records = list(pool.map(experiment, jobs))
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "all_trials.csv", records[0].keys(), records)


if __name__ == "__main__":
    main()
