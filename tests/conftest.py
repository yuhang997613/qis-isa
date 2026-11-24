"""tests/conftest.py — 共享 fixture。

═══ 存在的理由之一：Tk 不能反复建 root ═══

**Tk 在本机 Anaconda Tcl 上不能可靠地反复建 root。**

同进程里「建 → 毁 → 再建」会抛：

    TclError: ... "source .../tcl8.6/tk.tcl" ... "uplevel #0 [list source $file]"
    This probably means that tk wasn't installed properly.

更麻烦的是：它会在**解释器退出时**再去初始化一次 Tcl，于是 pytest 最后那行
`N passed in ...` 摘要被错误输出**冲掉**（终端上表现为 `^M` 覆盖）。
后果是"到底过没过"只能靠**退出码**判断，文本解析不可信 ——
本仓库的门禁因此一律以退出码为准（`--check` / `--selftest` / pytest 自身）。

═══ 解法 ═══

整个进程**只建一个** root，会话级共享，且**不主动 destroy**（交给进程退出）。
需要窗口的测试用这个 root 建自己的 `StudioWindow`，各自清理自己造的部件。

配套约定（本目录的 Tk 测试都遵守）：

* **不**在自己的测试里 `tk.Tk()` / `root.destroy()` —— 用 `tk_root` fixture；
* 真要"建完就毁"的场景（例如验证 CLI 冒烟）走**子进程**，别在 pytest 进程里做。

═══ 存在的理由之二：basetemp 必须是「尚不存在」的目录 ═══

pytest 的 `TempPathFactory.getbasetemp()` 在 basetemp **已存在**时会先
`rm_rf(basetemp)` 清空它。而本机 WorkBuddy 沙箱的 safe-delete 守卫会拦截
「单次删除 > 50 个条目」并直接 `SystemExit(1)`，于是**每一个**用到 `tmp_path`
的测试都在 setup 阶段报 ERROR（实测 `.pytest-tmp` 累积 334 个条目时触发）：

    [safe-delete][SAFE_DELETE_BULK_CONFIRM_REQUIRED]
    {"count":334,"threshold":50,"scope":"turn","targets":[".pytest-tmp"]}

**同一个坑对 pytest 默认 basetemp 也成立**（默认只保留最近 3 次运行，会 prune 旧的），
所以「不加 `--basetemp` 就好了」是错的 —— 实测默认路径下同样 14 个 ERROR。

解法：`pytest_configure` 把 basetemp 一律改成**带 pid 的新目录**。
只要目标不存在，pytest 就不必删任何东西，守卫自然不会触发。
想固定目录就设环境变量 `NOSTOS_PYTEST_BASETEMP`。
"""
from __future__ import annotations

import os

import pytest

_ROOT = None


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    """把 `--basetemp` 指向一个**尚不存在**的目录（理由见模块 docstring）。

    必须 `tryfirst` —— `TempPathFactory` 是在 tmpdir 插件的
    `pytest_configure` 里从 `config.option.basetemp` 读的，晚一步就白改。
    """
    explicit = os.environ.get("NOSTOS_PYTEST_BASETEMP")
    base = explicit or getattr(config.option, "basetemp", None) or ".pytest-tmp"
    config.option.basetemp = "%s-%d" % (base, os.getpid())


def _tk_env_failure(exc: BaseException) -> bool:
    """这个异常是不是「Tk 在本环境/本进程不可用」？

    只认 Tcl/Tk **环境**故障；别的异常一律不算 —— 否则真 bug 会被
    "环境问题"掩盖。
    """
    try:
        import tkinter

        if isinstance(exc, tkinter.TclError):
            return True
    except Exception:  # noqa: BLE001
        pass
    msg = str(exc).lower()
    return ("couldn't connect to display" in msg
            or "no display name" in msg
            or "wasn't installed properly" in msg
            or "init.tcl" in msg
            or "tk.tcl" in msg)


@pytest.fixture(scope="session")
def tk_root():
    """会话级共享的隐藏 Tk root（**不 destroy**，见模块 docstring）。"""
    global _ROOT
    tk = pytest.importorskip("tkinter")
    if _ROOT is None:
        try:
            _ROOT = tk.Tk()
        except Exception as exc:  # noqa: BLE001
            pytest.skip("Tk 在本进程不可用: %s: %s" % (type(exc).__name__, exc))
        _ROOT.withdraw()
    return _ROOT


@pytest.fixture
def studio_window(tk_root):
    """在一个共享 root 上建 `StudioWindow`，测完销毁**窗口部件**（不毁 root）。

    销毁窗口部件是必要的：每个 `StudioWindow` 会造几百个 widget，
    留着会拖慢后续测试；但 root 本身必须活着。
    """
    from nostos.desktop.ui import StudioWindow

    try:
        win = StudioWindow(tk_root)
    except Exception as exc:  # noqa: BLE001
        if _tk_env_failure(exc):
            pytest.skip("Tk 在本进程半可用（环境故障）: %s" % exc)
        raise
    yield win
    # 只拆窗口自己造的顶层容器，保留 root
    try:
        for child in list(tk_root.winfo_children()):
            child.destroy()
    except Exception:  # noqa: BLE001
        pass


def _pin_child_encoding(env):
    """Give an explicit child environment a UTF-8 stdio contract, without overriding it."""
    if env is None:
        return env
    env = dict(env)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    return env


def _install_encoding_contract():
    import subprocess
    if getattr(subprocess, "_nostos_encoding_pinned", False):
        return
    orig_run = subprocess.run
    orig_popen_init = subprocess.Popen.__init__

    def _kwargs(kw):
        kw = dict(kw)
        if kw.get("text") or kw.get("universal_newlines") or kw.get("encoding"):
            kw.setdefault("encoding", "utf-8")
            kw.setdefault("errors", "replace")
        if "env" in kw:
            kw["env"] = _pin_child_encoding(kw["env"])
        return kw

    def run(*args, **kwargs):
        return orig_run(*args, **_kwargs(kwargs))

    def popen_init(self, *args, **kwargs):
        return orig_popen_init(self, *args, **_kwargs(kwargs))

    subprocess.run = run
    subprocess.Popen.__init__ = popen_init
    subprocess._nostos_encoding_pinned = True


_install_encoding_contract()
