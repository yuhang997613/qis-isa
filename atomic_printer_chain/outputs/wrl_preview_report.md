# WRL 配方语言 · 编译与数字孪生预演报告

> 由 `scripts/run_wrl.py` 自动生成 · 固定种子蒙特卡洛（seed=42, n=300）· 原型级模型

## 1. 配方总览

| 作业 | 腔体 | 步骤 | 断言 | 语义校验 | 预演通过率 | 判定 |
|---|---|---|---|---|---|---|
| C04-MTJ-PILLAR-70NM | CH-M | 3 | 3 | ✅ | 1.0 | ✅ 通过 |
| C05-ALE-BARRIER-FINISH | CH-Q | 1 | 3 | ✅ | 1.0 | ✅ 通过 |
| P04-LITHO-CD25 | CH-L | 3 | 3 | ✅ | 0.99 | ✅ 通过 |
| P05-MTJ-STACK-DUALMGO | CH-M | 4 | 4 | ✅ | 0.9933 | ✅ 通过 |
| P06-BARRIER-ALD-05NM | CH-Q | 3 | 5 | ✅ | 1.0 | ✅ 通过 |

## 2. 逐配方预演明细

### C04-MTJ-PILLAR-70NM（c04_mtj_pillar.wrl）

- 腔体：CH-M · 晶圆：300mm · 步骤：HARDMASK_ETCH → IBE_MAIN → ALE_FINISH

| 指标 | mean | 3σ | 断言通过率 |
|---|---|---|---|
| cd_3s | 2.15 | 0.0 | 100% |
| tmr_retain | 99.34 | 0.0 | 100% |
| sidewall_damage | 0.22 | 0.0 | 100% |

### C05-ALE-BARRIER-FINISH（c05_ale_finish.wrl）

- 腔体：CH-Q · 晶圆：300mm · 步骤：ALE_FINISH

| 指标 | mean | 3σ | 断言通过率 |
|---|---|---|---|
| remaining | 0.5 | 0.0 | 100% |
| sidewall_damage | 0.05 | 0.0 | 100% |

### P04-LITHO-CD25（p04_litho.wrl）

- 腔体：CH-L · 晶圆：300mm · 步骤：EXPOSE → PEB → DEVELOP

| 指标 | mean | 3σ | 断言通过率 |
|---|---|---|---|
| cd | 25.0303 | 1.4862 | 99% |
| overlay | 4.5137 | 1.8252 | 100% |

### P05-MTJ-STACK-DUALMGO（p05_mtj_stack.wrl）

- 腔体：CH-M · 晶圆：300mm · 步骤：SPUTTER_REF → ALD_MGO → SPUTTER_FREE → ANNEAL_MAGNETIC

| 指标 | mean | 3σ | 断言通过率 |
|---|---|---|---|
| thickness | 0.8999 | 0.0045 | 100% |
| tmr | 220.5468 | 23.7175 | 99% |
| coverage | 99.6989 | 0.1518 | 100% |

### P06-BARRIER-ALD-05NM（p06_barrier_ald.wrl）

- 腔体：CH-Q · 晶圆：300mm · 步骤：ALD_MGO → ANNEAL_VACUUM → ALE_FINISH

| 指标 | mean | 3σ | 断言通过率 |
|---|---|---|---|
| thickness | 0.5001 | 0.0025 | 100% |
| remaining | 0.4001 | 0.0025 | 100% |
| coverage | 99.7011 | 0.1521 | 100% |

## 3. 结论

- 配方总数：5 · 通过：5 · 失败：0
- 语义校验：腔体/步骤/参数窗口/步骤顺序/ACCEPT 断言 全覆盖；ACCEPT 缺失或指标未建模会显式告警。
- 数字孪生：全部配方在固定种子下完成 300 次蒙特卡洛预演，通过率 ≥95% 视为工艺窗口落窗。
- 与 11 章 §3.2 一致：每个 APU 有 WRL 模板，验收标准内嵌为 ACCEPT 断言；编译产物即上机 runcard。
