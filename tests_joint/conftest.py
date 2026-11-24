"""
Shared pytest fixtures for tests_joint
"""
import pytest
import numpy as np


@pytest.fixture
def random_seed():
    """固定随机种子, 保证测试可重现"""
    return 42


@pytest.fixture
def dim_32():
    """32 维向量 - 大多数测试的默认维度"""
    return 32


@pytest.fixture
def psi_vector(dim_32, random_seed):
    """单位球面随机向量 (Crane Ψ 状态)"""
    np.random.seed(random_seed)
    v = np.random.randn(dim_32) + 1j * np.random.randn(dim_32)
    v = v / (np.linalg.norm(v) + 1e-10)
    return v


@pytest.fixture
def small_chip_spec():
    """小规模芯片规格 (100 PCU, 4 CU/PCU) - 用于快速测试"""
    from global_toolchain_adapter import ChipSpec
    return ChipSpec()


@pytest.fixture
def small_crane_core(psi_vector, dim_32):
    """小规模自指 Crane 核心"""
    from crane_self_ref_emergence import SelfRefCraneCore
    return SelfRefCraneCore(dim=dim_32)


@pytest.fixture(autouse=True)
def reset_random_seed():
    """每个测试前重置随机种子"""
    np.random.seed(42)
    yield
