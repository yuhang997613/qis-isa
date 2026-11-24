"""
test_p2_reversible_meta.py — P2 联合测试: 可逆 + 元学习

覆盖:
  - WKB 推荐配置 + 可逆分析 → 编译器决策链路
  - CompilePlan 估算加速比
  - 反馈学习: 编译结果回写 WKB, 下次推荐改善
  - 多程序版本: 相似程序复用配置
  - 可逆段冷启动 + 热启动
  - 与 P1 概率原生的接口兼容性
"""
import time
import pytest

from weave_summer_os.qsl.reversible import (
    LIROp,
    MIRInst,
    reversible_compile,
    analyze_program,
    ReversibilityReport,
)
from weave_summer_os.qsl.meta import (
    WaveKnowledgeBase,
    ReversibleMetaRecommender,
    CompilePlan,
    DEFAULT_CONFIG,
)


# ────────────────────────────────────────────────────────────
# 构造测试 MIR
# ────────────────────────────────────────────────────────────

def make_reversible_mir(n: int = 6) -> list:
    """构造一组全可逆的 MIR 指令链."""
    mir = []
    for i in range(n):
        mir.append(MIRInst(
            op=LIROp.WopWconv if i % 2 == 0 else LIROp.QopQft,
            dest=f"r{i}",
            src1=f"a{i}" if i == 0 else f"r{i-1}",
            src2=f"w{i}",
        ))
    return mir


def make_mixed_mir(n_fully: int = 4, n_soft: int = 2, n_irrev: int = 1) -> list:
    """构造混合可逆性 MIR."""
    mir = []
    for i in range(n_fully):
        mir.append(MIRInst(op=LIROp.WopWconv, dest=f"f{i}", src1=f"x{i}"))
    for i in range(n_soft):
        mir.append(MIRInst(op=LIROp.MopMac, dest=f"s{i}", src1=f"f{i}"))
    for i in range(n_irrev):
        mir.append(MIRInst(op=LIROp.RevMarker, dest=f"x{i}"))
    return mir


# ────────────────────────────────────────────────────────────
# 推荐器基本行为
# ────────────────────────────────────────────────────────────

class TestRecommenderBasics:

    def test_cold_start(self):
        """空 WKB → 默认配置 + 跟随可逆性分析."""
        rec = ReversibleMetaRecommender()
        plan = rec.recommend("any source", mir=make_reversible_mir(4))
        # 全可逆 → 启用可逆
        assert plan.reversible is True
        assert plan.config == DEFAULT_CONFIG
        assert "可逆" in plan.rationale

    def test_no_mir_fallback(self):
        """无 MIR → 跟随 WKB 配置."""
        rec = ReversibleMetaRecommender()
        plan = rec.recommend("no MIR source")
        assert plan.reversible is False  # 默认配置 reversible=False
        assert plan.reversibility_report is None

    def test_high_reversibility_enables(self):
        """高可逆比例 (≥70%) 强制启用可逆."""
        rec = ReversibleMetaRecommender()
        mir = make_reversible_mir(8)  # 全部完全可逆
        plan = rec.recommend("high rev source", mir=mir)
        assert plan.reversible is True
        assert plan.estimated_speedup > 1.0
        assert plan.reversibility_report.reversible_ratio == 1.0

    def test_low_reversibility_disables(self):
        """低可逆比例 (<70%) 禁用可逆."""
        rec = ReversibleMetaRecommender()
        mir = make_mixed_mir(n_fully=1, n_soft=1, n_irrev=4)  # 2/6 = 33%
        plan = rec.recommend("low rev source", mir=mir)
        assert plan.reversible is False
        assert "不可逆操作占主导" in plan.rationale

    def test_wkb_overrides_for_mid_range(self):
        """中等可逆比例, WKB 推荐可逆 → 启用."""
        wkb = WaveKnowledgeBase()
        wkb.record("mid source", {"reversible": True, "optimization_level": 3},
                   {"compile_time_s": 0.05})
        rec = ReversibleMetaRecommender(wkb=wkb)
        mir = make_mixed_mir(n_fully=3, n_soft=1, n_irrev=1)  # 4/5 = 80%
        plan = rec.recommend("mid source", mir=mir)
        assert plan.reversible is True


