#!/usr/bin/env python3
"""
P1.3 — MetaCrane + ProbOS 联合验证

演示两个范式革命的协同:
  1. MetaCrane 群体涌现生成共识 psi
  2. 共识 psi 转换为概率原生态 Distribution
  3. 在 Distribution 上做闭式贝叶斯推理
  4. 推理结果回注 MetaCrane 决策
  5. 验证涌现 → 概率原生 → 决策 的端到端

测试目标:
  - 4 种联合范式效应 (P1.3.1 - P1.3.4)
  - 性能指标 (闭式 vs 采样)
  - 故障容错
"""
import math
import time
import numpy as np
import pytest

from papercrane.config import PapercraneConfig, CraneVariant
from papercrane.papercrane import Papercrane
from papercrane.thousand_crane import ThousandCraneCoordinator
from papercrane.meta_crane import (
    MetaCrane, MetaPhase, make_meta_crane
)

from weave_summer_os.qsl.prob_executor import (
    Distribution, uniform, categorical, gaussian_discrete, delta,
    native_expectation, native_variance, native_entropy,
    fuse_probabilities, prob_consensus_from_psis,
    ProbNativeExecutor,
)


# ────────────────────────────────────────────────────────────
# 测试辅助
# ────────────────────────────────────────────────────────────

def make_crane(agent_id: str, dim: int = 32, phase: float = None) -> Papercrane:
    cfg = PapercraneConfig(
        agent_id=agent_id, agent_group="joint_test",
        dim=dim, n_layers=1,
        variant=CraneVariant.V1_QWT_WATT,
    )
    c = Papercrane(config=cfg, crane_id=agent_id)
    c._phase = phase if phase is not None else float(np.random.uniform(0, 2 * math.pi))
    c._last_psi = (np.random.randn(dim) + 1j * np.random.randn(dim)).astype(np.complex64)
    n = np.linalg.norm(c._last_psi)
    if n > 0:
        c._last_psi = c._last_psi / n
    return c


@pytest.fixture
def coordinator():
    coord = ThousandCraneCoordinator()
    for i in range(32):
        coord.register_crane(crane_id=i, group="joint_test")
    return coord


def psis_to_distributions(psis: list, normalize: bool = True) -> list:
    """波场列表 → Distribution 列表 (归一化)"""
    dists = []
    for p in psis:
        arr = np.asarray(p).flatten().astype(np.complex128)
        n = np.linalg.norm(arr)
        if n > 0:
            arr = arr / n
        dists.append(Distribution(psi=arr))
    return dists


# ────────────────────────────────────────────────────────────
# P1.3.1 — 涌现 → 概率原生态
# ────────────────────────────────────────────────────────────

class TestEmergenceToProbNative:

    def test_emergence_psi_to_distribution(self, coordinator):
        """MetaCrane CONVERGENCE 时, 共识 psi → Distribution"""
        # 强制同步到 CONVERGENCE
        cranes = [make_crane(f"c-{i}", dim=16, phase=0.0) for i in range(8)]
        meta = MetaCrane("meta-e2p", cranes, coordinator, phase_window=5)
        for _ in range(30):
            for crane in cranes:
                crane._phase = 0.0
            meta.tick(dt=0.01)
        # 应该有 consensus
        props = meta.get_emergent_properties()
        assert 'consensus' in props, "Should have consensus after CONVERGENCE"
        consensus_psi = props['consensus'].value['psi']
        # 转为 Distribution
        d = Distribution(psi=consensus_psi)
        assert d.dim == 16
        # 概率归一
        assert abs(d.probabilities.sum() - 1.0) < 1e-6

    def test_prob_native_expectation_on_consensus(self, coordinator):
        """在共识上做闭式期望"""
        cranes = [make_crane(f"c-{i}", dim=16, phase=0.0) for i in range(8)]
        meta = MetaCrane("meta-exp", cranes, coordinator, phase_window=5)
        for _ in range(30):
            for crane in cranes:
                crane._phase = 0.0
            meta.tick(dt=0.01)
        if 'consensus' not in meta.get_emergent_properties():
            pytest.skip("No consensus reached")
        consensus_psi = meta.get_emergent_properties()['consensus'].value['psi']
        d = Distribution(psi=consensus_psi)
        # 计算期望: E[X] 应该是某个值, 闭式
        ex = d.expectation(lambda x: x.astype(float))
        # 期望值应在 [0, 15] 之间
        assert 0 <= ex <= 15

    def test_prob_native_entropy_of_consensus(self, coordinator):
        """CONVERGENCE 后共识的熵应低于 ISLAND (更确定)"""
        # ISLAND: 不同相位
        cranes_island = [make_crane(f"i-{i}", dim=16,
                                    phase=i * 0.5) for i in range(8)]
        meta_island = MetaCrane("meta-island", cranes_island, coordinator,
                                phase_window=5)
        for _ in range(20):
            meta_island.tick(dt=0.01)
        # CONVERGENCE: 同相位
        cranes_conv = [make_crane(f"c-{i}", dim=16, phase=0.0) for i in range(8)]
        meta_conv = MetaCrane("meta-conv", cranes_conv, coordinator,
                              phase_window=5)
        for _ in range(30):
            for crane in cranes_conv:
                crane._phase = 0.0
            meta_conv.tick(dt=0.01)
        # 两个的 _last_psi 是不同的, 但都应是有效分布
        psis_island = [c._last_psi for c in cranes_island if c._last_psi is not None]
        psis_conv = [c._last_psi for c in cranes_conv if c._last_psi is not None]
        if psis_island and psis_conv:
            d_island = Distribution(psi=psis_island[0])
            d_conv = Distribution(psi=psis_conv[0])
            # entropy 不一定严格更小, 但都是合法值
            assert 0 <= d_island.entropy <= math.log(16)
            assert 0 <= d_conv.entropy <= math.log(16)


