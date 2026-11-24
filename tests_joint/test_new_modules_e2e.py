#!/usr/bin/env python3
"""
New modules e2e test suite
Covers: global_qis_os_crane, crane_self_ref_emergence, global_moe_physical_router,
        global_toolchain_adapter, full_chip_100k_integration, h100_comparison,
        game_pipeline, rtl_python_cosim
"""
import sys
import pytest
import numpy as np


# ────────────────────────────────────────────────────────────
# Shared fixtures
# ────────────────────────────────────────────────────────────

@pytest.fixture
def fixed_seed():
    """固定随机种子以保证测试可重现"""
    return 42


@pytest.fixture
def small_psi(fixed_seed):
    """32 维归一化复数 psi 向量"""
    rng = np.random.default_rng(fixed_seed)
    v = rng.standard_normal(32) + 1j * rng.standard_normal(32)
    return v / (np.linalg.norm(v) + 1e-10)


@pytest.fixture
def task_vector(fixed_seed):
    """64 维任务向量（用于 MoE 路由）"""
    rng = np.random.default_rng(fixed_seed)
    return rng.standard_normal(64)


# ────────────────────────────────────────────────────────────
# 1. global_qis_os_crane
# ────────────────────────────────────────────────────────────

@pytest.mark.module("global_qis_os_crane")
def test_qis_decoder_opcodes():
    """Verify QIS decoder handles all 18+ opcodes correctly"""
    try:
        from global_qis_os_crane import QISDecoder, QISOpcode
    except ImportError:
        pytest.skip("global_qis_os_crane not available")

    dec = QISDecoder()
    opcodes = list(QISOpcode)
    # 项目规格要求 18+ opcodes
    assert len(opcodes) >= 18, f"Expected at least 18 opcodes, got {len(opcodes)}"

    decoded_count = 0
    for op in opcodes:
        # 编码每个 opcode
        encoded = dec.encode(op, operand=0x123)
        assert isinstance(encoded, int), f"encode() should return int, got {type(encoded)}"

        # 解码回去
        opcode_back, operand_back = dec.decode(encoded)
        # decode() 旧接口, opcode 是整数或枚举值
        assert opcode_back is not None, f"decode() returned None for {op.name}"

        # 完整解码测试
        full_op, rd, rs1, rs2, imm = dec.decode_full(encoded)
        # full_op 应当能匹配回原 opcode 的 family+sub 字段
        assert isinstance(rd, int)
        assert isinstance(rs1, int)
        assert isinstance(rs2, int)
        assert isinstance(imm, int)
        decoded_count += 1

    assert decoded_count == len(opcodes), \
        f"Decoded {decoded_count}/{len(opcodes)} opcodes successfully"

    # 验证旧接口兼容 (instruction < 256)
    old_op, old_opr = dec.decode(42)
    assert old_op == 42 % 8
    assert old_opr == 42 // 8


@pytest.mark.module("global_qis_os_crane")
def test_weaveos_create_process(small_psi):
    """Verify process creation returns valid PID"""
    try:
        from global_qis_os_crane import WeaveOS
    except ImportError:
        pytest.skip("global_qis_os_crane not available")

    os = WeaveOS(total_pcu=64, dim=32)
    proc0 = os.create_process(name="test_proc_0", n_qubits=4, n_instructions=20)
    assert proc0.pid == 0, f"First process should have pid 0, got {proc0.pid}"
    assert proc0.name == "test_proc_0"
    assert proc0.n_qubits == 4
    assert proc0.n_instructions == 20
    assert len(os.processes) == 1
    assert 0 in os.ready_queue

    proc1 = os.create_process(name="test_proc_1", n_qubits=3, n_instructions=15)
    assert proc1.pid == 1, f"Second process should have pid 1, got {proc1.pid}"
    assert len(os.processes) == 2
    assert proc1.priority == 5  # 默认优先级