# ────────────────────────────────────────────────────────────
# 加速比估算
# ────────────────────────────────────────────────────────────

class TestSpeedupEstimation:

    def test_no_reversible_no_speedup(self):
        rec = ReversibleMetaRecommender()
        mir = make_mixed_mir(n_fully=2, n_soft=0, n_irrev=4)
        plan = rec.recommend("source", mir=mir)
        assert plan.reversible is False
        assert plan.estimated_speedup == 1.0

    def test_full_reversible_speedup(self):
        rec = ReversibleMetaRecommender()
        mir = make_reversible_mir(10)
        plan = rec.recommend("source", mir=mir)
        # 100% fully_reversible → 1 + 0.5*1.0 + 0.1*0 = 1.5x
        assert plan.estimated_speedup == pytest.approx(1.5, abs=1e-6)

    def test_partial_speedup_proportional(self):
        rec = ReversibleMetaRecommender()
        # 50% fully + 50% soft → 1 + 0.5*0.5 + 0.1*0.5 = 1.3x
        mir = make_mixed_mir(n_fully=5, n_soft=5, n_irrev=0)
        plan = rec.recommend("source", mir=mir)
        # 但因为无 irrevers, ratio=1.0 → 强制可逆
        assert plan.reversible is True
        # 5 fully / 10 total = 0.5; 5 soft / 10 = 0.5
        expected = 1.0 + 0.5 * 0.5 + 0.1 * 0.5
        assert plan.estimated_speedup == pytest.approx(expected, abs=1e-6)


# ────────────────────────────────────────────────────────────
# 反馈学习闭环
# ────────────────────────────────────────────────────────────

class TestFeedbackLearning:

    def test_record_outcome_grows_wkb(self):
        rec = ReversibleMetaRecommender()
        rec.record_outcome(
            source="src-1", config={"reversible": True, "optimization_level": 2},
            compile_time_s=0.05, exec_time_s=0.01, energy_j=1e-6, code_size_bytes=512,
        )
        assert len(rec.wkb) == 1

    def test_recommendation_improves_after_records(self):
        """多次记录后, 推荐应收敛到最优配置."""
        wkb = WaveKnowledgeBase()
        # 5 个相似程序, 最佳 config 是 reversible=False
        for i in range(5):
            wkb.record(
                f"src-{i}",
                {"reversible": False, "tag": f"v{i}"},
                {"compile_time_s": 0.01, "exec_time_s": 0.001,
                 "energy_j": 1e-9, "code_size_bytes": 256},
            )
        # 5 个相似程序, 较差 config 是 reversible=True
        for i in range(5):
            wkb.record(
                f"src-x{i}",
                {"reversible": True, "tag": f"slow{i}"},
                {"compile_time_s": 5.0, "exec_time_s": 5.0,
                 "energy_j": 1.0, "code_size_bytes": 1_000_000},
            )
        rec = ReversibleMetaRecommender(wkb=wkb)
        # 询问 "src-3" 相似程序 → 应推荐 v3 (最佳)
        plan = rec.recommend("src-3")
        assert plan.config.get("tag") == "v3"

    def test_outcome_loop_with_mir(self):
        """完整闭环: 推荐 → 编译 (可逆) → 反馈 → WKB 更新."""
        wkb = WaveKnowledgeBase()
        rec = ReversibleMetaRecommender(wkb=wkb)
        source = "test source v1"
        mir = make_reversible_mir(4)

        # 第一次: 冷启动
        plan1 = rec.recommend(source, mir=mir)
        assert plan1.reversible is True

        # 模拟编译 + 反馈
        rec.record_outcome(
            source=source,
            config=plan1.config,
            compile_time_s=0.02, exec_time_s=0.01,
            energy_j=1e-7, code_size_bytes=128,
        )
        assert len(rec.wkb) == 1

        # 第二次: 命中缓存
        plan2 = rec.recommend(source, mir=mir)
        assert plan2.config == plan1.config