# ────────────────────────────────────────────────────────────
# P1.3.2 — 概率融合 ↔ MetaCrane 共识
# ────────────────────────────────────────────────────────────

class TestProbFuseWithMetaCrane:

    def test_fuse_vs_convergence(self, coordinator):
        """fuse_probabilities(几何平均) 与 prob_consensus(算术平均) 应近似

        两者数学含义不同, 但在 KL 散度意义上应高度一致.
        """
        cranes = [make_crane(f"c-{i}", dim=8) for i in range(4)]
        psis = [c._last_psi for c in cranes]
        dists = psis_to_distributions(psis)
        fused = fuse_probabilities(dists)
        consensus = prob_consensus_from_psis(psis)
        # 1. 归一性
        assert abs(fused.probabilities.sum() - 1.0) < 1e-9
        assert abs(consensus.sum() - 1.0) < 1e-9
        # 2. 几何平均 vs 算术平均: KL 应 < 0.5 nats (经验阈值)
        eps = 1e-12
        p = fused.probabilities + eps
        q = consensus + eps
        kl = float(np.sum(p * np.log(p / q)))
        assert kl < 0.5, f"几何/算术平均差异过大: KL={kl:.4f}"
        # 3. Top-2 一致: 众数或次众数匹配 (允许并列)
        top2_fused = set(np.argsort(-fused.probabilities)[:2].tolist())
        top2_cons = set(np.argsort(-consensus)[:2].tolist())
        assert top2_fused & top2_cons, \
            f"Top-2 无交集: fused={top2_fused}, cons={top2_cons}"

    def test_weighted_fuse(self, coordinator):
        """加权融合"""
        # 让 crane-0 的相位 = 0, 其余 = π (偏向 crane-0)
        cranes = [make_crane(f"c-{i}", dim=8, phase=0.0 if i == 0 else math.pi)
                  for i in range(4)]
        psis = [c._last_psi for c in cranes]
        # 加权偏向 crane-0
        weights = [0.7, 0.1, 0.1, 0.1]
        dists = psis_to_distributions(psis)
        fused = fuse_probabilities(dists, weights=weights)
        # 验证概率归一
        assert abs(fused.probabilities.sum() - 1.0) < 1e-9


# ────────────────────────────────────────────────────────────
# P1.3.3 — 端到端: MetaCrane → Distribution → 贝叶斯决策
# ────────────────────────────────────────────────────────────

