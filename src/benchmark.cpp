#include <algorithm>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <functional>
#include <iostream>
#include <numeric>
#include <queue>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

using Int = std::int64_t;
using Clock = std::chrono::steady_clock;

struct Graph {
    std::vector<std::vector<int>> neighbors;
    std::vector<std::pair<int, int>> edges;

    explicit Graph(const std::string& path) {
        std::ifstream input(path);
        int n, m;
        if (!(input >> n >> m) || n < 2 || m < 1) {
            throw std::runtime_error("Expected n >= 2 and m >= 1 in " + path);
        }
        neighbors.resize(n);
        edges.reserve(m);
        for (int i = 0; i < m; ++i) {
            int u, v;
            if (!(input >> u >> v) || u < 0 || u >= v || v >= n ||
                (!edges.empty() && edges.back() >= std::pair{u, v})) {
                throw std::runtime_error("Expected sorted, distinct edges 0 <= u < v < n");
            }
            neighbors[u].push_back(v);
            neighbors[v].push_back(u);
            edges.emplace_back(u, v);
        }
        std::string trailing;
        if (input >> trailing) {
            throw std::runtime_error("Unexpected data after edge list");
        }
    }
};

struct Density {
    Int edges;
    int vertices;

    bool less_than(Density other) const {
        return edges * other.vertices < other.edges * vertices;
    }
};

Int elapsed_ns(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
}

struct Round {
    Density best;
    Int max_load;
    Int time_ns;
};

void save_vertices(const char* path, const std::vector<int>& vertices) {
    std::ofstream output(path);
    for (int v : vertices) {
        output << v << '\n';
    }
    if (!output) {
        throw std::runtime_error("Could not write vertex set");
    }
}

void run_greedy(const Graph& graph, bool sorting, int budget, Int limit_ms, const char* witness) {
    using Key = std::pair<Int, int>;
    auto start = Clock::now();
    const int n = graph.neighbors.size();
    std::vector<Int> load(n);
    std::vector<int> degree(n), order(n), best_vertices(n);
    std::vector<unsigned char> alive(n);
    std::iota(best_vertices.begin(), best_vertices.end(), 0);
    std::vector<Round> rounds;
    rounds.reserve(budget);
    Density best{static_cast<Int>(graph.edges.size()), n};

    for (int t = 0; t < budget; ++t) {
        for (int v = 0; v < n; ++v) {
            degree[v] = graph.neighbors[v].size();
            alive[v] = true;
            order[v] = v;
        }
        std::vector<Key> keys;
        if (sorting) {
            std::sort(order.begin(), order.end(), [&](int u, int v) {
                return std::pair{load[u], u} < std::pair{load[v], v};
            });
        } else {
            keys.reserve(n);
            for (int v = 0; v < n; ++v) {
                keys.emplace_back(load[v] + degree[v], v);
            }
        }
        std::priority_queue<Key, std::vector<Key>, std::greater<Key>> queue(
            std::greater<Key>{}, std::move(keys));
        Int remaining_edges = graph.edges.size();
        int best_suffix = n;
        for (int i = 0; i < n; ++i) {
            const Density candidate{remaining_edges, n - i};
            if (best.less_than(candidate)) {
                best = candidate;
                best_suffix = i;
            }
            if (!sorting) {
                while (!alive[queue.top().second] ||
                       queue.top().first != load[queue.top().second] + degree[queue.top().second]) {
                    queue.pop();
                }
                order[i] = queue.top().second;
                queue.pop();
            }
            const int v = order[i];
            alive[v] = false;
            load[v] += degree[v];
            remaining_edges -= degree[v];
            for (int u : graph.neighbors[v]) {
                if (alive[u]) {
                    --degree[u];
                    if (!sorting) {
                        queue.emplace(load[u] + degree[u], u);
                    }
                }
            }
        }
        if (best_suffix != n) {
            best_vertices.assign(order.begin() + best_suffix, order.end());
        }
        const Int max_load = *std::max_element(load.begin(), load.end());
        const Int time_ns = elapsed_ns(start);
        rounds.push_back({best, max_load, time_ns});
        if (time_ns >= limit_ms * 1000000) {
            break;
        }
    }
    std::cout << "round,best_edges,best_vertices,max_load,time_ns\n";
    for (std::size_t i = 0; i < rounds.size(); ++i) {
        const auto& [density, max_load, time_ns] = rounds[i];
        std::cout << i + 1 << ',' << density.edges << ',' << density.vertices << ','
                  << max_load << ',' << time_ns << '\n';
    }
    if (witness) {
        save_vertices(witness, best_vertices);
    }
}

class Dinic {
    struct Edge {
        int to;
        int reverse;
        Int capacity;
    };

    std::vector<std::vector<Edge>> adjacency;
    std::vector<int> level;
    std::vector<std::size_t> next_edge;