# ────────────────────────────────────────────────────────────
# 可逆编译端到端
# ────────────────────────────────────────────────────────────

class TestReversibleEnd2End:

    def test_full_pipeline(self):
        """可逆分析 + WKB 推荐 + LIR 注入 全链路."""
        wkb = WaveKnowledgeBase()
        # 预热: 训练 WKB 倾向可逆
        for i in range(3):
            wkb.record(f"sim-{i}",
                       {"reversible": True, "optimization_level": 3},
                       {"compile_time_s": 0.05, "exec_time_s": 0.01,
                        "energy_j": 1e-7, "code_size_bytes": 256})

        rec = ReversibleMetaRecommender(wkb=wkb)
        source = "pipeline test"
        mir = make_reversible_mir(4)

        plan = rec.recommend(source, mir=mir)
        assert plan.reversible is True

        # 执行可逆编译
        lir = reversible_compile(mir)
        # RevMarker + 4 原始 + 注入的 Rev + RevEnd
        assert lir[0].op == LIROp.RevMarker
        assert lir[-1].op == LIROp.RevEnd
        n_rev = sum(1 for inst in lir if inst.op in (
            LIROp.RevWconv, LIROp.RevWatt, LIROp.RevWpool,
            LIROp.RevQft, LIROp.RevQwt, LIROp.RevQent,
        ))
        # 链式 r0→r1→r2→r3, 末值 r3 是死代码 → 注入 1 个 Rev
        # (Bennett: 仅死代码注入 uncompute)
        assert n_rev == 1

    def test_dead_code_injects_uncompute(self):
        """死代码 (dest 后续无引用) 应注入 uncompute."""
        # 构造: r0 被立即丢弃, r1 是死代码
        mir = [
            MIRInst(op=LIROp.WopWconv, dest="r0", src1="x", src2="w"),
            MIRInst(op=LIROp.QopQft, dest="r1", src1="a", src2="b"),
        ]
        lir = reversible_compile(mir)
        # RevMarker, WopWconv(r0 死), RevWconv, QopQft(r1 死), RevQft, RevEnd
        assert len(lir) == 6
        ops = [inst.op for inst in lir]
        assert ops == [LIROp.RevMarker, LIROp.WopWconv, LIROp.RevWconv,
                       LIROp.QopQft, LIROp.RevQft, LIROp.RevEnd]

    def test_compile_plan_includes_report(self):
        rec = ReversibleMetaRecommender()
        mir = make_mixed_mir(3, 2, 1)
        plan = rec.recommend("any", mir=mir)
        assert isinstance(plan.reversibility_report, ReversibilityReport)
        assert plan.reversibility_report.total == 6
        assert plan.reversibility_report.fully_reversible == 3
        assert plan.reversibility_report.soft_reversible == 2
        assert plan.reversibility_report.irreversible == 1


# ────────────────────────────────────────────────────────────
# 性能基准
# ────────────────────────────────────────────────────────────

class TestJointPerformance:

    def test_recommend_under_10ms(self):
        """推荐 + 可逆分析端到端 < 10ms."""
        wkb = WaveKnowledgeBase()
        for i in range(50):
            wkb.record(f"src-{i}", {"reversible": i % 2 == 0},
                       {"compile_time_s": 0.1})
        rec = ReversibleMetaRecommender(wkb=wkb)
        mir = make_reversible_mir(8)

        t0 = time.perf_counter()
        for _ in range(100):
            rec.recommend("any source", mir=mir)
        dt = time.perf_counter() - t0
        assert dt / 100 < 0.01

    def test_recommend_1000_sources_fast(self):
        """1000 个不同程序推荐 < 5s."""
        wkb = WaveKnowledgeBase()
        for i in range(100):
            wkb.record(f"src-{i}", {"reversible": True},
                       {"compile_time_s": 0.05})
        rec = ReversibleMetaRecommender(wkb=wkb)
        mir = make_reversible_mir(4)

        t0 = time.perf_counter()
        for i in range(1000):
            rec.recommend(f"query-{i}", mir=mir)
        dt = time.perf_counter() - t0
        assert dt < 5.0