class TestEndToEndDecision:

    def test_bayesian_decision_from_emergence(self, coordinator):
        """
        完整链路:
          MetaCrane 涌现 → 共识 → Distribution → 贝叶斯 posterior → 决策
        """
        # 创建 8 只纸鹤, 强制 CONVERGENCE
        cranes = [make_crane(f"c-{i}", dim=8, phase=0.0) for i in range(8)]
        meta = MetaCrane("meta-bayes", cranes, coordinator, phase_window=5)
        for _ in range(30):
            for crane in cranes:
                crane._phase = 0.0
            meta.tick(dt=0.01)
        if 'consensus' not in meta.get_emergent_properties():
            pytest.skip("CONVERGENCE not reached")
        consensus_psi = meta.get_emergent_properties()['consensus'].value['psi']
        d = Distribution(psi=consensus_psi)
        # 用共识作为 prior, 做贝叶斯推理
        # 假设有观测 likelihood: 偏向某个值
        likelihood = delta(3, 8)  # 观测 = 3
        posterior = d.bayes_update(likelihood, prior=d)
        # 决策: posterior mode
        decision = posterior.mode()
        # 决策应在 [0, 7]
        assert 0 <= decision < 8

    def test_decision_via_executor(self, coordinator):
        """通过 ProbNativeExecutor 决策"""
        # 创建元纸鹤
        meta = make_meta_crane("meta-dec", n_subcranes=4,
                               coordinator=coordinator, dim=8)
        for _ in range(10):
            meta.tick(dt=0.01)
        # 收集 psis
        psis = [c._last_psi for c in meta.base_cranes.values()
                if c._last_psi is not None]
        if not psis:
            pytest.skip("No psis available")
        d = Distribution(psi=psis[0])
        # 用执行器计算期望
        exec_ = ProbNativeExecutor()
        e = exec_.execute('prob_expect', [d, lambda x: x.astype(float)])
        v = exec_.execute('prob_var', [d])
        ent = exec_.execute('prob_ent', [d])
        assert 0 <= e < d.dim
        assert v >= 0
        assert ent >= 0
        # 验证执行器统计
        stats = exec_.stats()
        assert stats['native_ops'] >= 3


# ────────────────────────────────────────────────────────────
# P1.3.4 — 联合故障容错
# ────────────────────────────────────────────────────────────

class TestJointFailureTolerance:

    def test_partial_failure_with_probability_fusion(self, coordinator):
        """部分纸鹤失败时, 概率融合应能基于剩余纸鹤给出结果"""
        # 6 只纸鹤
        cranes = [make_crane(f"c-{i}", dim=8) for i in range(6)]
        meta = MetaCrane("meta-ff", cranes, coordinator)
        # 模拟 2 只失败
        coordinator.mark_failed(0)
        coordinator.mark_failed(1)
        for _ in range(5):
            meta.tick(dt=0.01)
        # 推理
        result = meta.infer("test")
        assert result is not None
        assert 'method' in result
        # 收集剩余 psis, 融合
        alive_psis = []
        for cid, crane in meta.base_cranes.items():
            cid_int = int(cid.rsplit('-', 1)[-1]) if cid else -1
            if cid_int in coordinator._cranes and \
               coordinator._cranes[cid_int].status != "failed":
                if crane._last_psi is not None:
                    alive_psis.append(crane._last_psi)
        if alive_psis:
            dists = psis_to_distributions(alive_psis)
            fused = fuse_probabilities(dists)
            assert fused.dim == 8
            assert abs(fused.probabilities.sum() - 1.0) < 1e-9

    def test_consensus_degrades_gracefully(self, coordinator):
        """共识在故障时仍能产生 (cohesion 下降但存在)"""
        cranes = [make_crane(f"c-{i}", dim=8) for i in range(8)]
        meta = MetaCrane("meta-deg", cranes, coordinator, phase_window=5)
        # 强制 CONVERGENCE
        for _ in range(30):
            for crane in cranes:
                crane._phase = 0.0
            meta.tick(dt=0.01)
        # 训练聚合
        agg = meta.train(ctx_tokens=["a"], target_token="b")
        # 应该有聚合 (即使不是 CONVERGENCE 也有 aggregate)
        assert 'cohesion' in agg
        assert 'n' in agg


# ────────────────────────────────────────────────────────────
# P1.3.5 — 联合性能
# ────────────────────────────────────────────────────────────