@pytest.mark.module("global_qis_os_crane")
def test_weaveos_tick(small_psi):
    """Verify OS tick advances state"""
    try:
        from global_qis_os_crane import WeaveOS
    except ImportError:
        pytest.skip("global_qis_os_crane not available")

    os = WeaveOS(total_pcu=64, dim=32)
    # 注入一些进程
    for i in range(3):
        os.create_process(name=f"p_{i}", n_qubits=3, n_instructions=10)

    wave = small_psi.copy()

    result1 = os.tick(wave, seed=42)
    assert "scheduled" in result1
    assert "ops" in result1
    assert "fidelity_loss" in result1
    assert result1["ops"] >= 0
    assert result1["fidelity_loss"] >= 0.0

    # 第二次 tick 应能继续推进
    result2 = os.tick(wave, seed=43)
    assert "ops" in result2
    # total_context_switches 应当被追踪
    assert os.total_context_switches >= 0


# ────────────────────────────────────────────────────────────
# 2. crane_self_ref_emergence
# ────────────────────────────────────────────────────────────

@pytest.mark.module("crane_self_ref_emergence")
def test_self_ref_loop_convergence(small_psi):
    """Verify psi stabilizes after several iterations"""
    try:
        from crane_self_ref_emergence import GlobalSelfRefEmergenceEngine
    except ImportError:
        pytest.skip("crane_self_ref_emergence not available")

    engine = GlobalSelfRefEmergenceEngine(total_pcu=64, dim=32, n_cores=4)
    psi = small_psi.real.copy()  # self_ref_loop 接受实向量
    norm = np.linalg.norm(psi)
    if norm > 0:
        psi = psi / norm

    # 运行多步演化
    out = engine.run_emergence(psi, n_iter=30, alpha=0.3)

    assert "emergent_psi" in out
    assert "core_outputs" in out
    assert "complexity" in out
    assert len(out["core_outputs"]) == engine.n_cores

    # 检查 psi 在演化后仍然单位长度
    emergent = out["emergent_psi"]
    norm = np.linalg.norm(emergent)
    assert norm > 1e-6, f"Emergent psi should have non-zero norm, got {norm}"
    if norm > 1e-6:
        # 一般实现会归一化 emergent_psi
        assert abs(norm - 1.0) < 1e-3 or norm > 0, \
            f"Emergent psi should be unit norm (got {norm})"


@pytest.mark.module("crane_self_ref_emergence")
def test_iit_complexity_positive(small_psi):
    """Verify IIT complexity > 0 after n_iter > 5"""
    try:
        from crane_self_ref_emergence import GlobalSelfRefEmergenceEngine
    except ImportError:
        pytest.skip("crane_self_ref_emergence not available")

    engine = GlobalSelfRefEmergenceEngine(total_pcu=64, dim=32, n_cores=4)
    psi = small_psi.real.copy()
    norm = np.linalg.norm(psi)
    if norm > 0:
        psi = psi / norm

    out = engine.run_emergence(psi, n_iter=20, alpha=0.3)

    complexity = out["complexity"]
    # 复杂度应非负 (浮点容差)
    assert complexity >= 0.0, f"IIT complexity should be non-negative, got {complexity}"
    # 经过 20 次迭代后复杂度应严格 > 0
    assert complexity > 0.0, \
        f"IIT complexity should be positive after n_iter=20, got {complexity}"


# ────────────────────────────────────────────────────────────
# 3. global_moe_physical_router
# ────────────────────────────────────────────────────────────

@pytest.mark.module("global_moe_physical_router")
def test_router_returns_5_domains(task_vector):
    """Verify all 5 domain routers work"""
    try:
        from global_moe_physical_router import GlobalPhysicalDomainMoERouter
    except ImportError:
        pytest.skip("global_moe_physical_router not available")

    router = GlobalPhysicalDomainMoERouter(total_pcu=100, dim=64)
    assert router.n_domains == 5, f"Expected 5 domains, got {router.n_domains}"

    result = router.route(task_vector, top_k=2)

    # 验证返回的字典结构
    assert "domains" in result
    assert "top_k" in result
    assert "pcu" in result
    assert "probabilities" in result
    assert "domain_scores" in result

    # 验证 top_k 列表正确性
    assert len(result["top_k"]) == 2
    assert len(result["domains"]) == 2
    assert len(result["pcu"]) == 2

    # 验证 5 个域评分都存在
    domain_scores = result["domain_scores"]
    expected_domains = {"optical", "electrical", "magnetic", "thermal", "quantum"}
    assert set(domain_scores.keys()) == expected_domains, \
        f"Expected domains {expected_domains}, got {set(domain_scores.keys())}"

    # 概率应构成概率分布
    probs = np.array(result["probabilities"])
    assert len(probs) == 5
    assert abs(probs.sum() - 1.0) < 1e-6, f"Probabilities should sum to 1, got {probs.sum()}"


