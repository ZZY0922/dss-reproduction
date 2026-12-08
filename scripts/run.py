"""Run paired benchmarks in one environment and summarize both stopping times."""

import argparse
import csv
from fractions import Fraction
import io
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys


ALGORITHMS = ("greedy", "sorting")
TOLERANCES = (Fraction(1, 20), Fraction(1, 10))


def run(exe, *args, timeout=None):
    completed = subprocess.run(
        [str(exe.resolve()), *map(str, args)], capture_output=True,
        check=True, text=True, timeout=timeout,
    )
    return [{key: int(value) for key, value in row.items()}
            for row in csv.DictReader(io.StringIO(completed.stdout))]


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def first_hits(trace, optimum, epsilon):
    threshold = 1 - epsilon
    actual = next((
        row for row in trace
        if Fraction(row["best_edges"], row["best_vertices"]) >= threshold * optimum
    ), None)
    certified = next((
        row for row in trace
        if Fraction(row["best_edges"], row["best_vertices"])
        >= threshold * Fraction(row["max_load"], row["round"])
    ), None)
    return actual, certified


def check_trace(trace, optimum):
    previous_best = Fraction(0)
    previous_time = 0
    if not trace:
        raise ValueError("Empty trace")
    for round_number, row in enumerate(trace, 1):
        best = Fraction(row["best_edges"], row["best_vertices"])
        upper = Fraction(row["max_load"], round_number)
        if not (row["round"] == round_number and previous_best <= best <= optimum <= upper
                and previous_time <= row["time_ns"]):
            raise ValueError(f"Inconsistent trace at round {round_number}: {row}")
        previous_best = best
        previous_time = row["time_ns"]


def details(prefix, hits):
    valid = [hit for hit in hits if hit is not None]
    hit_round = valid[0]["round"] if valid else ""
    if any(hit["round"] != hit_round for hit in valid):
        raise ValueError("First hit differs across deterministic runs")
    return {
        f"{prefix}_round": hit_round,
        f"{prefix}_ms": round(median(hit["time_ns"] for hit in valid) / 1e6, 6) if valid else "",
        f"{prefix}_runs": len(valid),
    }


def metadata(args, graphs):
    compiler = subprocess.check_output(["g++", "--version"], text=True).splitlines()[0]
    cpu_info = Path("/proc/cpuinfo").read_text(encoding="utf-8")
    cpu = next(line.split(":", 1)[1].strip() for line in cpu_info.splitlines()
               if line.startswith("model name"))
    return {
        "cpu": cpu,
        "kernel": platform.release(),
        "compiler": compiler,
        "compiler_flags": "-O3 -std=c++17 -Wall -Wextra -pedantic",
        "python": platform.python_version(),
        "round_budget": args.rounds,
        "per_run_time_limit_ms": args.time_ms,
        "exact_timeout_seconds": args.exact_timeout,
        "repeats": args.repeats,
        "graphs": graphs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=Path("build/dss_bench"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path, default=Path("results/local"))
    parser.add_argument("--rounds", type=int, default=200)
    parser.add_argument("--time-ms", type=int, default=60000)
    parser.add_argument("--exact-timeout", type=int, default=120)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if min(args.rounds, args.time_ms, args.exact_timeout, args.repeats) < 1:
        parser.error("Round, time and repeat budgets must be positive")
    graphs = json.loads((args.data / "manifest.json").read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)
    traces, exact_rows, summaries = [], [], []
    info = metadata(args, graphs)
    for graph in graphs:
        name = graph["id"]
        path = args.data / graph["file"]
        print(f"{name}: exact and paired iterative runs", flush=True)
        exact_results = []
        cases = {algorithm: [] for algorithm in ALGORITHMS}
        optimum = None
        for repeat in range(1, args.repeats + 1):
            result, = run(args.exe, "exact", path, timeout=args.exact_timeout)
            value = Fraction(result["best_edges"], result["best_vertices"])
            if (optimum is not None and optimum != value) or (
                "optimum" in graph and Fraction(*graph["optimum"]) != value
            ):
                raise ValueError(f"Unexpected exact density on {name}: {value}")
            optimum = value
            exact_results.append(result)
            exact_rows.append({"graph": name, "run": repeat, **result})
            order = ALGORITHMS if repeat % 2 else ALGORITHMS[::-1]
            for algorithm in order:
                trace = run(args.exe, algorithm, path, args.rounds, args.time_ms,
                            timeout=args.time_ms / 1000 + 30)
                check_trace(trace, optimum)
                cases[algorithm].append(trace)
                traces.extend(
                    {"graph": name, "algorithm": algorithm, "run": repeat, **row}
                    for row in trace
                )
        exact_ms = round(median(row["time_ns"] for row in exact_results) / 1e6, 6)
        for algorithm, runs in cases.items():
            for epsilon in TOLERANCES:
                actual, certified = zip(*(first_hits(trace, optimum, epsilon) for trace in runs))
                summaries.append({
                    "graph": name, "algorithm": algorithm, "epsilon": str(float(epsilon)),
                    "optimum": str(optimum), "exact_ms": exact_ms,
                    "completed_rounds_min": min(len(trace) for trace in runs),
                    "completed_rounds_max": max(len(trace) for trace in runs),
                    **details("actual", actual), **details("certified", certified),
                })
        # Keep a usable prefix on disk if a subsequent graph fails or times out.
        write_csv(args.out / "rounds.csv", traces[0].keys(), traces)
        write_csv(args.out / "exact.csv", exact_rows[0].keys(), exact_rows)
        write_csv(args.out / "summary.csv", summaries[0].keys(), summaries)
    (args.out / "manifest.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Completed {len(graphs)} graphs in {args.out}")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.stderr or str(error))
