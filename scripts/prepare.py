"""Download public SNAP edge lists and generate structural test graphs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess


SNAP = "https://snap.stanford.edu/data/"
REAL_GRAPHS = (
    ("ca-GrQc", "合作", "ca-GrQc.txt.gz", "ca-GrQc.html"),
    ("ca-HepPh", "合作", "ca-HepPh.txt.gz", "ca-HepPh.html"),
    ("email-Eu-core", "通信", "email-Eu-core.txt.gz", "email-Eu-core.html"),
    ("email-Enron", "通信", "email-Enron.txt.gz", "email-Enron.html"),
    ("ego-Facebook", "社交", "facebook_combined.txt.gz", "ego-Facebook.html"),
    ("Wiki-Vote", "社交", "wiki-Vote.txt.gz", "wiki-Vote.html"),
    ("p2p-Gnutella08", "网络基础设施", "p2p-Gnutella08.txt.gz", "p2p-Gnutella08.html"),
    ("as-caida-20071105", "网络基础设施", "as-caida20071105.txt.gz", "as-caida.html"),
)


def write_graph(directory, name, family, n, edges, **details):
    edges = sorted(edges)
    degree = [0] * n
    path = directory / f"{name}.edges"
    with path.open("w", encoding="ascii", newline="\n") as output:
        output.write(f"{n} {len(edges)}\n")
        for u, v in edges:
            output.write(f"{u} {v}\n")
            degree[u] += 1
            degree[v] += 1
    return {
        "id": name,
        "family": family,
        "file": path.name,
        "n": n,
        "m": len(edges),
        "max_degree": max(degree),
        "sha256": sha256(path.read_bytes()).hexdigest(),
        **details,
    }


def download_graph(spec, directory, cache):
    name, family, filename, webpage = spec
    archive = cache / filename
    if not archive.exists():
        partial = archive.with_suffix(".partial")
        subprocess.run(
            ["curl", "-fsSL", "--retry", "2", "--connect-timeout", "12",
             "--max-time", "90", "-o", str(partial), SNAP + filename],
            check=True,
        )
        partial.replace(archive)
    edges = set()
    vertices = set()
    with gzip.open(archive, "rt", encoding="ascii") as source:
        for line in source:
            fields = line.split()
            if not fields or fields[0].startswith("#"):
                continue
            u, v = map(int, fields[:2])
            vertices.update((u, v))
            if u != v:
                edges.add((min(u, v), max(u, v)))
    indices = {v: i for i, v in enumerate(sorted(vertices))}
    return write_graph(
        directory, name, family, len(vertices),
        ((indices[u], indices[v]) for u, v in edges),
        source=SNAP + webpage, download=SNAP + filename,
        archive_sha256=sha256(archive.read_bytes()).hexdigest(),
    )


def synthetic_graphs(directory):
    for n in (513, 4097, 16385):
        hub = n // 2
        yield write_graph(
            directory, f"star-{n}", "星形图", n,
            ((min(v, hub), max(v, hub)) for v in range(n) if v != hub),
            optimum=[n - 1, n],
        )
    for right, ring in ((64, 1024), (512, 8192), (1024, 16384)):
        left = 8
        offset = left + right
        edges = {(u, v) for u in range(left) for v in range(left, offset)}
        for u in range(ring):
            for distance in range(1, 6):
                v = (u + distance) % ring
                edges.add((offset + min(u, v), offset + max(u, v)))
        yield write_graph(
            directory, f"bipartite-ring-{right}", "二分图与正则图的并",
            offset + ring, edges, optimum=[left * right, offset],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--real-only", action="store_true", help="Prepare only the eight SNAP networks")
    source.add_argument("--synthetic-only", action="store_true", help="Prepare structural test graphs without downloads")
    args = parser.parse_args()
    directory = args.data
    cache = directory / "downloads"
    cache.mkdir(parents=True, exist_ok=True)
    graphs = [] if args.real_only else list(synthetic_graphs(directory))
    if not args.synthetic_only:
        with ThreadPoolExecutor(max_workers=4) as executor:
            graphs = [
                *executor.map(lambda spec: download_graph(spec, directory, cache), REAL_GRAPHS),
                *graphs,
            ]
    manifest = directory / "manifest.json"
    manifest.write_text(json.dumps(graphs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for graph in graphs:
        print(f"{graph['id']}: {graph['n']} vertices, {graph['m']} edges")


if __name__ == "__main__":
    main()