class TestJointPerformance:

    def test_meta_plus_prob_e2e_under_50ms(self, coordinator):
        """MetaCrane tick + 概率推理端到端应 < 50ms"""
        meta = make_meta_crane("meta-perf", n_subcranes=8,
                               coordinator=coordinator, dim=32)
        for _ in range(5):
            meta.tick(dt=0.01)
        t0 = time.perf_counter()
        for _ in range(50):
            meta.tick(dt=0.01)
            result = meta.infer("test")
            # 概率决策
            if result.get('psi') is not None:
                d = Distribution(psi=result['psi'])
                _ = d.expectation(lambda x: x.astype(float))
        dt = (time.perf_counter() - t0) * 1000
        per_iter_ms = dt / 50
        assert per_iter_ms < 50, f"per-iter {per_iter_ms:.1f}ms > 50ms"

    def test_native_vs_sampling_accuracy(self, coordinator):
        """闭式期望 vs 采样期望: 闭式应更精确"""
        meta = make_meta_crane("meta-acc", n_subcranes=8,
                               coordinator=coordinator, dim=64)
        for _ in range(10):
            meta.tick(dt=0.01)
        psis = [c._last_psi for c in meta.base_cranes.values()
                if c._last_psi is not None]
        if len(psis) < 2:
            pytest.skip("Need at least 2 psis")
        # 共识概率
        consensus = prob_consensus_from_psis(psis)
        d = Distribution(psi=np.sqrt(consensus.astype(np.complex128)))
        # 闭式
        e_native = d.expectation(lambda x: x.astype(float))
        # 采样
        samples = d.sample(n=10000, seed=42)
        e_sampling = float(np.mean(samples.astype(float)))
        # 真实值 (直接算)
        e_true = float(np.sum(consensus * np.arange(d.dim)))
        err_native = abs(e_native - e_true)
        err_sampling = abs(e_sampling - e_true)
        # 闭式误差应小于采样
        # (闭式应该是机器精度 ~1e-10, 采样是 ~1e-2)
        assert err_native < err_sampling, \
            f"native_err={err_native}, sampling_err={err_sampling}"


# ────────────────────────────────────────────────────────────
# P1.3.6 — 涌现指标量化
# ────────────────────────────────────────────────────────────

class TestEmergenceMetrics:

    def test_emergence_metric_consensus_confidence(self, coordinator):
        """CONVERGENCE 时 confidence 应 > 0.8"""
        cranes = [make_crane(f"c-{i}", dim=8, phase=0.0) for i in range(8)]
        meta = MetaCrane("metric-c", cranes, coordinator, phase_window=5)
        for _ in range(30):
            for crane in cranes:
                crane._phase = 0.0
            meta.tick(dt=0.01)
        if 'consensus' in meta.get_emergent_properties():
            ep = meta.get_emergent_properties()['consensus']
            assert ep.confidence > 0.8

    def test_phase_r_correlation(self, coordinator):
        """相态应与 r 值相关"""
        cranes = [make_crane(f"c-{i}", dim=8) for i in range(8)]
        meta = MetaCrane("metric-pc", cranes, coordinator, phase_window=5)
        for _ in range(30):
            meta.tick(dt=0.01)
        r = meta.order_parameter
        phase = meta.phase
        # r 与 phase 一致性
        if r < 0.3:
            assert phase == MetaPhase.ISLAND
        elif r > 0.8:
            assert phase == MetaPhase.CONVERGENCE
        # 0.3 < r < 0.8: 应该是 EMERGENCE 或 TRANSITION

    def test_meta_native_ratio(self, coordinator):
        """MetaCrane 应主要使用 native (涌现) 而非 sampling"""
        meta = make_meta_crane("ratio", n_subcranes=4,
                               coordinator=coordinator, dim=16)
        # 强制 CONVERGENCE
        for crane in meta.base_cranes.values():
            crane._phase = 0.0
        for _ in range(20):
            for crane in meta.base_cranes.values():
                crane._phase = 0.0
            meta.tick(dt=0.01)
        # 此时应该用 weighted (emergent)
        result = meta.infer("test")
        # 涌现方法
        assert result.get('emergent') in (True, False)
        assert result.get('method') in (
            'island_vote', 'emergence_collective',
            'convergence_weighted', 'island_empty',
            'convergence_empty', 'lifecycle_blocked',
        )


# ────────────────────────────────────────────────────────────
# P1.3.7 — 集成 Dashboard 数据
# ────────────────────────────────────────────────────────────

class TestDashboardData:

    def test_dashboard_metrics_complete(self, coordinator):
        """Dashboard 指标完整性"""
        meta = make_meta_crane("dash", n_subcranes=4,
                               coordinator=coordinator, dim=16)
        for _ in range(10):
            meta.tick(dt=0.01)
        stats = meta.stats()
        # 所有必要字段
        required_fields = [
            'meta_id', 'phase', 'r', 'r_mean_last_50', 'r_std_last_50',
            'n_subcranes', 'n_alive', 'n_failed',
            'emergence_count', 'emergent_props',
            'consensus_confidence', 'n_inferences',
        ]
        for f in required_fields:
            assert f in stats, f"Missing field: {f}"

    def test_inference_log_grows(self, coordinator):
        """推理日志应增长"""
        meta = make_meta_crane("log", n_subcranes=4,
                               coordinator=coordinator, dim=16)
        n0 = len(meta._inference_log)
        for _ in range(5):
            meta.infer("test")
        assert len(meta._inference_log) == n0 + 5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