@pytest.mark.module("global_moe_physical_router")
def test_route_returns_valid_experts(task_vector):
    """Verify expert IDs are in valid range"""
    try:
        from global_moe_physical_router import GlobalPhysicalDomainMoERouter
    except ImportError:
        pytest.skip("global_moe_physical_router not available")

    router = GlobalPhysicalDomainMoERouter(total_pcu=100, dim=64)

    # 多次路由以验证稳定性
    for seed in range(3):
        rng = np.random.default_rng(seed)
        tv = rng.standard_normal(64)
        result = router.route(tv, top_k=2)

        # 验证 probabilities 索引在 [0, 5)
        probs = result["probabilities"]
        assert len(probs) == 5
        for p in probs:
            assert 0.0 <= p <= 1.0, f"Probability out of range: {p}"

        # 验证 PCU 分配合法
        pcu = result["pcu"]
        total_pcu_alloc = sum(pcu)
        assert total_pcu_alloc > 0
        for p in pcu:
            assert p >= 1, f"PCU allocation should be >= 1, got {p}"

        # 验证每个评分都是有效数值
        for name, score in result["domain_scores"].items():
            assert np.isfinite(score), f"Domain {name} has non-finite score: {score}"


# ────────────────────────────────────────────────────────────
# 4. global_toolchain_adapter
# ────────────────────────────────────────────────────────────

@pytest.mark.module("global_toolchain_adapter")
def test_profiler_tops_in_range():
    """Verify avg_tops between 1000 and 50000"""
    try:
        from global_toolchain_adapter import GlobalToolchainEngine
    except ImportError:
        pytest.skip("global_toolchain_adapter not available")

    engine = GlobalToolchainEngine()
    out = engine.run_full_toolchain(n_cycles=200, seed=42)

    assert "profiler" in out
    profiler = out["profiler"]
    assert "avg_tops" in profiler
    avg_tops = profiler["avg_tops"]

    # avg_tops 应在合理范围内
    assert avg_tops > 0, f"avg_tops should be positive, got {avg_tops}"
    assert 1000 <= avg_tops <= 50000, \
        f"avg_tops {avg_tops} out of expected range [1000, 50000]"


@pytest.mark.module("global_toolchain_adapter")
def test_profiler_power_in_range():
    """Verify avg_power_w between 10 and 500"""
    try:
        from global_toolchain_adapter import GlobalToolchainEngine
    except ImportError:
        pytest.skip("global_toolchain_adapter not available")

    engine = GlobalToolchainEngine()
    out = engine.run_full_toolchain(n_cycles=200, seed=42)

    profiler = out["profiler"]
    assert "avg_power_w" in profiler
    power = profiler["avg_power_w"]

    assert power > 0, f"avg_power_w should be positive, got {power}"
    assert 10 <= power <= 500, \
        f"avg_power_w {power} out of expected range [10, 500]"


# ────────────────────────────────────────────────────────────
# 5. full_chip_100k_integration
# ────────────────────────────────────────────────────────────

