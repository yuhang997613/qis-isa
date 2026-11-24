# Weave QIS — Quantum Instruction Set & Python Toolchain

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

QIS-1 variable-length instruction set: spec, QSL→QIS compilers, assembler/disassembler, cycle-accurate simulators, GDB-style debugger, ISA validators and LLVM/GCC/ PyTorch backends.

> **中文简介**：本仓库是 WeaveSummer 全栈计算架构拆分出的「Quantum Instruction Set & Python Toolchain」子项目，
> 保留原始目录布局与导入路径，以便与同系列其它仓库并排开发。

This repository is one slice of the **WeaveSummer** research portfolio — a
full-stack compute-fabric project spanning silicon, ISA, compiler, operating
system, renderer and wave-domain AI. The monorepo remains the integration
tree; this repository is the publication unit for one coherent subsystem.

## What is in here

| Component | Files | Size |
|---|---:|---:|
| `(root)` | 99 | 839 KiB |
| `qis_llvm_backend` | 65 | 548 KiB |
| `atomic_printer_chain` | 54 | 411 KiB |
| `qis_formal` | 33 | 359 KiB |
| `tests` | 7 | 95 KiB |
| `tests_joint` | 7 | 82 KiB |
| `wop-llvm` | 14 | 73 KiB |
| `qis_spec` | 5 | 69 KiB |
| `gcc_qis_backend` | 9 | 59 KiB |
| `llvm_qis_backend` | 9 | 46 KiB |
| `qis_perf` | 7 | 30 KiB |
| `qsl_viz_engine` | 17 | 29 KiB |
| `qis_pytorch_backend` | 2 | 28 KiB |
| `tests_qis_formal` | 2 | 20 KiB |

- **Imported slice**: 332 files, 2.6 MiB.
- **Tests**: 45 test modules.
- **Primary language**: Python.

## Quick start

```bash
git clone <this-repo>
cd weave-qis
python verify.py          # dependency-free self-check
make verify               # same, via make
```

Language-specific instructions live in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
and in the per-component README files carried over from the monorepo.

## Repository layout

The original monorepo directory names are preserved verbatim, so existing
imports (`import nostos`, `include "qis_pkg.vh"`, bare top-level module names)
keep working when the repository root is on `sys.path` / `-I`.

## Dependencies on sibling WeaveSummer repositories

This slice is complete for reading and for the checks in `verify.py`. Code
paths that integrate with other subsystems expect the sibling repositories to
be checked out **next to this one** (for example `../weave-core`). Detected
cross-repo imports:

- `papercrane` → weave-neuro
- `dual_domain_bridge` → weave-neuro
- `tunneling_closed_loop` → weave-quantum
- `qtm_adaptive_quant` → weave-quantum
- `emram_unified_pool` → weave-rtl
- `physical_detail_engine` → weave-silicon
- `performance_evaluator` → weave-silicon
- `weave_summer_os` → weave-os
- `nostos` → weave-os
- `pcu_definition` → weave-rtl
- `global_toolchain_adapter` → weave-neuro
- `crane_self_ref_emergence` → weave-neuro
- `global_qis_os_crane` → weave-os
- `global_moe_physical_router` → weave-neuro
- `full_chip_100k_integration` → weave-silicon
- `h100_comparison` → weave-silicon
- `game_pipeline` → weave-neuro
- `rtl_python_cosim` → weave-rtl

See [DEPENDENCIES.md](DEPENDENCIES.md) for the full matrix and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the module map.

## Provenance

Extracted from the WeaveSummer monorepo at commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`
on 2026-11-24. Every file's SHA-256 and original path are recorded in
[PROVENANCE.json](PROVENANCE.json). Build output, datasets, model weights,
vendored toolchains and secrets were excluded by rule; see
`docs/ARCHITECTURE.md` § Provenance policy.

## License

MIT — see [LICENSE](LICENSE).
