# v50 crossover probe：近期候选 value set 两两并集上 exact，93 题 infeasible、8 题 time_limit

2026-12-25，接 v49（131,155）的新方向探查。不是新候选机制的门槛实验，只是
对“在近期多轮 v21 pass 产生的高质量 value set 之间做精确重组（path relinking）”
做一次 probe。

- 输入：v23-next → v49 的 22 份候选输出中同题的 unique value set（164 题有 >1 个）。
- 对每题取**并集最小**的两两份 value set，U = 并集 ∪ starts；只做 `U≤150` 的题（101 题）。
- 用 v24 `union_exact.solve_stage`，universe=U，`strict_bound=|S_current|−1`，
  per-puzzle 30 s time limit。调用数与状态：[results.json](results.json)。
- 结果：**93/101 status=infeasible、8/101 time_limit（objective=None），0 个严格更短程序**；
  总 wall ≈1,088 s。最小 U=40（scored_0866）到 150。
- 解读：把我们的不同轮次候选 value set 做“并集后精确重组”没有发现比 131,155 更小的闭包
  （至少在 101 个并集≤150 的题上）。该 probe 不是对这些题全体可能性的证明；更大 U 的
  组合未测。据此不把 path relinking 作为下一主方向。