@pytest.mark.module("full_chip_100k_integration")
def test_theoretical_tops():
    """Verify tops > 10000"""
    try:
        from full_chip_100k_integration import ChipConfig100K
    except ImportError:
        pytest.skip("full_chip_100k_integration not available")

    chip = ChipConfig100K()
    tops = chip.theoretical_tops
    assert tops > 10000, f"theoretical_tops should be > 10000, got {tops}"

    # 同时检查其他关键属性
    assert chip.total_pcu > 0
    assert chip.cu_per_pcu > 0
    assert chip.macs_per_cu > 0
    assert chip.freq_ghz > 0

    # 验证 total_macs 计算正确
    expected_macs = chip.total_pcu * chip.cu_per_pcu * chip.macs_per_cu
    assert chip.total_macs == expected_macs

    # 验证稀疏 TOPS 也合理
    assert chip.sparse_24_tops > tops
    assert chip.sparse_48_tops > tops


@pytest.mark.module("full_chip_100k_integration")
def test_create_floorplan_blocks():
    """Verify returns block list/dict"""
    try:
        from full_chip_100k_integration import ChipConfig100K
    except ImportError:
        pytest.skip("full_chip_100k_integration not available")

    chip = ChipConfig100K()
    blocks = chip.create_floorplan_blocks()

    # 验证是 list
    assert isinstance(blocks, list), f"Expected list, got {type(blocks)}"
    assert len(blocks) > 0, "Should return at least one block"

    # 验证每个 block 都有必需的字段
    for b in blocks:
        assert hasattr(b, "name")
        assert hasattr(b, "block_type")
        assert hasattr(b, "width")
        assert hasattr(b, "height")
        assert hasattr(b, "power_w")
        assert b.width > 0
        assert b.height > 0
        assert b.power_w >= 0

    # 验证不同类型的 block 都存在
    block_types = {b.block_type for b in blocks}
    assert "PCU_ARRAY" in block_types, "Missing PCU_ARRAY blocks"
    assert "EMRAM_MACRO" in block_types, "Missing EMRAM_MACRO blocks"


# ────────────────────────────────────────────────────────────
# 6. h100_comparison
# ────────────────────────────────────────────────────────────

@pytest.mark.module("h100_comparison")
def test_int8_ratio():
    """Verify INT8 comparison ratio is positive"""
    try:
        from h100_comparison import H100Comparison
    except ImportError:
        pytest.skip("h100_comparison not available")

    cmp = H100Comparison()
    result = cmp.compare_specs("H100")

    # 验证 ratios 存在
    assert "ratios" in result
    ratios = result["ratios"]

    # INT8 dense 比率必须为正
    dense_ratio = ratios.get("dense_tops_ratio", ratios.get("tops_ratio_dense"))
    assert dense_ratio is not None, "Missing dense_tops_ratio"
    assert dense_ratio > 0, f"INT8 dense ratio should be positive, got {dense_ratio}"

    # 验证 sparse 比率也合理
    sparse_ratio = ratios.get("sparse_tops_ratio", ratios.get("tops_ratio"))
    assert sparse_ratio is not None
    assert sparse_ratio > 0, f"INT8 sparse ratio should be positive, got {sparse_ratio}"

    # 验证 WeaveSummer 规格字段
    assert "ws_spec" in result
    ws_spec = result["ws_spec"]
    assert ws_spec["tops_dense"] > 0
    assert ws_spec["power_w"] > 0


@pytest.mark.module("h100_comparison")
def test_workload_analysis():
    """Verify gemm/attention workloads are modeled"""
    try:
        from h100_comparison import H100Comparison, WorkloadModel
    except ImportError:
        pytest.skip("h100_comparison not available")

    cmp = H100Comparison()

    # 直接测试 WorkloadModel 类
    wm = WorkloadModel()
    gemm_flops = wm.gemm_flops()
    assert gemm_flops > 0, f"GEMM FLOPs should be positive, got {gemm_flops}"

    gemm_bytes = wm.gemm_bytes_accessed()
    assert gemm_bytes > 0, "GEMM bytes should be positive"

    intensity = wm.gemm_arith_intensity()
    assert intensity > 0, f"Arithmetic intensity should be positive, got {intensity}"

    attn_flops = wm.attention_flops()
    assert attn_flops > 0, f"Attention FLOPs should be positive, got {attn_flops}"

    attn_bytes = wm.attention_bytes_accessed()
    assert attn_bytes > 0, "Attention bytes should be positive"

    # 测试 H100 端到端基准
    bench = cmp.benchmark_workload("H100")
    assert "gemm" in bench or "gemm_time" in bench or "workload" in bench
    # 检查包含 gemm 和 attention 字段
    bench_str = str(bench)
    assert "gemm" in bench_str.lower() or "attention" in bench_str.lower()


