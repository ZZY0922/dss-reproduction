# 最密子图实验：Greedy++ 与 GreedySorting++

本实验比较 Greedy++ 与 GreedySorting++ 首次达到给定精度所需的轮数。报告涵盖 8 张 SNAP 网络、320 张独立随机图和 40 张随机森林，并分析四点团与双星、双路径等构造上的收敛行为。每个输入均以整数最大流求得的最优密度为对照。

- [实验报告](report.md) · [构造图上的首次达标轮数图](figures/hard-cases.png)
- [随机图与随机森林的收敛图](figures/random-graphs.png) · [分组统计](results/random/summary.csv) · [逐图结果与种子](results/random/all_trials.csv)
- [解质量收敛难例、证明和逐图结果](hard-cases.md)
- [基准实验逐图汇总](results/wsl-baseline/summary.csv)
- [补充精度阈值的逐图结果](results/wsl-baseline/sensitivity.csv)
- [逐轮原始数据](results/wsl-baseline/rounds.csv)
- [精确求解原始数据](results/wsl-baseline/exact.csv)
- [实验环境、数据来源与文件校验值](results/wsl-baseline/manifest.json)

## 复现实验

### 用已保存的结果生成报告

在项目根目录执行以下命令。报告读取 `results/wsl-baseline`、`results/random` 和 `results/hard-cases`，按 [报告模板](scripts/report-template.md) 生成正文和两张图。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-report.txt
python scripts/report.py
```

### 从图数据复跑

在 Linux 或 WSL 中执行。求解器使用支持 C++17 的 g++。下载 SNAP 图需要 curl，实验脚本使用 Python 3.10 或更高版本。复跑结果统一写入 `results/local/`。

```bash
mkdir -p build
g++ -O3 -std=c++17 -Wall -Wextra -pedantic src/benchmark.cpp -o build/dss_bench
python -m pip install numpy==2.2.6

python scripts/check.py
python scripts/prepare.py --real-only
python scripts/run.py --out results/local/wsl-baseline
python scripts/random_graphs.py --out results/local/random
python scripts/hard_cases.py --out results/local/hard-cases

python scripts/report.py \
  --results results/local/wsl-baseline \
  --random results/local/random \
  --hard-cases results/local/hard-cases \
  --output results/local/report.md \
  --figures results/local/figures
```

- **真实网络。** `prepare.py --real-only` 准备 8 张 SNAP 网络。基准测试默认重复 5 次，每次迭代最多 200 轮、60 秒，时间在轮末检查。每次精确求解的进程上限为 120 秒。保存的基准原始日志还包含早期的 6 个构造实例。报告按清单中的数据来源筛选 SNAP 网络，再计算 95%、99%、99.9% 和精确最优四档的首次达标指标。
- **随机图与随机森林。** 运行环境为 Python 3.10.12 和 NumPy 2.2.6。逐图文件中 `family` 与 `seed` 指定模型和种子。独立随机图以 `er` 开头，后接期望平均度，随机森林记为 `trees`。后缀 `_990`、`_999`、`_1000` 表示达到 99%、99.9% 和精确最优的首次轮数，空白表示 2,000 轮内未达标。`_first` 是首轮最佳密度与最优密度之比。脚本按 40、250、2,000 轮逐档扩大预算，每档从零负载开始，按最后一次运行的轨迹统计。
- **构造难例。** `hard_cases.py` 生成路径与四点团构造，校验解析最优值，记录首次达标、精确最优轮数和最佳密度改善。预算见 [构造难例的逐图汇总](results/hard-cases/summary.csv)。

早期的压力测试、图表和复现脚本集中放在 [实验归档](archive/stress.md)。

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
