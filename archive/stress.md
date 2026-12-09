# 迭代收敛与认证压力测试

此页归档了早期的认证实验与配套图表。当前实验的复现入口见 [项目说明](../README.md)。[早期收敛曲线](figures/convergence.png) · [早期计时对比](figures/real-graph-times.png)

使用主实验的两种算法与固定编号平局规则。每个实例先求精确最优密度，再逐轮记录历史最佳密度 $\rho_t$ 和上界 $U_t=\max_v\ell_v^{(t)}/t$。本组比较确定性的首次轮数，每个配置运行一次。

## 1. 星形图上的认证延迟

取星形图 $K_{1,k}$，给中心编号 0，其余顶点依次编号。全图的密度 $\rho^\star=k/(k+1)$ 为最优，所以两种算法第一轮都已经找到最优解。固定编号使 GreedySorting++ 首轮先剥离中心，中心吸收全部 $k$ 条边的负载。

随后的第 2 至 $k+1$ 轮，所有叶子的轮初负载都严格小于中心。每轮叶子都先被剥离，各增加 1，中心负载保持为 $k$。因此对 $1\le t\le k+1$，有 $U_t=k/t$。将它代入认证条件，得到

$$
t_{\mathrm{cert}}=\min\{t:\rho_t\ge(1-\varepsilon)U_t\}
  =\left\lceil(1-\varepsilon)(k+1)\right\rceil .
$$

| 顶点数 | Greedy++ 首次 95% 认证 | GreedySorting++ 首次 95% 认证 | GreedySorting++ 首次 99% 认证 |
| ---: | ---: | ---: | ---: |
| 128 | 1 | 122 | 127 |
| 512 | 1 | 487 | 507 |
| 2,048 | 1 | 1,946 | 2,028 |
| 8,192 | 1 | 7,783 | 8,111 |

对固定精度，$\Delta/\rho^\star=k+1$，因此这个确定性平局规则下，GreedySorting++ 使用 $U_t$ 进行认证需要 $\Theta(\Delta/\rho^\star)$ 轮。

## 2. CLOSE-CLIQUES 上的解质量停滞

复用 Harb、Quanrud 和 Chekuri 的图结构，取 $K_{30,2000}$ 与 20 个 $K_{60}$ 的不交并。总计 3,230 个顶点、95,400 条边。二分图分量的密度为 $6000/203$，高于每个团的密度 $29.5$，因此最优密度为 $6000/203$。本实验将二分图小侧、大侧和各团依次编号，沿用各自剥离序列产生候选解。 [CLOSE-CLIQUES 数据设置](https://chekuri.cs.illinois.edu/papers/DSG_NeuRIPS.pdf#page=8)

| 目标精度 | Greedy++ 实际达标 | GreedySorting++ 实际达标 | Greedy++ 自身认证 | GreedySorting++ 自身认证 |
| --- | ---: | ---: | ---: | ---: |
| 99% | 1 | 1 | 44 | 68 |
| 99.9% | 1 | 1 | 338 | 68 |
| 99.99% | 308 | 63 | 2,048 轮内未认证 | 68 |
| 100% | 348 | 63 | 2,048 轮内未认证 | 406 |

Greedy++ 第 2 轮取得的密度为最优值的 99.9775%，直到第 288 轮才进一步提高。GreedySorting++ 在第 63 轮第一次取得精确最优解。这里监测的是实际候选解质量，认证轮数另见表中对应两列。

## 3. 与理论轮数界的关系

SODA 2022 给出的 $O(\Delta\ln n/(\rho^\star\varepsilon^2))$ 是获得近似解的充分轮数。星形图结果量化了固定平局规则下认证对 $\Delta/\rho^\star$ 的依赖，CLOSE-CLIQUES 结果展示了严格精度下的解质量停滞。验证该上界的紧性还需要与其参数依赖相匹配的近似解轮数下界。 [SODA 2022 定理 4.1](https://doi.org/10.1137/1.9781611977073.64)

[生成和测试脚本](stress.py) · [逐图结果](results/stress/summary.csv) · [逐轮记录](results/stress/rounds.csv)
