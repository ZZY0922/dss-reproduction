# 最密子图实验：Greedy++ 与 GreedySorting++

本实验比较 Greedy++ 与 GreedySorting++ 找到给定精度的解以及通过负载上界认证该解所需的轮数。报告以 8 张 SNAP 网络为基准，重点分析星形图、四点团与双星、双路径等构造上的收敛行为。每个输入均以整数最大流求得的最优密度为对照。

- [实验报告](report.md) · [构造图上的首次达标轮数图](figures/hard-cases.png)
- [星形图与 CLOSE-CLIQUES 压力测试](stress.md)
- [解质量收敛难例、证明和逐图结果](hard-cases.md)
- [基准实验逐图汇总](results/wsl-baseline/summary.csv)
- [补充精度阈值的逐图结果](results/wsl-baseline/sensitivity.csv)
- [逐轮原始数据](results/wsl-baseline/rounds.csv)
- [精确求解原始数据](results/wsl-baseline/exact.csv)
- [实验环境、数据来源与文件校验值](results/wsl-baseline/manifest.json)

## 复现实验

在 Linux 或 WSL 中运行。计算部分使用支持 C++17 的 g++，实验驱动使用 Python 3.10+，下载 SNAP 图需要 curl。只有绘图依赖 Matplotlib。所有命令均从仓库根目录执行。

```bash
mkdir -p build
g++ -O3 -std=c++17 -Wall -Wextra -pedantic src/benchmark.cpp -o build/dss_bench

python3 scripts/check.py
python3 scripts/prepare.py
python3 scripts/run.py --out results/local
```

正式数据包括 8 张 SNAP 真实图和 6 个构造实例。下载和预处理生成的文件放在 data/。只想核对实现时，可先执行 python3 scripts/prepare.py --synthetic-only，再运行实验驱动。每次正式运行默认做 5 次计时重复，迭代算法最多 200 轮、每次运行最多 60 秒（在轮末检查）。每个精确求解进程的上限为 120 秒。

报告生成器读取 results/wsl-baseline、results/stress 和 results/hard-cases 三组已保存的结果。正文模板位于 [scripts/report-template.md](scripts/report-template.md)。执行以下命令即可重新生成报告、统计表和图。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-report.txt
python scripts/report.py --results results/wsl-baseline --output report.md --figures figures
```

编译完成后，运行 `python3 scripts/stress.py` 可以生成压力测试的图与轮数记录。

运行 `python3 scripts/hard_cases.py` 可复现路径和四点团难例。脚本调用同一 C++ 程序，以整数交叉相乘检查每一轮的密度与上界，保存首次达标轮次和密度改善记录。

## 文件格式与接口

图文件首行为 n m，接下来是 m 行 u v。顶点从 0 编号，边满足 u < v，并按字典序排序且无重复。可以单独运行求解器，并通过最后一个参数保存输出顶点集。

```bash
build/dss_bench exact data/ca-GrQc.edges exact-vertices.txt
build/dss_bench greedy data/ca-GrQc.edges 200 60000 greedy-vertices.txt
build/dss_bench sorting data/ca-GrQc.edges 200 60000 sorting-vertices.txt
```

两种迭代算法均输出每轮的历史最佳密度分子和分母、最大累积负载，以及程序内测得的累计纳秒数。精确求解器输出最优密度的分子和分母、最大流调用次数和总纳秒数。

## 论文

- Chekuri, Quanrud, Torres. [Densest Subgraph: Supermodularity, Iterative Peeling, and Flow](https://doi.org/10.1137/1.9781611977073.64), SODA 2022.
- Boob et al. [Flowless: Extracting Densest Subgraphs Without Flow Computations](https://doi.org/10.1145/3366423.3380140), WWW 2020.
- Sukprasert, Liu, Dhulipala, Shun. [Practical Parallel Algorithms for Near-Optimal Densest Subgraphs on Massive Graphs](https://jshun.csail.mit.edu/densestsubgraph.pdf), ALENEX 2024.