    bool build_levels(int source, int sink) {
        std::fill(level.begin(), level.end(), -1);
        std::queue<int> queue;
        level[source] = 0;
        queue.push(source);
        while (!queue.empty()) {
            int u = queue.front();
            queue.pop();
            for (const auto& edge : adjacency[u]) {
                if (edge.capacity > 0 && level[edge.to] < 0) {
                    level[edge.to] = level[u] + 1;
                    queue.push(edge.to);
                }
            }
        }
        return level[sink] >= 0;
    }

    Int send(int u, int sink, Int limit) {
        if (u == sink) {
            return limit;
        }
        for (auto& i = next_edge[u]; i < adjacency[u].size(); ++i) {
            auto& edge = adjacency[u][i];
            if (edge.capacity == 0 || level[edge.to] != level[u] + 1) {
                continue;
            }
            const Int pushed = send(edge.to, sink, std::min(limit, edge.capacity));
            if (pushed > 0) {
                edge.capacity -= pushed;
                adjacency[edge.to][edge.reverse].capacity += pushed;
                return pushed;
            }
        }
        return 0;
    }

public:
    explicit Dinic(int n) : adjacency(n), level(n), next_edge(n) {}

    void add(int u, int v, Int forward, Int reverse = 0) {
        const int u_index = adjacency[u].size();
        const int v_index = adjacency[v].size();
        adjacency[u].push_back({v, v_index, forward});
        adjacency[v].push_back({u, u_index, reverse});
    }

    Int flow(int source, int sink, Int limit) {
        Int total = 0;
        while (total < limit && build_levels(source, sink)) {
            std::fill(next_edge.begin(), next_edge.end(), 0);
            while (total < limit) {
                const Int pushed = send(source, sink, limit - total);
                if (pushed == 0) {
                    break;
                }
                total += pushed;
            }
        }
        return total;
    }

    bool source_side(int v) const {
        return level[v] >= 0;
    }
};

void run_exact(const Graph& graph, const char* witness) {
    const auto start = Clock::now();
    const int n = graph.neighbors.size();
    const Int m = graph.edges.size();
    Density best{m, n};
    std::vector<int> best_vertices(n);
    std::iota(best_vertices.begin(), best_vertices.end(), 0);
    int calls = 0;
    for (;;) {
        const Int common = std::gcd(best.edges, static_cast<Int>(best.vertices));
        const Int a = best.edges / common;
        const Int b = best.vertices / common;
        const Int limit = 2 * m * b;
        const int source = n, sink = n + 1;
        Dinic network(n + 2);
        for (int v = 0; v < n; ++v) {
            network.add(source, v, b * static_cast<Int>(graph.neighbors[v].size()));
            network.add(v, sink, 2 * a);
        }
        for (auto [u, v] : graph.edges) {
            network.add(u, v, b, b);
        }
        ++calls;
        if (network.flow(source, sink, limit) == limit) {
            break;
        }
        best_vertices.clear();
        for (int v = 0; v < n; ++v) {
            if (network.source_side(v)) {
                best_vertices.push_back(v);
            }
        }
        Int edges = 0;
        for (auto [u, v] : graph.edges) {
            edges += network.source_side(u) && network.source_side(v);
        }
        const Density candidate{edges, static_cast<int>(best_vertices.size())};
        if (candidate.vertices == 0 || !best.less_than(candidate)) {
            throw std::runtime_error("Min-cut failed to improve an uncertified solution");
        }
        best = candidate;
    }
    const Int time_ns = elapsed_ns(start);
    std::cout << "best_edges,best_vertices,flow_calls,time_ns\n"
              << best.edges << ',' << best.vertices << ',' << calls << ',' << time_ns << '\n';
    if (witness) {
        save_vertices(witness, best_vertices);
    }
}

int main(int argc, char** argv) try {
    if ((argc == 3 || argc == 4) && std::string(argv[1]) == "exact") {
        run_exact(Graph(argv[2]), argc == 4 ? argv[3] : nullptr);
        return 0;
    }
    if (argc == 5 || argc == 6) {
        const std::string algorithm = argv[1];
        const int rounds = std::stoi(argv[3]);
        const Int limit_ms = std::stoll(argv[4]);
        if ((algorithm == "greedy" || algorithm == "sorting") && rounds > 0 && limit_ms > 0) {
            run_greedy(Graph(argv[2]), algorithm == "sorting", rounds, limit_ms,
                       argc == 6 ? argv[5] : nullptr);
            return 0;
        }
    }
    std::cerr << "Usage: dss_bench exact GRAPH [WITNESS]\n"
              << "       dss_bench {greedy|sorting} GRAPH ROUNDS TIME_MS [WITNESS]\n";
    return 2;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
