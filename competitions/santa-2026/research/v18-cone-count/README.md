# V18 云端基线诊断与原目标依赖锥规模原型

上轮 [等长分解开发批](../../docs/reports/v18-equal-length/report.md) 已停止。此次只对少量官方题面独立求解，不跑原复核集。所有改动在研究影子源码中，生产 src/ 不变。

## 基线诊断复现

在赛题目录，以官方 puzzles.csv 放置于本地 data（不提交）：

```sh
python research/v18-cone-count/build.py plain experiments/v18-cone-count/plain --bloom
python research/v18-cone-count/build.py probe experiments/v18-cone-count/probe
python research/v18-cone-count/build.py right experiments/v18-cone-count/right
python research/v18-cone-count/diagnose.py --puzzles data/puzzles.csv \
  --builds experiments/v18-cone-count --out experiments/v18-cone-count/diagnosis
```

三题固定为分层漂移见证（independent 0312、bands 0681、compact 0027）。对原题构造：
- plain：未修改生产原生源码；
- NN：原表达式、带标签的 draw 探针；
- RR/LR/LL/RL：分别明确构造双实参与 rescue 双实参的右/左求值顺序。只改变 draw 赋值顺序，不增加随机调用；
- right：仅明确右到左顺序，不含探针日志。
探针记录 RNG 调用标签、调用前后 state、返回值、构造参数、逐次 append 及 rescue 入口。四个定序对照用于隔离构造和排程两个调用位置，绝非种子或参数搜索。旧 P1 哈希仅在求解及回放封存后读取用于事后核对。

## 独立云端基线入口

```sh
python research/v18-cone-count/baseline.py --puzzles data/puzzles.csv \
  --ids scored_0312 scored_0681 scored_0027 \
  --build experiments/v18-cone-count/right \
  --bloom experiments/v18-cone-count/plain/bloom \
  --out experiments/v18-cone-count/standalone-baseline
```

每次从空图运行 raw/hub1/hub12，严格择短；两次输出的候选/native/program/选择及 Bloom 指纹必须完全相同，各输出 CSV 双回放。不得用历史程序作为输入。该明确求值顺序为本地云端基线，并不默认是旧 Apple Clang P1 基线。

历史兼容见证也可以指定 probe build 和 --order left（默认关闭逐条探针日志）复跑。此模式已在三个见证上匹配 P1 全部八个候选程序哈希，尚未核验其余漂移题。

## 直接依赖锥计数原型（已停止，禁止自动扩样）

仅一次六题 A/B，先通过诊断稳定性和 A 同一性检查。题单、成本和门槛在 [freeze.json](freeze.json)；完整结果在 [基线诊断](../../docs/reports/v18-cone-count/diagnosis.md) 和 [原型报告](../../docs/reports/v18-cone-count/ab.md)。

```sh
g++ -O3 -std=c++17 -Iresearch/v18-cone-count -Isrc/algorithms/native \
  -o /tmp/santa-cone-test research/v18-cone-count/test_cone.cpp
/tmp/santa-cone-test
python research/v18-cone-count/build.py prototype experiments/v18-cone-count/prototype
python research/v18-cone-count/experiment.py --puzzles data/puzzles.csv \
  --diag experiments/v18-cone-count/diagnosis --build experiments/v18-cone-count/prototype \
  --bloom experiments/v18-cone-count/plain/bloom --out experiments/v18-cone-count/ab
python research/v18-cone-count/export_report.py experiment \
  --run experiments/v18-cone-count/ab --out experiments/v18-cone-count/audit-export
```

上面的命令只供复现，正式运行不得覆盖已有 evidence 目录，不得运行原复核集。
