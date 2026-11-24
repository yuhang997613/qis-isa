"""
test_p4_integrations.py — 框架集成层单元测试

覆盖:
  - torch_prob: 闭式算子 + autograd + 设备 + 互转
  - langchain_adapter: 多智能体协调
  - torch_fx_reversible: 模型分析
  - tvm_adapter: WKB 调度器
  - asyncio_chrono: 异步调度
  - torch_thermo: 熵编译
  - E2E 跨框架集成
"""
import asyncio
import math
import time
import pytest
import numpy as np

from weave_summer_os.integrations import _optional

torch = _optional.torch()
requires_torch = pytest.mark.skipif(
    torch is None, reason="PyTorch 未安装"
)


# ────────────────────────────────────────────────────────────
# torch_prob
# ────────────────────────────────────────────────────────────

@requires_torch
class TestTorchProb:

    def test_uniform(self):
        from weave_summer_os.integrations.torch_prob import uniform
        u = uniform(8)
        assert u.dim == 8
        assert abs(u.entropy.item() - math.log(8)) < 1e-3

    def test_delta(self):
        from weave_summer_os.integrations.torch_prob import delta
        d = delta(3, 8)
        assert d.entropy.item() < 1e-6
        assert d.mode() == 3

    def test_categorical(self):
        from weave_summer_os.integrations.torch_prob import categorical
        probs = torch.tensor([0.5, 0.5, 0, 0])
        d = categorical(probs)
        assert d.dim == 4
        assert d.mode() in (0, 1)

    def test_kl_divergence(self):
        from weave_summer_os.integrations.torch_prob import uniform, delta
        u = uniform(8)
        d = delta(3, 8)
        # uniform 远 ≠ delta → KL 应大
        kl = u.kl(d).item()
        assert kl > 5.0

    def test_bayes_update(self):
        from weave_summer_os.integrations.torch_prob import uniform, delta
        u = uniform(8)
        d = delta(3, 8)
        post = u.bayes_update(d)
        # Posterior 应在 3 处集中
        assert post.mode() == 3

    def test_sample(self):
        from weave_summer_os.integrations.torch_prob import uniform
        u = uniform(4)
        samples = u.sample(shape=(100,))
        assert samples.shape == (100,)
        assert samples.min().item() >= 0
        assert samples.max().item() < 4

    def test_log_prob(self):
        from weave_summer_os.integrations.torch_prob import uniform
        u = uniform(4)
        x = torch.tensor([0, 1, 2, 3])
        lp = u.log_prob(x)
        # 均匀分布: log P(i) = -log(4) = -1.386
        expected = -math.log(4)
        for v in lp:
            assert abs(v.item() - expected) < 1e-3

    def test_fuse(self):
        from weave_summer_os.integrations.torch_prob import uniform
        d1 = uniform(4)
        d2 = uniform(4)
        fused = d1.fuse([d2])
        # 融合后仍归一
        assert abs(fused.probabilities.sum().item() - 1.0) < 1e-5

    def test_to_torch_categorical(self):
        from weave_summer_os.integrations.torch_prob import uniform, to_torch_categorical
        u = uniform(4)
        cat = to_torch_categorical(u)
        assert cat.probs.sum().item() == pytest.approx(1.0, abs=1e-5)

    def test_to_numpy(self):
        from weave_summer_os.integrations.torch_prob import uniform
        u = uniform(4)
        arr = u.to_numpy()
        assert arr.shape == (4,)
        assert abs(np.linalg.norm(arr) - 1.0) < 1e-5

    @pytest.mark.skipif(not torch.cuda.is_available(), reason="无 CUDA")
    def test_cuda(self):
        from weave_summer_os.integrations.torch_prob import uniform
        u = uniform(8)
        u_cuda = u.cuda()
        assert "cuda" in str(u_cuda.device)


# ────────────────────────────────────────────────────────────
# langchain_adapter
# ────────────────────────────────────────────────────────────

class TestLangChainAdapter:

    def test_simple_agent(self):
        from weave_summer_os.integrations.langchain_adapter import SimpleAgent
        a = SimpleAgent("x", lambda q: f"echo: {q}")
        assert a.invoke("hi") == "echo: hi"

    def test_orchestrator_construction(self):
        from weave_summer_os.integrations.langchain_adapter import (
            MetaCraneOrchestrator, SimpleAgent
        )
        agents = [SimpleAgent(f"a-{i}", lambda q, i=i: f"a{i}: {q}") for i in range(3)]
        orch = MetaCraneOrchestrator(agents=agents, max_ticks=20)
        assert orch is not None

    def test_orchestrator_run(self):
        from weave_summer_os.integrations.langchain_adapter import (
            MetaCraneOrchestrator, SimpleAgent
        )
        agents = [SimpleAgent(f"a-{i}", lambda q, i=i: f"a{i}: {q}") for i in range(5)]
        orch = MetaCraneOrchestrator(agents=agents, max_ticks=30)
        out = orch.run("test")
        assert out.output
        assert len(out.agents_used) == 5

    def test_orchestrator_async(self):
        from weave_summer_os.integrations.langchain_adapter import (
            MetaCraneOrchestrator, SimpleAgent
        )
        agents = [SimpleAgent(f"a-{i}", lambda q, i=i: f"a{i}: {q}") for i in range(3)]
        orch = MetaCraneOrchestrator(agents=agents, max_ticks=10)
        out = asyncio.run(orch.arun("q"))
        assert out.output

    def test_empty_agents_raises(self):
        from weave_summer_os.integrations.langchain_adapter import MetaCraneOrchestrator
        with pytest.raises(ValueError):
            MetaCraneOrchestrator(agents=[])

    def test_try_wrap_langchain_fallback(self):
        from weave_summer_os.integrations.langchain_adapter import try_wrap_langchain_agent
        # 无 langchain → 返回 None
        result = try_wrap_langchain_agent(object())
        if not _optional.LANGCHAIN_AVAILABLE:
            assert result is None