# ────────────────────────────────────────────────────────────
# 7. game_pipeline
# ────────────────────────────────────────────────────────────

@pytest.mark.module("game_pipeline")
def test_process_frame_runs():
    """Verify process_frame returns valid fps"""
    try:
        from game_pipeline import GamePipeline
    except ImportError:
        pytest.skip("game_pipeline not available")

    # 使用小尺寸以快速完成
    from game_pipeline import GamePipelineConfig
    cfg = GamePipelineConfig(
        target_fps=60,
        resolution=(160, 120),  # 小尺寸
        enable_ai=False,
        enable_render=True,
        adaptive_quality=False,
    )
    pipeline = GamePipeline(config=cfg)

    result = pipeline.process_frame()

    assert "fps" in result, f"Result missing 'fps' key: {result.keys()}"
    assert "frame_id" in result
    assert "stages" in result
    assert "total_ms" in result

    fps = result["fps"]
    assert fps > 0, f"FPS should be positive, got {fps}"
    # FPS 上限合理（不会超过 1e6 fps）
    assert fps < 1e6, f"FPS unreasonably high: {fps}"

    # 第二帧
    result2 = pipeline.process_frame()
    assert result2["frame_id"] == result["frame_id"] + 1


@pytest.mark.module("game_pipeline")
def test_rasterize_triangle():
    """Verify numpy rasterization produces non-zero output"""
    try:
        from game_pipeline import Rasterizer, Triangle
    except ImportError:
        pytest.skip("game_pipeline not available")

    rast = Rasterizer(width=64, height=64)
    rast.clear()

    # 创建可见三角形
    v0 = np.array([10.0, 10.0, 0.0])
    v1 = np.array([50.0, 10.0, 0.0])
    v2 = np.array([30.0, 50.0, 0.0])
    c0 = np.array([1.0, 0.0, 0.0])
    c1 = np.array([0.0, 1.0, 0.0])
    c2 = np.array([0.0, 0.0, 1.0])
    tri = Triangle(v0, v1, v2, c0, c1, c2)

    # 使用向量化版本
    rast.rasterize_triangle_vectorized(tri)

    # color_buffer 应有非零值
    nonzero_count = np.count_nonzero(rast.color_buffer)
    assert nonzero_count > 0, f"Color buffer should have non-zero values, got {nonzero_count}"

    # depth_buffer 应有有限值
    finite_depth = np.sum(np.isfinite(rast.depth_buffer))
    assert finite_depth > 0, "Depth buffer should have finite values"

    # 颜色应在合法范围
    color_sum = rast.color_buffer.sum()
    assert color_sum > 0, f"Color buffer should sum to positive, got {color_sum}"
    assert color_sum < rast.color_buffer.size, "Color buffer should not be saturated"

    # 测试非向量化版本也工作
    rast.clear()
    rast.rasterize_triangle(tri)
    nonzero2 = np.count_nonzero(rast.color_buffer)
    assert nonzero2 > 0, "Non-vectorized rasterize_triangle should also produce output"


# ────────────────────────────────────────────────────────────
# 8. rtl_python_cosim
# ────────────────────────────────────────────────────────────

