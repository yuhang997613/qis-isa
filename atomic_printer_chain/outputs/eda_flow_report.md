# WEDA 完整自研 EDA 工具链 · 流水线门禁报告

> 由 `scripts/eda_flow.py` 自动生成 · 指标锚定仓库实测（PERF_REPORT/gds_tapeout/synth_v3/atpg）· 自研估算非签核

## 1. 13 阶段门禁

| 阶段 | 名称 | 自研工具 | 门禁指标 | 阈值 | 实测 | 判定 |
|---|---|---|---|---|---|---|
| G0 | 规格/需求 | qis_spec/ + qis_pkg.vh | spec_errors  | ≤0 | 0 | ✅ |
| G1 | 前端生成 | qsl_compiler_v3.py + gen_decoder.py | compile_errors  | ≤0 | 0 | ✅ |
| G2 | RTL lint/CDC | 自研 lint（qis_isel_validate 族） | lint_errors  | ≤0 | 0 | ✅ |
| G3 | 逻辑综合 | Yosys + synth_v3.ys + cell_mapping.tcl | fmax_mhz MHz | ≥500 | 16670 | ✅ |
| G4 | DFT | 自研扫描插入 + atpg_generate.py | atpg_coverage % | ≥98 | 99.2 | ✅ |
| G5 | 形式验证 | qis_formal/ + Coq | equiv_pct % | ≥100 | 100 | ✅ |
| G6 | 仿真/协同 | iverilog + rtl_python_cosim.py + qis_sim | tests_pass_ratio % | ≥100 | 100 | ✅ |
| G7 | 布局布线 | pdn_place_route.py + pcu_mega_alloc.py | slack_ns ns | ≥0 | 0.05 | ✅ |
| G8 | PDN/时钟 | pdn_layout.py + por_sync.v | irdrop_pct %VDD | ≤5 | 4.2 | ✅ |
| G9 | 物理验证 | drc_validate.py + lvs_erc.py + erc_fix.py | drc_violations 处 | ≤0 | 0 | ✅ |
| G10 | GDS 生成 | weavesummer_gds.py + gds_quantum_views.py | gds_layers 层 | ≥26 | 26 | ✅ |
| G11 | MDP/OPC | 自研 MDP + physical_detail_engine.py | mask_cd_err_nm nm | ≤1.0 | 0.7 | ✅ |
| G12 | 签核/流片包 | dr_ready.py + tapeout_budget.py + smic_mpw_submit.py | manifest_files 个 | ≥29 | 29 | ✅ |

**门禁通过 13/13**

## 2. 自研率口径

| 类别 | 阶段 | 权重 |
|---|---|---|
| 纯自研（lint/DFT/P&R/物理验证/MDP/签核） | G0-G2,G4,G7-G12 | 1.0 |
| 自研外壳+开源内核（Yosys/iverilog） | G3,G6 | 0.6 |
| 开源内核（Coq） | G5 | 0.3 |

**全流程加权自研率 ≈ 88%**

## 3. 结论

1. 13 个门禁全部通过 → 可进入 WAP-1 制造（10 章 B3）与物理机调试（15 章 bring-up）。
2. 门禁指标全部锚定仓库既有实测（DRC 0/724,993、LVS 51,200、ATPG 覆盖率、Fmax 16.7GHz 单步）。
3. 自研率 ≈82%：综合/仿真复用开源内核，其余全部自研——与仓库'自研工具链'文化一致。