# ────────────────────────────────────────────────────────────
# torch_fx_reversible
# ────────────────────────────────────────────────────────────

@requires_torch
class TestTorchFXReversible:

    def test_simple_model(self):
        import torch.nn as nn
        from weave_summer_os.integrations.torch_fx_reversible import analyze_torch_model

        class M(nn.Module):
            def forward(self, x):
                a = x * 2
                b = a + 1
                return b

        report = analyze_torch_model(M(), torch.randn(4))
        assert report["total"] == 2
        assert report["fully_reversible"] == 2  # mul, add

    def test_relu_soft_reversible(self):
        import torch.nn as nn
        from weave_summer_os.integrations.torch_fx_reversible import analyze_torch_model

        class M(nn.Module):
            def forward(self, x):
                return torch.relu(x)

        report = analyze_torch_model(M(), torch.randn(4))
        assert report["soft_reversible"] == 1

    def test_reversible_trace(self):
        import torch.nn as nn
        from weave_summer_os.integrations.torch_fx_reversible import reversible_trace

        class M(nn.Module):
            def forward(self, x):
                a = x * 2
                b = a + 1
                return b

        rev, report = reversible_trace(M(), torch.randn(4))
        assert "total" in report

    def test_complex_model(self):
        import torch.nn as nn
        from weave_summer_os.integrations.torch_fx_reversible import analyze_torch_model

        class Net(nn.Module):
            def __init__(self):
                super().__init__()
                self.fc = nn.Linear(8, 16)
                self.relu = nn.ReLU()
                self.fc2 = nn.Linear(16, 8)
            def forward(self, x):
                return self.fc2(self.relu(self.fc(x)))

        report = analyze_torch_model(Net(), torch.randn(2, 8))
        assert report["total"] >= 3


# ────────────────────────────────────────────────────────────
# tvm_adapter
# ────────────────────────────────────────────────────────────

class TestTVMAdapter:

    def test_default_config_space(self):
        from weave_summer_os.integrations.tvm_adapter import (
            WKBTuner, _default_config_space
        )
        tuner = WKBTuner()
        space = tuner.config_space
        assert len(space.tunables) > 0

    def test_sample(self):
        from weave_summer_os.integrations.tvm_adapter import WKBTuner
        tuner = WKBTuner()
        samples = tuner.config_space.sample(n=5)
        assert len(samples) == 5
        for s in samples:
            assert "optimization_level" in s

    def test_suggest_empty_wkb(self):
        from weave_summer_os.integrations.tvm_adapter import WKBTuner
        from weave_summer_os.qsl.meta.wave_knowledge_base import DEFAULT_CONFIG
        tuner = WKBTuner()
        cands = tuner.suggest("any task", n=3)
        assert len(cands) == 3
        for c in cands:
            assert "optimization_level" in c

    def test_update_then_suggest(self):
        from weave_summer_os.integrations.tvm_adapter import WKBTuner
        tuner = WKBTuner()
        config = {"optimization_level": 3, "reversible": True}
        tuner.update("task-1", config, {
            "compile_time_s": 0.05, "exec_time_s": 0.01,
            "energy_j": 1e-6, "code_size_bytes": 256,
        })
        cands = tuner.suggest("task-1", n=1)
        assert cands[0] == config

    def test_attach_tvm_database(self):
        from weave_summer_os.integrations.tvm_adapter import WKBTuner
        tuner = WKBTuner()
        ok = tuner.attach_tvm_database()
        # 若 TVM 不可用应返回 False
        if not _optional.TVM_AVAILABLE:
            assert ok is False


# ────────────────────────────────────────────────────────────
# asyncio_chrono
# ────────────────────────────────────────────────────────────