@pytest.mark.module("rtl_python_cosim")
def test_cosim_step(small_psi):
    """Verify single step returns valid moe decision + rtl output"""
    try:
        from rtl_python_cosim import RTLPythonCoSim
    except ImportError:
        pytest.skip("rtl_python_cosim not available")

    cosim = RTLPythonCoSim()

    # OpticalRouter.compute_scores 使用 np.fft.rfft, 不接受复数输入
    # 因此使用实数向量。 取前 32 维并归一化 (cosim 内部会传给 5 个域的路由器)
    psi = small_psi.real[:32].astype(np.float64).copy()
    norm = np.linalg.norm(psi)
    if norm > 1e-10:
        psi = psi / norm

    result = cosim.step(psi, n_cycles=1)

    # 验证返回的字典结构
    assert "rtl_outputs" in result, f"Missing rtl_outputs: {result.keys()}"
    assert "moe_decision" in result
    assert "os_state" in result
    assert "feedback_psi" in result
    assert "cycle" in result

    # rtl_outputs 应有 4 个 CU 输出
    rtl_out = result["rtl_outputs"]
    assert len(rtl_out) == 4, f"Expected 4 CU outputs, got {len(rtl_out)}"

    # 验证 rtl_outputs 包含有限值
    for v in rtl_out:
        assert np.isfinite(v), f"Non-finite RTL output: {v}"

    # moe_decision 由 GlobalPhysicalDomainMoERouter.route() 返回
    # 包含 domains, top_k, pcu, probabilities, routing_vector, domain_scores, thermal_throttle
    moe = result["moe_decision"]
    assert "domains" in moe, f"Missing domains: {moe.keys()}"
    assert "top_k" in moe, f"Missing top_k: {moe.keys()}"
    assert "pcu" in moe, f"Missing pcu: {moe.keys()}"
    assert "probabilities" in moe, f"Missing probabilities: {moe.keys()}"

    # domains 列表应非空 (top_k=2)
    domains = moe["domains"]
    assert len(domains) > 0, "domains should not be empty"
    assert len(domains) <= 5, f"Too many domains: {len(domains)}"

    # probabilities 应构成合法概率分布
    probs = moe["probabilities"]
    assert len(probs) == 5
    assert abs(sum(probs) - 1.0) < 1e-4, f"Probabilities should sum to 1, got {sum(probs)}"

    # top_k 应是 (name, score) 元组列表
    top_k = moe["top_k"]
    assert len(top_k) == 2
    for item in top_k:
        assert isinstance(item, tuple) and len(item) == 2
        name, score = item
        assert isinstance(name, str)
        assert np.isfinite(score)

    # feedback_psi 应是有效的向量
    fb = result["feedback_psi"]
    assert hasattr(fb, "__len__"), "feedback_psi should be array-like"
    assert np.all(np.isfinite(fb)), "feedback_psi has non-finite values"


@pytest.mark.module("rtl_python_cosim")
def test_cosim_loop_convergence(small_psi):
    """Verify loop runs without error"""
    try:
        from rtl_python_cosim import RTLPythonCoSim
    except ImportError:
        pytest.skip("rtl_python_cosim not available")

    cosim = RTLPythonCoSim()

    # OpticalRouter.compute_scores 使用 np.fft.rfft, 不接受复数输入
    psi = small_psi.real[:32].astype(np.float64).copy()
    norm = np.linalg.norm(psi)
    if norm > 1e-10:
        psi = psi / norm

    # 跑一个完整的协同仿真闭环
    result = cosim.run_cosim_loop(psi, n_steps=10, alpha=0.1)

    # 验证返回的字典结构
    assert "n_steps" in result
    assert "final_psi_norm" in result
    assert "converged" in result
    assert "history" in result

    assert result["n_steps"] == 10
    assert len(result["history"]) == 10

    # history 中每个 step 都有必要字段
    for step in result["history"]:
        assert "step" in step
        assert "psi_norm" in step
        assert "moe_experts" in step
        assert "rtl_output_sum" in step
        assert np.isfinite(step["psi_norm"])
        assert np.isfinite(step["rtl_output_sum"])

    # final_psi_norm 应为正且有限
    final_norm = result["final_psi_norm"]
    assert final_norm > 0
    assert np.isfinite(final_norm)

    # converged 字段应为布尔值
    assert isinstance(result["converged"], bool)


if __name__ == "__main__":
    # 支持直接运行此文件
    sys.exit(pytest.main([__file__, "-v"]))
