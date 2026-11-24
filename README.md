# Weave QIS — Quantum Instruction Set & QSL Toolchain

[![CI](https://github.com/yuhang997613/weave-qis/actions/workflows/ci.yml/badge.svg)](https://github.com/yuhang997613/weave-qis/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> Part of the **WeaveSummer** research portfolio — [all repositories](https://github.com/yuhang997613?tab=repositories).


**QIS-1** is a variable-length instruction set for a hybrid quantum / wave-field
accelerator; **QSL** (Quantum-wavefield Scripting Language) is its programming
language. This repository is the Python-toolchain slice of the WeaveSummer
project: the v1.0 specification, four independent QSL→QIS compiler chains, three
simulators, a cycle-accurate debugger with a GDB plugin, ISA/LLVM validators, a
Coq + Python formal layer, and LLVM/GCC/PyTorch/Rust backend experiments.

It is an **export slice**, not the integration tree. The RTL sources
(`qis_pkg.vh`, `qis_top.v`, `cricket_v2.v`) and the Rust `qslc` compiler live in
sibling repositories (`weave-rtl`, `weave-qslc`). Several ISA generations are
carried side by side, so read [ISA families and counts](#isa-families-and-counts)
before trusting any opcode or instruction count.

> **中文简介**：本仓库是 WeaveSummer 全栈计算架构拆分出的「QIS 指令集与 QSL
> 工具链」子项目，保留原始目录布局与导入路径。仓库内同时存在 QIS-1 v1.0
> 历史规范、QIS2 4 字节定长编码、QIS4 实验编码等多代格式，详见下文。

## Status at a glance

Verified on 2026-11-24 with Python 3.13.5 on Windows, in an isolated copy of this
tree (commands that write `.qis`/`.qis2` artefacts were run there so the
hash-pinned fixtures were not touched).

| Area | State | Evidence |
|---|---|---|
| Repository self-check | **PASS** | `python verify.py` → `ok provenance`, `ok python-compile`, `ok readme-links`, `PASS` (exit 0) |
| Canonical Python chain (`qsl_compiler_v2` → QIS2 → `qis_sim_v2`) | **Works** | `--check` 3/3 PASS (36/84/132 B); `qis_sim_v2 --debug demo_qsl.qis2` runs 5 instructions / 30 cycles (exit 0) |
| QIS-1 chain (`qsl_compiler.py` → QIS1 → `qis_sim_v3_optimized`) | **Partial** | 19 `.qs` processed: 11 compiled, 8 failed, exit code still 0; CLI ignores its file argument |
| QSL v3/v4/v5 chain (`qsl_compiler_v3` → QIS4) | **Language lab** | Compiles in-process; no simulator/RTL consumes QIS4; CLI crashes on a GBK console (`UnicodeEncodeError: U+2591`, exit 1) |
| Production chain (`qsl_compiler_prod` → QIS2) | **Not executable** | Emits LIROp enum ordinals (0–16) in the opcode field instead of ISA opcodes; no module imports it |
| Debugger / perf (`qis_debugger`, `qis_perf`) | **Works on its own container** | `qis_debugger.py test_hello_wave.qis2` → 5 instructions, exit 0; `python -m qis_perf test_hello_wave.qis2` → 5 inst / 9 cycles / IPC 0.556 |
| Tests | **Partially green** | `tests_qis_gdb` 16 passed, `tests_qis_formal` 91 passed, `tests_qis_spec` 10 passed / 3 failed; root `tests/` cannot collect (missing sibling modules) |
| Formal (Coq + Python reference) | **Present, unverified end-to-end** | `qis_formal` imports; `coq_verify.py` and `verify_target.py` exit 1 (`UnicodeEncodeError`, missing external tool) |

A full command-by-command ledger, including failures, is in
[docs/REVIEW.md](docs/REVIEW.md).

## What QIS-1 is

QIS-1 (Quantum-wavefield Instruction Set, Revision 1) describes a register
machine that mixes classical, wave-field and quantum operations:

- 32 scalar registers `x0–x31` (i64), 32 complex wave registers `f0–f31`,
  16 matrix registers `m0–m15`, 8 vector registers `v0–v7`; `x0` is hard-wired 0.
- 48-bit eMRAM addressing, `[Tier:2 | PCU_ID:8 | Offset:38]`, with no cache
  hierarchy and bounded access latency (worst case 20 ns in the spec model).
- Instruction families QOP (quantum), WOP (wave-field), MOP (MoE/matrix),
  TOP (tunnelling) and SYS (system).
- A five-stage source pipeline: `QSL → AST → HIR → MIR → LIR → QIS`.

The v1.0 document in this repository is a **historical publication** (2026-06-21,
18 instructions, 4–1032-bit variable encoding). Later revisions moved to a
4-byte fixed encoding; their normative definition is `qis_pkg.vh` in
`weave-rtl`, which is not part of this slice.

## ISA families and counts

There is no single instruction count that holds across the repository. The table
below records what each source actually declares, and the counts were
re-derived from the files (table rows / enum members / constants), not copied
from prose.

| Generation | Encoding | Families | Instructions | Defined in |
|---|---|---|---:|---|
| QIS-1 v1.0 (normative doc) | variable, 4–1032 bit, 2-bit prefix | QOP, WOP, MOP, TOP, SYS | **18** (4/4/4/3/3) | `qis_spec/QIS-1_v1.0_spec.md` §2.1–2.2 |
| QIS1 stream (v1 compiler) | 8-bit QOP / 16-bit WOP / 24-bit MOP headers, TOP+SYS in `11` prefix | QOP, WOP, MOP, TOP/SYS | no enumerated table; 4 encoders | `qsl_compiler.py:28-58` |
| QIS2 “ISA v3.4” (canonical Python chain) | **4-byte fixed**, `b0` = opcode | QOP 14, WOP 4, MOP 4, WOPX 4, EWOP 3, MOPX 4, SYS 7 | **40** opcode constants | `qsl_compiler_v2.py:22-33` |
| QIS2 as decoded by the debugger | 32-bit word, `op = bits[5:0]` | QOP 4, WOP 4, MOP 4, TOP 3, POP 3, EMQ 2, BRH 4, SYS 3 | **27** | `qis_debugger.py:34-62` |
| QIS2 as emitted by “prod” | 4-byte word, 10-byte header | QISOp enum only | **18 declared, not used** | `qsl_compiler_prod.py:47-76` |
| QIS4 (v3/v4/v5 compiler) | variable, 4–129 B, bases `0x00/0x40/0x80/0xC0/0xE0` | QOP, WOP, MOP, TOP, SYS | 5 base classes, no opcode table | `qsl_compiler_v3.py:3029-3116` |

Two further counts appear only in prose and cannot be checked inside this slice:

- `qis_spec/README.md:9` says the current SSOT is “QIS-1 **v3.3**: 45
  instructions / 12 families, 4-byte fixed + 2-word wide immediates”, defined in
  `qis_rtl/qis_pkg.vh` (sibling repository).
- `qsl_compiler_v2.py` and `qsl_compiler.py` label their target as **v3.4**
  (39 occurrences of “v3.4” vs 12 of “v3.3” across the tree). The v3.3/v3.4
  discrepancy is unresolved in this repository.

Practical rule: use `qsl_compiler_v2.py`’s 40-constant map as the executable
Python reference, `qis_debugger.py`’s 27-opcode table as the debugger’s view,
and `qis_spec/QIS-1_v1.0_spec.md` as the only complete prose specification.

## Toolchain map

Four Python compiler chains plus two Rust/LLVM-style backends coexist. Only one
is wired to a simulator and to the tests.

| # | Chain | Input | Output | CLI status | Imported by | Consumer |
|---|---|---|---|---|---|---|
| 1 | `qsl_compiler.py` (QIS-1 / QISv2 variable stream) | line-oriented QSL v1 (`load/qwt/wconv/attn/wpool/wmix/store/ttc`) | `QIS1` magic + variable-length words; also NumPy `psi_*` reference ops | **ignores argv**; compiles every `*.qs` in cwd | `qis_sim_v3_optimized.py` (`psi_*` only) | `qis_sim_v3_optimized.py`, RTL `cricket_v2.v` (not in slice) |
| 2 | `qsl_compiler_v2.py` (**canonical**) | QSL v2 (types, control flow, functions, 2-D waves, stdlib) | `QIS2` magic + 4-byte words (no container header) | only `--check [files…]`; a bare file argument is a silent no-op (exit 0) | `qis_sim_v2`, `qis_simulator`, `qsl_optimizer`, `run_regression`, `smoke_test_qsl`, `tests/test_qsl_compiler.py`, root `test_qsl_*.py`, 15+ modules | `qis_sim_v2.py` |
| 3 | `qsl_compiler_prod.py` | QSL subset → HIR → MIR → LIR | `QIS2` magic + 10-byte header + 4-byte words | argparse works (`input.qs -o out.qis2`, `--emit-all`, `-O`) | **nothing** | none (debugger mis-decodes it) |
| 4 | `qsl_compiler_v3.py` (v3/v4/v5 language) | QSL v3+ (generics, traits, ADTs, ownership, async, macros) + multi-level IR, PGO, AI passes | `QIS4` magic, own opcode space, 4–129 B | **ignores argv**, runs a baked-in demo; crashes under GBK console | **nothing** | none (no RTL executes QIS4) |

Backends and companions:

| Component | Language | Role | State |
|---|---|---|---|
| `wop-llvm/` | Rust | LLVM-style 5-pass backend (`isel → regalloc → sched → emit → asm`) reading `.qs` | builds only with Cargo; not exercised here |
| `llvm_qis_backend/` | C++/Python | `-march=rv64ixqiswave` RISC-V extension skeleton + Python emitter | emitter imports; `.td` files named in its README are absent |
| `qis_llvm_backend/` | C++/Python | full LLVM target: ISel, RegAlloc, LTO, linker, ELF, JIT | 65 files; root validators scan it and score 100/100 |
| `gcc_qis_backend/` | C/Python | GCC machine description + peephole emitter | imports; one README-listed file absent |
| `qis_pytorch_backend/` | Python | QIS ops as PyTorch functions + ResNet/MNIST demo | imports (needs `torch`) |
| `qslc` (sibling repo) | Rust | reference Rust compiler; emits the 18-byte-header `QIS2` container | not in this slice; its artefacts and test paths are referenced here |

Which chain is canonical? `qsl_compiler_v2.py` is the only compiler imported by
a simulator (`qis_sim_v2.py:980,1014,1052`), by the optimizer, by the regression
driver and by the compiler test suite. Chain 1 is a separate front end for a
different RTL core (`cricket_v2.v`), as its docstring states. Chains 3 and 4 are
unreferenced islands.

## Quickstart

Requirements: Python ≥ 3.11 (verified on 3.13.5), NumPy for the simulators,
pytest for the test suites. No package installation is needed or performed;
the repository is used from its root directory.

```bash
git clone https://github.com/yuhang997613/weave-qis.git && cd weave-qis

# 1. Repository self-check: provenance hashes, Python syntax, README links.
python verify.py
#   ok   provenance
#   ok   python-compile
#   ok   readme-links
#   PASS                      (exit 0)

# 2. Compile the bundled QSL demos with the canonical compiler.
python qsl_compiler_v2.py --check demo_qsl.qs demo_qsl_v2.qs demo_qsl_v3.qs
#   demo_qsl.qs: PASS (36 bytes)
#   demo_qsl_v2.qs: PASS (84 bytes)
#   demo_qsl_v3.qs: PASS (132 bytes)
#   QSL check: 3/3 PASS (0 SKIP)   (exit 0)

# 3. Run a QIS2 image in the matching simulator.
python qis_sim_v2.py --debug demo_qsl.qis2
#   [LOAD] demo_qsl.qis2: 32 bytes QISv2 code
#   ...
#   Total: 5 instructions, 30 cycles     (exit 0)

# 4. Cycle-accurate simulation and performance analysis of a reference image.
python qis_debugger.py test_hello_wave.qis2
#   Loaded 5 instructions from test_hello_wave.qis2
#   Cycles: 10000  Retired: 5  IPC: 0.001   (exit 0)

python -m qis_perf test_hello_wave.qis2
#   [test_hello_wave.qis2] inst=5 cycles=9 IPC=0.556 stall=0 barriers=0

# 5. Targeted test suites that run without sibling repositories.
python -m pytest tests_qis_gdb -q       # 16 passed
python -m pytest tests_qis_formal -q    # 91 passed
```

To produce a `.qis2` image from QSL there is no working v2 CLI compile path
(`qsl_compiler_v2.py <file>` is a silent no-op). Use the API:

```python
from qsl_compiler_v2 import QSLCompilerV2
open("demo_qsl.qis2", "wb").write(QSLCompilerV2().compile_file("demo_qsl.qs"))
# 36 bytes; feed the result to qis_sim_v2.py --debug
```

`python qis_sim_v2.py demo_qsl.qs` also compiles and runs, but the process exits
1 because three decoder self-tests fail (see [Known limitations](#known-limitations)).

## Worked example

`demo_qsl.qs` is a 20-line wave-field pipeline:

```qsl
wave Ψ_eeg = load(eeg_adc, 96)
Ψ_qwt  = qwt(Ψ_eeg, 3)
Ψ_conv = wconv(Ψ_qwt, 5)
Ψ_attn = attn(Ψ_conv, 8)
Ψ_pool = wpool(Ψ_attn, 2)
Ψ_mix  = wnorm(Ψ_pool, Ψ_qwt)
store(Ψ_mix, 0x8000)
ttc(1, 42)
export
```

`qsl_compiler_v2.py --check demo_qsl.qs` emits 36 bytes (magic + eight 4-byte
words). `qis_sim_v2.py --debug demo_qsl.qis2` reports `Total: 5 instructions,
30 cycles` and prints a per-instruction trace (`QOP, QOP, WCONV, WATT, WPOOL,
TTM`); that is the simulator’s own decode, not an independent assembler listing.
The v1 compiler (`qsl_compiler.py`) silently drops the
`wnorm` line, which is why its 25-byte `QIS1` output contains a duplicated
`STORE` instead of a normalisation.

## Repository layout

File counts are from `PROVENANCE.json` (332 files, 2,765,389 bytes total).

| Path | Files | Contents |
|---|---:|---|
| `qis_llvm_backend/` | 65 | C++ LLVM target (ISel, RegAlloc, LTO, linker, JIT, ELF) + design notes |
| `atomic_printer_chain/` | 54 | **Unrelated** atomic-scale printer/engraving manufacturing study (kept by the export rule; no import edge to QIS) |
| `qis_formal/` | 33 | Coq models (`*.v`), Python reference semantics, cross-verification scripts |
| `qsl_viz_engine/` | 17 | QSL/QIS visualisation pipeline (HLSL sample, HTML viewers, reports) |
| `wop-llvm/` | 14 | Rust LLVM-style backend crate |
| `llvm_qis_backend/` | 9 | RISC-V `Xqiswave` LLVM/Clang skeleton + Python emitter |
| `gcc_qis_backend/` | 9 | GCC machine description + peephole emitter |
| `qis_perf/` | 7 | Cycle/IPC/hotspot analyser built on `qis_debugger` |
| `tests_joint/` | 7 | Cross-repository end-to-end tests (require `weave-os`/`weave-neuro`) |
| `tests/` | 7 | Monorepo-era test suite (requires `nostos` and `qslc`) |
| `qis_spec/` | 5 | v1.0 spec Markdown + pre-built HTML + builder + CSS |
| `tests_qis_formal/` | 2 | Formal-reference and debugger cross-validation tests |
| `tests_qis_gdb/` | 1 | GDB plugin tests |
| `tests_qis_spec/` | 1 | Spec-builder tests |
| `qis_pytorch_backend/` | 2 | PyTorch custom ops + ResNet/MNIST example |
| root | 99 | Compilers, simulators, debugger, validators, demo `.qs`/`.qis`/`.qis2` fixtures |

Root modules worth knowing: `qsl_compiler*.py` (compilers), `qis_sim*.py` /
`qis_simulator.py` / `qis_debugger.py` (simulators), `qis_gdb.py` (GDB plugin),
`qis_emit_validate.py` / `qis_isel_validate.py` / `qis_ra_validate.py` /
`qis_linker_validate.py` / `qis_llvm_validate.py` (LLVM artefact validators),
`qis2mem.py` (QIS2→RTL word converter), `qis_perf_demo.py`, `shared_*.py`.

## Testing

| Command | Result |
|---|---|
| `python -m pytest tests_qis_gdb -q` | **16 passed** (0.70 s) |
| `python -m pytest tests_qis_formal -q` | **91 passed** (0.24 s) |
| `python -m pytest tests_qis_spec -q` | **10 passed, 3 failed** — EPUB + CLI tests and `metadata.xml` lookup fail because generated spec artefacts were excluded from the slice |
| `python -m pytest tests_qis_spec tests_qis_gdb tests_qis_formal -q` | **117 passed, 3 failed** (16.2 s) |
| `python -m pytest tests -q` | **Cannot collect** (exit 2): four modules need `nostos`, `pcu_definition`, or `qslc/tests/independent_sim/qis2.py` from sibling repositories |
| `python -m pytest tests_joint -q` | Requires `weave_summer_os`, `papercrane`, `global_toolchain_adapter`, … (not run here) |

The three `tests_qis_spec` failures are environmental-slice failures, not
assertion failures in the compiler: `qis_spec/metadata.xml` is absent from
`PROVENANCE.json`, so pandoc cannot build the EPUB (`openBinaryFile: does not
exist`), and the CLI report test expects the EPUB. HTML, PDF and DOCX do build.

## Known limitations

1. **Four incompatible container/encoding conventions share the `QIS2` magic.**
   Python v2 emits `magic + 4-byte words` (36 B for `demo_qsl.qs`); `qslc` emits
   an 18-byte header; `qis_compiler_prod` emits a 10-byte header; the debugger
   assumes a 10-byte header and a `bits[5:0]` opcode; the v2 simulator assumes no
   header and uses the high nibble as the family. `qis2mem.py` converts only the
   18-byte form and fails on the Python-v2 form with
   `struct.error: requires a buffer of at least 38 bytes`.
2. **The debugger mis-reads `qslc` images by eight bytes.** For
   `test_hello_wave.qis2` (18-byte header, 5 instructions) `qis_debugger` starts
   at offset 10 and reports `qq, qq, wconv, watt, wpool`, while `qis2mem`
   (offset 18) yields `WCONV, WATT, WPOOL, BARRIER, 0x90`.
3. **`qsl_compiler_prod.py` does not emit ISA opcodes.** `QISEmitter._encode_inst`
   writes `inst.op.value` of `LIROp` (0–16) rather than the `QISOp` enum
   (0x00–0xF0); `encode_qis_word` / `encode_qis_inst` are defined but never
   called. The resulting image decodes as repeated `wconv`/`nop`.
4. **Compilers ignore their command line.** `qsl_compiler.py` never reads
   `sys.argv` and compiles every `*.qs` in the current directory (19 files:
   11 compiled, 8 failed, **exit 0**). `qsl_compiler_v2.py <file>` prints nothing
   and exits 0; only `--check` is implemented. `qsl_compiler_v3.py` also ignores
   argv and runs its baked-in demo.
5. **Silent error swallowing.** The v1 compiler’s `_compile_line` has no final
   `else`, so unsupported statements (e.g. `wnorm`) disappear without a
   diagnostic. Its demo loop prints `[FAIL]` for eight programs and still exits 0.
6. **Console-encoding crashes on Windows.** `qsl_compiler_v3.py` fails with
   `UnicodeEncodeError: 'gbk' codec can't encode character '\u2591'` while
   printing its banner, and `qis_formal/coq_verify.py` fails on `'\u2713'`.
   `tests/conftest.py` documents a UTF-8 subprocess contract that the CLIs do not
   apply to their own stdout.
7. **Version sprawl.** v1.0 (18 instructions), “v3.3” (45/12, per
   `qis_spec/README.md`), “v3.4” (canonical Python chain), QIS4 (v3 compiler) and
   “QIS5” (a print label in the v3 demo whose codegen still writes `QIS4`) coexist
   with no single SSOT in this slice; `qis_pkg.vh` lives in `weave-rtl`.
8. **Doc drift in component READMEs.** `llvm_qis_backend/README.md` names
   `RISCVInstrInfoXqiswave.td` and `RISCVRegisterInfoXqiswave.td`, neither of
   which exists; `gcc_qis_backend/README.md` names `riscv-qiswave-c.c`, absent;
   `qis_spec/README.md` lists `metadata.xml`, `.epub`, `.pdf`, `.docx`, of which
   only the `.md`/`.html`/`.css` are in `PROVENANCE.json`.
9. **Stale checked-in artefacts.** `demo_qsl.qis` is 29 bytes / SHA-256
   `6d915816…`, but the current `qsl_compiler.py` produces 25 bytes / SHA-256
   `a4dbb9af…`; the file does not match its producer.
10. **Dead validators and imports.** `qis_llvm_validate.py` aborts with
    `FileNotFoundError: qis_llvm_backend/QISWaveInstrInfo.td` (no `.td` file is
    shipped). `qis_disasm_test`, `truecore`, `circuits`, `encodelab` are imported
    but absent; `qis_simulator.py` and `qsl_optimizer.py` guard some of these
    imports, so they load but degrade.
11. **The test suite is not portable.** `tests/conftest.py` is a `nostos`
    (weave-os) conftest; four modules fail at import time without sibling
    repositories. CI runs `compileall` + `verify.py` only — it never runs pytest,
    `--check` or `--selftest`, so failures 3, 4, 10 and the decoder mismatches are
    invisible to CI.
12. **Unrelated material.** `atomic_printer_chain/` (54 files) is a manufacturing
    study with no import edge to QIS; it is part of the export slice but not of
    this subsystem.

## Cross-repository dependencies

Code paths that integrate with other subsystems expect sibling checkouts
(`../weave-os`, `../weave-rtl`, …). The strongest edges, measured by non-local
imports, are `weave_summer_os` (52 imports), `nostos` (10, weave-os),
`papercrane` (8, weave-neuro), `tunneling_closed_loop` (5, weave-quantum),
`dual_domain_bridge` (4, weave-neuro), plus `global_toolchain_adapter`,
`crane_self_ref_emergence`, `global_qis_os_crane`, `global_moe_physical_router`,
`game_pipeline`, `full_chip_100k_integration`, `h100_comparison`,
`rtl_python_cosim`, `qtm_adaptive_quant`, `emram_unified_pool`,
`physical_detail_engine`, `performance_evaluator`, `pcu_definition`.

See [DEPENDENCIES.md](DEPENDENCIES.md) for the full matrix and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the per-file import evidence.

## Provenance and license

This tree was extracted from the WeaveSummer monorepo at commit
`a68ec4a0ce57ee1e455592095faafa563aa9da41` on 2026-11-24. `PROVENANCE.json`
pins 332 files by SHA-256 and original path; `python verify.py` re-hashes them.
The two review documents (`README.md`, `docs/*.md`) are hand-written after export
and are intentionally **not** in `PROVENANCE.json`, so they can be corrected
without invalidating the fixture hashes.

Excluded by rule: build output, datasets and weights, waveform/synthesis
products, logs, vendored toolchains and secrets. The monorepo remains the
canonical integration tree.

MIT — see [LICENSE](LICENSE). The v1.0 specification text carries its own
licensing statement in §15.2 of [qis_spec/QIS-1_v1.0_spec.md](qis_spec/QIS-1_v1.0_spec.md).

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — module map, pipelines, byte
  layouts, data flow, test seams, cross-repo edges.
- [docs/REVIEW.md](docs/REVIEW.md) — review method, command ledger, findings,
  readiness verdict.
- [qis_spec/README.md](qis_spec/README.md) — v1.0 spec build instructions.
- [qis_perf/README.md](qis_perf/README.md) — performance analyser usage.
- [DEPENDENCIES.md](DEPENDENCIES.md) — sibling repository matrix.
- [CONTRIBUTING.md](CONTRIBUTING.md) — contribution rules; [SECURITY.md](SECURITY.md) — security policy.