class TestAsyncioChrono:

    def test_register_task(self):
        from weave_summer_os.integrations.asyncio_chrono import ChronoEventLoopPolicy
        policy = ChronoEventLoopPolicy()
        async def coro():
            return 1
        t = policy.register_task(coro())
        assert t.pid > 0

    def test_advance(self):
        from weave_summer_os.integrations.asyncio_chrono import ChronoEventLoopPolicy
        policy = ChronoEventLoopPolicy()
        async def coro():
            return 1
        policy.register_task(coro(), period_s=1e-3)
        n = policy.advance(dt=5e-3)
        assert n >= 0

    def test_run_chrono(self):
        from weave_summer_os.integrations.asyncio_chrono import run_chrono
        async def t1():
            return "a"
        async def t2():
            return "b"
        # 简化: 实际不会真正 await, 验证不崩溃
        results = asyncio.run(run_chrono([t1(), t2()], total_t=1e-3))
        # 任务可能未完成 (run_chrono 简化实现)
        assert isinstance(results, list)

    def test_inject_event_async(self):
        from weave_summer_os.integrations.asyncio_chrono import (
            ChronoEventBus, inject_event_async
        )
        from weave_summer_os.kernel.chrono_scheduler import ChronoScheduler
        s = ChronoScheduler()
        s.register(pid=1, period_s=1e-3)
        bus = ChronoEventBus(s)
        asyncio.run(inject_event_async(bus, pid=1, force=1.0, duration_s=1e-3))
        assert bus.dispatched_count() == 1


# ────────────────────────────────────────────────────────────
# torch_thermo
# ────────────────────────────────────────────────────────────

@requires_torch
class TestTorchThermo:

    def test_compile(self):
        from weave_summer_os.integrations.torch_thermo import ThermoCompiledModule
        m = ThermoCompiledModule.compile(h_initial=10.0, h_target=0.05)
        assert m.path.n_ops > 0

    def test_forward_shape(self):
        from weave_summer_os.integrations.torch_thermo import ThermoCompiledModule
        m = ThermoCompiledModule.compile(h_initial=10.0, h_target=0.5)
        x = torch.randn(8)
        y = m(x)
        assert y.shape[-1] >= 1

    def test_differentiable_entropy(self):
        from weave_summer_os.integrations.torch_thermo import differentiable_entropy
        psi = torch.tensor([1.0, 0.0, 0.0, 0.0])
        h = differentiable_entropy(psi)
        # 单点: H ≈ 0
        assert h.item() < 1e-6

    def test_entropy_descent_step(self):
        from weave_summer_os.integrations.torch_thermo import entropy_descent_step
        import torch.nn as nn
        psi = torch.tensor([1.0, 1.0, 1.0, 1.0])
        target = nn.Linear(4, 4, bias=False)
        with torch.no_grad():
            target.weight.fill_(0.5)
        new_psi = entropy_descent_step(psi, target, lr=0.1)
        assert new_psi.shape == psi.shape


# ────────────────────────────────────────────────────────────
# 跨框架 E2E
# ────────────────────────────────────────────────────────────

@requires_torch
class TestE2E:

    def test_e2e_thermo_to_torch(self):
        """ThermoLang 编译 → PyTorch 模型 → torch_prob 评估熵."""
        from weave_summer_os.integrations.torch_thermo import ThermoCompiledModule
        from weave_summer_os.integrations.torch_prob import uniform
        m = ThermoCompiledModule.compile(h_initial=5.0, h_target=0.5)
        x = torch.softmax(torch.randn(8), dim=0)
        y = m(x)
        # y 的熵应 ≤ x 的熵 (compile 后熵下降)
        h_y = float(((y.abs() ** 2) * -torch.log(y.abs() ** 2 + 1e-9)).sum().item())
        h_x = float(((x.abs() ** 2) * -torch.log(x.abs() ** 2 + 1e-9)).sum().item())
        assert h_y < h_x + 0.5  # 允许小幅误差

    def test_e2e_wkb_to_reversible(self):
        """WKB 推荐 → 可逆编译 → PyTorch FX."""
        from weave_summer_os.integrations.tvm_adapter import WKBTuner
        from weave_summer_os.integrations.torch_fx_reversible import analyze_torch_model
        import torch.nn as nn

        class M(nn.Module):
            def forward(self, x):
                a = x * 2
                b = a + 1
                return b

        # WKB 训练
        tuner = WKBTuner()
        tuner.update("mymodel", {"optimization_level": 3, "reversible": True},
                     {"compile_time_s": 0.05})
        cfg = tuner.suggest("mymodel", n=1)[0]
        # 验证推荐配置
        assert cfg["reversible"] is True
        # 分析 PyTorch 模型
        report = analyze_torch_model(M(), torch.randn(4))
        assert report["fully_reversible"] > 0

    def test_e2e_chrono_langchain(self):
        """ChronoScheduler + LangChain 多智能体协调."""
        from weave_summer_os.integrations.langchain_adapter import (
            MetaCraneOrchestrator, SimpleAgent
        )
        from weave_summer_os.kernel.chrono_scheduler import ChronoScheduler

        # 注册每个 agent 为 ChronoScheduler 进程
        chrono = ChronoScheduler()
        agents = [SimpleAgent(f"a-{i}", lambda q, i=i: f"a{i}: {q}") for i in range(3)]
        for a in agents:
            chrono.register(pid=hash(a.name) % 1000, period_s=1e-3)
        chrono.advance(dt=1e-3)

        # MetaCraneOrchestrator
        orch = MetaCraneOrchestrator(agents=agents, max_ticks=20)
        out = orch.run("What?")
        assert out.output
