# QIS-1 Instruction Set & Encoding

[![CI](https://github.com/yuhang997613/qis-isa/actions/workflows/ci.yml/badge.svg)](https://github.com/yuhang997613/qis-isa/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> One repository, one subproject — part of a [29-repository research portfolio](https://github.com/yuhang997613?tab=repositories).

QIS-1 is a variable-length instruction set for a wave-field / quantum hybrid
architecture. This repository is the **ISA definition and encoding snapshot** for
it: the v1.0 specification text, the opcode and encoding tables, the
encoder/decoder code (C++ and Python), the static ISA validators that audit those
tables, and the LLVM / GCC / PyTorch backend material that consumes them.

It is an **exported source snapshot**, not a buildable toolchain. `python verify.py`
turns green, as do four of the five root validators, the LTO audit, and the Python
reference scripts — but no C++ in this repository has ever been compiled here,
because the LLVM TableGen layer it depends on was not exported. Read
[Limitations](#limitations) before trusting any encoding number; read
[the review](docs/REVIEW.md) for the evidence.

| | |
|---|---|
| Export | 127 files, 1,119,535 bytes (`PROVENANCE.json`) |
| Source | WeaveSummer monorepo, commit `a68ec4a0ce57ee1e455592095faafa563aa9da41` |
| Exported | 2026-11-25T00:47:50+0800 (`PROVENANCE.json`) |
| Git | single commit `aee927a` — *chore: import qis-isa from WeaveSummer monorepo* |
| License | MIT (`LICENSE`) |

## What this is

Five things live here, and they are at different levels of maturity:

1. **A spec** — [qis_spec/QIS-1_v1.0_spec.md](qis_spec/QIS-1_v1.0_spec.md): 18
   instructions in 5 families, 48-bit eMRAM addressing, a 5-stage QSL→QIS
   compilation model, register conventions, memory model, error codes. Frozen at
   v1.0 (2026-06-21) and explicitly labelled a historical release by a banner at
   the top of the file.
2. **Encoding tables** — [qis_llvm_backend/QISWaveEncoding.h](qis_llvm_backend/QISWaveEncoding.h):
   39 opcodes, 8 funct3 values, 8 funct7 values, 7 fixup kinds, and a 50-entry
   mnemonic table for the *later, larger* QISWave extension. This is not the v1.0
   table (see [ISA at a glance](#isa-at-a-glance)).
3. **Encoder / decoder code** — R/I/S/B/J/U field packers in the same header, the
   `MCCodeEmitter`, `AsmPrinter` and `Disassembler` implementations beside it, plus
   a dependency-free Python reference emitter in
   [llvm_qis_backend/qis_llvm_emitter/instr_emitter.py](llvm_qis_backend/qis_llvm_emitter/instr_emitter.py).
4. **Static validators** — Python programs that read the C++ as *text* and assert
   that classes, methods, opcodes, fixups and test sections are present. They are
   structural completeness checkers, not simulators, and they score themselves
   (`100/100`).
5. **Backend material** — a 65-file LLVM target implementation
   (`qis_llvm_backend/`), a TableGen/Clang patch (`llvm_qis_backend/`), a GCC
   machine-description patch (`gcc_qis_backend/`), a standalone Rust target sketch
   (`wop-llvm/`), and PyTorch operator shims (`qis_pytorch_backend/`).

## Why

The v1.0 spec states the design goal (`QIS-1_v1.0_spec.md` §1.2): fuse wave-field
and quantum primitives into one instruction set, encode them densely, address one
flat eMRAM space with no cache hierarchy, and decouple software from hardware
through 8 `CraneVariant` profiles. The repository exists to make the parts of that
claim that can be written down — opcodes, field layouts, latency numbers,
compiler integration points — reviewable and machine-checkable, separately from
the RTL and the runtime that implement them.

## Feature list

Every item names the file that carries it.

| Feature | Where | Verified here? |
|---|---|---|
| v1.0 normative spec (Markdown + rendered HTML) | `qis_spec/QIS-1_v1.0_spec.md`, `.html` | file present; HTML rebuild exits 0 |
| Multi-format spec build (pandoc; fpdf fallback) | `qis_spec/qis_spec_build.py` | `--format html` exits 0 (38.0 KB output) |
| Spec-build contract tests | `tests_qis_spec/test_qis_spec_build.py` | **not run** (pytest broken in this env, see Limitations) |
| Opcode / funct3 / funct7 / fixup tables | `qis_llvm_backend/QISWaveEncoding.h` | counted: 39 / 8 / 8 / 7, 50 mnemonics |
| R,I,S,B,J,U encoders + barrier/HLT specials | `qis_llvm_backend/QISWaveEncoding.h` | transcribed and exercised in `docs/REVIEW.md` F3 |
| MCInst lowering, binary emit, asm print, disassemble | `qis_llvm_backend/QISWaveMC*.cpp`, `QISWaveAsmPrinter.cpp`, `QISWaveDisassembler.cpp` | static validator exits 0; never compiled |
| SelectionDAG lowering + pattern ISel | `QISWaveISelLowering.cpp`, `QISWaveISelDAGToDAG.cpp` | static validator exits 0; never compiled |
| Register allocator (GPR/PSI/ACC, hint + spill) | `QISWaveRegisterAllocator.cpp` | static validator exits 0 |
| ELF writer/reader, linker, GC sections, LTO/ThinLTO | `QISWaveELF*.cpp`, `QISWaveLinker.cpp`, `QISWaveGCSections.cpp`, `QISWaveLTO*.cpp` | linker + LTO validators exit 0 |
| JIT + executable-memory loader, runtime stub, linker script | `QISWaveJIT*.cpp`, `loader.c`, `runtime_stub.c`, `qiswave.ld` | file counts checked by validators only |
| LLVM TableGen ISel audit | `qis_llvm_backend/validate_tablegen.py` | **exits 1** — `QISWave.td` missing |
| Python reference ISel pattern model (15 patterns) | `qis_llvm_backend/isel_patterns.py` | exits 0, 15/15 |
| Python assembler → `.qis2` writer | `llvm_qis_backend/qis_llvm_emitter/instr_emitter.py` | imports exit 0; demo **exits 1** |
| LLVM IR → QIS pattern matcher | `llvm_qis_backend/qis_llvm_emitter/pattern_match.py` | imports exit 0 |
| GCC machine description + expander hooks | `gcc_qis_backend/gcc/config/riscv/riscv-qiswave.{md,h,c}` | demo exits 0; 18 UNSPECs counted |
| GCC peephole reference (mul→MAC folding) | `gcc_qis_backend/qis_gcc_emitter/peephole.py` | imports exit 0, 2 rewrites shown by demo |
| POP 3-bit sub-opcode map (8 slots, 10 composites) | `qis_llvm_backend/pop_isa_map.py` | imports exit 0 |
| End-to-end QSL→QIS2 model (42 checks) | `qis_llvm_backend/test_qsl_to_qis2_e2e.py` | exits 0, 42/42 |
| Rust standalone target sketch | `wop-llvm/` | `cargo test --offline`: 9 passed |
| PyTorch operator shims (`qwt`, `qft`, `qq`, `qent`, …) | `qis_pytorch_backend/qis_ops.py` | imports exit 0 (torch present) |
| Provenance hash gate + Python compile + link check | `verify.py`, `PROVENANCE.json` | exits 0 (`PASS`) |

## ISA at a glance

### A. The v1.0 table — 18 instructions, 5 families

Source: `qis_spec/QIS-1_v1.0_spec.md` §2.1–2.2. Opcodes are 8-bit; latency in cycles.

| Family | Instr | Opcode | Lat | Semantics (spec wording) |
|---|---|---|---:|---|
| QOP | `QQ` | 0x00 | 3 | quantum quaternary op |
| QOP | `QFT` | 0x04 | 8 | 8-point quantum Fourier transform |
| QOP | `QWT` | 0x08 | 6 | `rd = (rs1 XOR (rs1>>1)) * 0x45` |
| QOP | `QENT` | 0x0C | 2 | `rd = rs1 XOR rs2` (Bell-pair base) |
| WOP | `WCONV` | 0x10 | 4 | 1-D convolution (3-tap default) |
| WOP | `WATT` | 0x14 | 8 | `softmax(Q·K*/√d)·V` |
| WOP | `WPOOL` | 0x18 | 3 | pooling, mode 0=MAX 1=AVG 2=MIN |
| WOP | `WNORM` | 0x1C | 2 | L2 normalisation |
| MOP | `MSP` | 0x20 | 5 | MoE shard pool |
| MOP | `MRT` | 0x24 | 4 | `rd = ((rs1 % 8) << 8) \| imm` |
| MOP | `MAC` | 0x28 | 12 | `acc += rs1*rs2` |
| MOP | `MMA` | 0x2C | 16 | `acc += (rs1*rs2)*imm` |
| TOP | `TTC` | 0x30 | 6 | tunnelling time window |
| TOP | `QTM` | 0x34 | 10 | tunnelling measurement |
| TOP | `QTUNN` | 0x38 | 8 | cross-tier eMRAM read/write |
| SYS | `BARRIER` | 0xF0 | 1 | cross-PCU barrier |
| SYS | `NOP` | 0xF4 | 1 | no operation |
| SYS | `HLT` | 0xF8 | 1 | halt |

The spec's own §2.3 and Appendix A describe a 4–1032-bit variable-length format
(2-bit prefix → family). **No encoder in this repository implements that format**;
every encoder here produces exactly one 32-bit word (see
[ARCHITECTURE](docs/ARCHITECTURE.md#invariants)).

### B. The QISWave table — 39 opcodes, the larger extension

Source: `qis_llvm_backend/QISWaveEncoding.h`. This is the table the C++ backend and
its validators actually use. Blocks:

| Opcode block | Meaning |
|---|---|
| `0x00` | `NOP` |
| `0x10–0x13` | `QWT` `QQT` `QFT` `QRD` (QOP) |
| `0x20–0x23` | `WCONV` `WATT` `WPOOL` `WMIX` (WOP) |
| `0x30–0x37` | `MRT` `MQA` `MMV` `MCL` `MCONV2D` `MPOOL2D` `MNORM2D` `MCPY` (MOP) |
| `0x40–0x43` | `TTC` `TMR` `TQC` `SYS` (TOP) |
| `0x50–0x51` | `BARRIER` `FENCE` |
| `0x60–0x66` | `RET` `CALL` `JAL` `BEQ` `BNE` `BLT` `BGE` |
| `0x70–0x75` | `LW` `SW` `LH` `SH` `LB` `SB` |
| `0x80–0x81` | `LUI` `AUIPC` |
| `0xFF` | `HLT` (emitted as the full-word signature `0xFFFFFFFF`) |

Field layout used by `encodeR` and by `decodeR` (they agree):

```
bits  0..7   opcode (8)      bits 16..20  rs1 (5)
bits  8..10  funct3 (3)      bits 21..25  rd  (5)
bits 11..15  rs2 (5)         bits 26..29  funct7 (4)
bits 30..31  opcode[1:0] duplicated
```

Register fields are 5 bits: GPR `0–31`, PSI `32–47`, `ACC = 48`
(`QISWaveEncoding.h` `REG_GPR_BASE`/`REG_PSI_BASE`/`REG_ACC`).

### C. Three encodings disagree — deliberately or not

The same mnemonic has different opcodes depending on which file you read. This is
the single most important fact in the repository.

| Mnemonic | v1.0 spec | `QISWaveEncoding.h` | `instr_emitter.Op` |
|---|---|---|---|
| `QQ` | 0x00 | — (no such opcode) | 0x00 |
| `QFT` | 0x04 | 0x12 | 0x04 |
| `QWT` | 0x08 | 0x10 | 0x08 |
| `QENT` | 0x0C | — | 0x0C |
| `WCONV` | 0x10 | 0x20 | 0x10 |
| `WATT` | 0x14 | 0x21 | 0x14 |
| `NOP` | 0xF4 | 0x00 | 0xF1 |
| `HLT` | 0xF8 | 0xFF | 0xFF |
| `BARRIER` | 0xF0 | 0x50 | 0xF0 |

The QISWave table also *borrows* opcode space for base integer arithmetic:
`add` is emitted as `OP_QWT` with `funct7=F7_NORMAL` while `qwt` is `OP_QWT` with
`funct7=F7_QIS` — the two are distinguished by funct7 alone (50-entry
`MNEMONIC_TABLE`).

`QISWAVE_EMIT_DESIGN.md` §3.1 reproduces the QISWave block allocation (it agrees
with the header) but stops at `0xFF`, omitting the `0x50`, `0x60–0x66`, `0x70–0x75`
and `0x80–0x81` blocks; its §2 bit-layout diagrams also disagree with the
implementation, and its §5 fixup table lists 7-bit offsets that do not match the
`FixupKind` enum's offsets.

Bottom line: **there is no single SSOT for opcode numbers inside this
repository.** The external SSOT the files point at — `qis_rtl/qis_pkg.vh` and
`docs/QIS_ISA_SPEC.md` — is referenced 19 and 3 times but not exported here.

## Implementation map (file → role)

Root-level tools:

| File | Role |
|---|---|
| `verify.py` | Self-check gate: PROVENANCE hashes, `py_compile` every `.py`, root-README relative links |
| `qis_isel_validate.py` | Phase-3 static audit: 17 files, 8 target classes, 10 lowering fns, 11 select fns, i64 coverage |
| `qis_ra_validate.py` | Phase-4 static audit: allocator method/hint/spill surface, 3 TM hooks, 11 inline tests |
| `qis_emit_validate.py` | Phase-5 static audit: emitter/printer/disassembler, 24 opcodes, 7 funct3, 8 funct7, 7 fixups, 17 asm sections |
| `qis_linker_validate.py` | Phase-6 static audit: ELF writer/reader, linker, 11 relocations, 20 linker-script symbols, loader |
| `qis_llvm_validate.py` | TableGen audit — **currently exits 1** (`QISWaveInstrInfo.td` missing) |
| `qis_patches.py` | Runtime monkey-patch layer for *monorepo* modules (`dual_domain_bridge`); not ISA code |
| `perf_report.json`, `verify_integration_report.json` | Orphaned data (PCU-chip perf report; desktop-GUI integration report). Nothing in this repo reads them |

`qis_spec/` — the published standard:

| File | Role |
|---|---|
| `QIS-1_v1.0_spec.md` | Normative text: 16 sections + 3 appendices |
| `QIS-1_v1.0_spec.html` | Rendered snapshot (37.5 KB) |
| `qis_spec_build.py` | pandoc/fpdf multi-format builder with CLI (`--format`, `--output-dir`) |
| `qis_spec.css` | HTML styling |
| `README.md` | Chinese build/asset notes **and the v3.3 status banner** |

`qis_llvm_backend/` — the LLVM target implementation (65 files):

| Group | Files | Role |
|---|---|---|
| Common | `QISWave.h` | SDNode namespace, forward decls; includes the *generated* `IntrinsicsQISWave.h` |
| Subtarget | `QISWaveSubtarget.{h,cpp}` | `-mattr` parsing, CPU model |
| TargetMachine | `QISWaveTargetMachine.{h,cpp}` | pass pipeline registration |
| InstrInfo / RegInfo / Frame | `QISWaveInstrInfo.*`, `QISWaveRegisterInfo.*`, `QISWaveFrameLowering.*` | copy/load/store, branch analysis, 3 register classes (4 `addRegisterClass` calls) |
| ISel | `QISWaveISelLowering.{h,cpp}`, `QISWaveISelDAGToDAG.cpp` | i64→i32 splitting, complex→PSI, QIS intrinsics, 11 `Select*` fns |
| RegAlloc | `QISWaveRegisterAllocator.{h,cpp}` | live intervals, hint propagation, priority greedy, spill/split |
| Emit | `QISWaveEncoding.h`, `QISWaveMCInstLower.cpp`, `QISWaveMCCodeEmitter.cpp`, `QISWaveAsmPrinter.cpp`, `QISWaveDisassembler.cpp` | MCInst→32-bit word, `.s` text, reverse decode |
| ELF/link | `QISWaveELFObject{Writer,Reader}.cpp`, `QISWaveELFSymbolParser.cpp`, `QISWaveLinker.cpp`, `QISWaveGCSections.cpp` | section merge, symbol resolve, 11 relocations, `--gc-sections` |
| LTO | `QISWaveLTO.{h,cpp}`, `QISWaveLTOReal.*`, `QISWaveThinLTO.*` | cross-module inline, DCE, constant propagation |
| Runtime | `QISWaveJIT.cpp`, `QISWaveJITExec.cpp`, `jit_api.c`, `loader.c`, `runtime_stub.c`, `qiswave.ld` | in-memory link + execute; `.qis2`/ELF loader; `_start`, BSS/data init |
| Python models | `isel_patterns.py`, `pop_isa_map.py`, `validate_tablegen.py`, `qis_lto_validate.py`, `test_qsl_to_qis2_e2e.py` | reference ISel, POP sub-opcode map, TableGen audit, LTO audit, 42-check e2e model |
| Fixtures | `emit_test.s`, `legal_test.c`, `ra_test.c`, `lto_test.s` | inputs the validators grep for |
| Design docs | `QISWAVE_EMIT_DESIGN.md`, `..._LINKER_...`, `..._LTO_...`, `..._REGALLOC_...`, `QIS_LLVM_LEGEND_PLAN.md` | phase-by-phase design + roadmap |

`llvm_qis_backend/` — TableGen/Clang patch + Python emitter. `RISCV/` holds only
`RISCVSubtargetXqiswave.{h,cpp}`; `qis_llvm_emitter/` holds the parser, assembler,
QIS2 writer and pattern matcher; `tests/test_emit.py` covers them.

`gcc_qis_backend/` — `gcc/config/riscv/riscv-qiswave.{md,h,c}` (machine description,
UNSPEC enum, expander hooks) plus `qis_gcc_emitter/peephole.py` (mul+add→MAC,
redundant-add elimination, QWT sequence folding) and `tests/test_peephole.py`.

`wop-llvm/` — an independent Rust implementation of the same pipeline
(`target.rs`, `registers.rs`, `inst_sel.rs`, `reg_alloc.rs`, `code_emitter.rs`,
`asm_printer.rs`, `pass_manager.rs`, `verify.rs`); 13 files, no dependencies,
9 unit tests.

`qis_pytorch_backend/` — `qis_ops.py` (torch implementations of the QIS ALU
operations) and `qis_resnet_mnist.py` (end-to-end demo model).

`tests/`, `tests_joint/`, `tests_qis_spec/` — three pytest trees. Only
`tests_qis_spec/` targets code that exists in this repository;
`tests/` and `tests_joint/` import monorepo modules (`qsl_compiler_v2`,
`nostos.*`, `weave_summer_os.*`, `papercrane.*`) that were not exported.

See [docs/LAYOUT.md](docs/LAYOUT.md) for the "where does new code go" rules.

## Quick start (verified commands)

Python 3.13.5, Windows host, run from the repository root. Every **check** below was
executed for this README and its exit code is the observed one. Setup lines (`cp`,
`cd`, and `<tmpdir>` placeholders) are illustrative, not separate evidence.

```bash
python verify.py                     # exit 0  -> ok provenance / ok python-compile / ok readme-links / PASS
python qis_isel_validate.py          # exit 0  -> 40/40, Phase 3 complete
python qis_emit_validate.py          # exit 0  -> 158/158, Phase 5 complete
python qis_ra_validate.py            # exit 0  -> 40/40, Phase 4 complete
python qis_linker_validate.py        # exit 0  -> 93/93, Phase 6 complete
python qis_llvm_backend/isel_patterns.py        # exit 0 -> 15/15 patterns
python qis_llvm_backend/qis_lto_validate.py     # exit 0 -> 12/12, Phase 7
python qis_llvm_backend/test_qsl_to_qis2_e2e.py # exit 0 -> 42/42 checks
```

Library smoke tests:

```bash
python -c "import qis_spec.qis_spec_build"                       # exit 0
python -c "import llvm_qis_backend.qis_llvm_emitter.instr_emitter" # exit 0
python -c "import gcc_qis_backend.qis_gcc_emitter.peephole"      # exit 0
```

Rebuild the spec document somewhere harmless (the run below used `%TEMP%\qis_spec_out`
on this host; use any path outside the repository):

```bash
python qis_spec/qis_spec_build.py --format html --output-dir <tmpdir>
# exit 0 -> QIS-1_v1.0_spec.html (38.0 KB); pandoc is present here, but only HTML was run
```

Build the Rust sketch — in a **standalone copy** of `wop-llvm/`, because the parent
WeaveSummer directory is a cargo workspace that does not list this crate (running
cargo in place exits 101 with "current package believes it's in a workspace when it's
not"):

```bash
cp -r wop-llvm <tmpdir>/wop-llvm && cd <tmpdir>/wop-llvm
cargo test --offline                    # exit 0 -> 9 passed
```

**Do not** expect these to work: `python qis_llvm_validate.py` (exit 1),
`python qis_llvm_backend/validate_tablegen.py` (exit 1),
`python -m llvm_qis_backend.qis_llvm_emitter.demo` (exit 1), `pytest` (see
[Tests & status](#tests--status)). The full matrix, with reasons, is in
[docs/REVIEW.md](docs/REVIEW.md).

## Application scenarios

| You want to… | Use | Reality check |
|---|---|---|
| Read the QIS-1 standard as published | `qis_spec/QIS-1_v1.0_spec.md` / `.html` | v1.0 historical text; the current ISA is described elsewhere (v3.3 banner) |
| Quote opcode/latency numbers | v1.0 table (Section A above) for the standard; `QISWaveEncoding.h` for the backend | the two disagree — say which one you mean |
| Assemble a few instructions to `.qis2` bytes without any toolchain | `llvm_qis_backend.qis_llvm_emitter` (`QISAsmParser` → `QIS2Writer`) | 6-bit-truncating legacy encoding; `BARRIER` and `HLT` do not survive a round trip |
| Prototype a compiler pass against the ISA model | `qis_llvm_backend/isel_patterns.py`, `pop_isa_map.py` | pure-Python, self-checking, no LLVM needed |
| Track LLVM-backend completeness | the four green root validators plus `qis_lto_validate.py` | they check presence/shape, not correctness — 100/100 is not "it compiles" |
| Carry the LLVM/GCC patches into a real toolchain | `qis_llvm_backend/`, `llvm_qis_backend/`, `gcc_qis_backend/` | the generated TableGen files must be reconstructed first |
| Write kernels against QIS semantics in PyTorch | `qis_pytorch_backend/qis_ops.py` | torch is an external dependency; import verified |
| Audit or review the ISA surface | this file, [ARCHITECTURE](docs/ARCHITECTURE.md), [REVIEW](docs/REVIEW.md) | — |

## Tests & status

Observed on 2026-11-25, Python 3.13.5, from the repository root.

| Command | Exit | Observed |
|---|---:|---|
| `python verify.py` | **0** | `ok provenance`, `ok python-compile`, `ok readme-links`, `PASS` |
| `python qis_isel_validate.py` | **0** | 40/40 = 100/100; one `[MISS] IntrinsicsQISWave.td 缺失` |
| `python qis_emit_validate.py` | **0** | 158/158 = 100/100; 24 opcodes, 50 mnemonics |
| `python qis_ra_validate.py` | **0** | 40/40 = 100/100 |
| `python qis_linker_validate.py` | **0** | 93/93 = 100/100 |
| `python qis_llvm_validate.py` | **1** | `FileNotFoundError: qis_llvm_backend/QISWaveInstrInfo.td` |
| `python qis_llvm_backend/validate_tablegen.py` | **1** | `[FAIL] 主 TableGen 文件: QISWave.td 不存在` |
| `python qis_llvm_backend/isel_patterns.py` | **0** | 15/15 patterns, all families 100% covered |
| `python qis_llvm_backend/qis_lto_validate.py` | **0** | 12 passed, 0 failed, 100.0% |
| `python qis_llvm_backend/test_qsl_to_qis2_e2e.py` | **0** | 42/42, 33 distinct opcodes exercised |
| `python -m llvm_qis_backend.qis_llvm_emitter.demo` | **1** | `SyntaxError: Line 2: '# QIS 汇编: …' -> Cannot parse` |
| `python -m gcc_qis_backend.qis_gcc_emitter.demo` | **0** | 2 peephole rewrites (`mul+add → MAC`) |
| `python qis_spec/qis_spec_build.py --format html --output-dir %TEMP%` | **0** | HTML 38.0 KB |
| `cargo test --offline` (`wop-llvm`, clean copy) | **0** | 9 passed |
| `python -m pytest tests_qis_spec` | **2** | collection error — see note |
| `python -m pytest <trivial 1-assert test in %TEMP%>` | **2** | *same* collection error |

The last two rows matter together: pytest fails identically on a one-line trivial
test outside the repository, so the `2` is an environment defect, not a repository
defect. Separately, `tests/` and `tests_joint/` could not pass anywhere — they
import monorepo modules that are not in this export. Neither tree is wired into
CI.

CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs exactly the green
rows above: `verify.py`, the four static validators that are green, the three
self-checking scripts, the import smoke tests, and `cargo test` for `wop-llvm`
(in its own job, because cargo refuses to build inside a foreign workspace). It
deliberately does not run the red rows — a red check that cannot be made green
inside this repository would only teach the next reader to ignore CI.

## Limitations

1. **The LLVM target cannot be built from this repository.** There are **zero**
   `.td` files and no `CMakeLists.txt`. `QISWave.h` includes
   `llvm/IR/IntrinsicsQISWave.h`; `QISWaveInstrInfo.cpp` references
   `QISWave::ADD`, `QISWave::WCONV_RR`, `QISWave::GPRRegClass`,
   `QISWave::JALR`, `QISWave::COPY_TO_PSI` — all TableGen-generated symbols. Two
   validators (`qis_llvm_validate.py`, `validate_tablegen.py`) fail for exactly
   this reason.
2. **No C++ here has been compiled.** The validators are text audits. Encoding
   behaviour described in [REVIEW](docs/REVIEW.md) comes from transcribing the
   field arithmetic into Python and exercising it, not from running the backend.
3. **The shared encoders corrupt immediates.** `encodeI` places the 12-bit
   immediate at bits 11–22, overlapping `rd` (16–20) and `rs1` (21–22);
   `encodeS` overlaps `funct3`; `encodeB` overlaps `funct3`; `encodeJ` overlaps
   `rd`. Round-trip of `addi r3,r5,0x123` decodes as `rd=11, imm=0xA`. `encodeU`
   is never reached: `LUI`/`AUIPC` are dispatched to `encodeR`, so their immediate
   is dropped entirely.
4. **`NOP` emits `0x00000013`**, a RISC-V `ADDI x0,x0,0` word. Under this
   repository's own opcode table `0x13` is `OP_QRD`, so the emitted NOP
   disassembles as `OR`.
5. **PSI register numbering contradicts itself.** `encodePSI()` maps `P0..P15` to
   `32..47`; `MCCodeEmitter::encodePhysReg()` maps them to `0..15`; the decoder
   reads `0..31` as GPR. A PSI register therefore round-trips into a GPR.
6. **The Python emitter is lossy by construction.** It stores a 6-bit opcode, so
   `BARRIER (0xF0)` encodes to `0x30` and decodes as `TTC`, and `HLT (0xFF)`
   encodes to `0x3F` and decodes as `NOP`. Immediate range checking is vacuous
   (`0 <= (imm & 0x3FFF)` is always true), so `0x4000` silently becomes `0`.
   The module docstring's claim of a "default 8-bit" path is not implemented.
7. **The flagship demo is broken** (`python -m …demo` → `SyntaxError`), because
   `demo.py` writes `#` comments that `QISAsmParser` does not strip.
8. **Version drift is pervasive.** Instruction counts found in this repository:
   18 (v1.0 spec), 18 declared / "27" claimed (GCC header), 20
   (`QIS_LLVM_LEGEND_PLAN.md`), 23 (`perf_report.json`), 39 opcodes / 50 mnemonics
   / 43 `Op` members (code), "45" (v3.3 banner). Version labels found: v1.0, v3.0,
   v3.3, v3.4.
9. **`tests/` and `tests_joint/` are not self-contained** — 51 matching lines
   reference `weave_summer_os`, 21 `nostos`, 17 `qsl_compiler*`, none exported.
10. **Nested READMEs describe files that do not exist** (`RISCVInstrInfoXqiswave.td`,
    `RISCVRegisterInfoXqiswave.td`, `riscv-qiswave-c.c`, `qis_formal/QIS_Formal.v`,
    `qis_debugger.py`, `qis_spec/metadata.xml`, spec `.pdf`/`.epub`/`.docx`).
    `verify.py` only link-checks the root README, so none of this is caught.
11. **Two orphaned root JSONs** (`perf_report.json`, `verify_integration_report.json`)
    are valid JSON but describe a chip performance run and a desktop GUI run; no
    file in the repository reads them. They are hash-gated, so they cannot be
    removed without re-exporting.
12. **The variable-length encoding of the spec is unimplemented**, and the
    v3.3 "fixed 4 B + 0x80 wide two-word" scheme the banner points at is not in
    this export either.

## Provenance & license

`PROVENANCE.json` records, for all 127 files, the monorepo source path, the source
SHA-256 and the export SHA-256. `verify.py` re-hashes every listed file (text files
are normalised CRLF→LF before hashing, so the gate is line-ending agnostic) and
fails on any drift. Editing a hash-gated file breaks the gate; the documentation
files (`README.md`, `docs/*.md`), `Makefile` and `.github/workflows/*.yml` are
deliberately *not* listed and may be edited.

The repository ships under MIT — see [LICENSE](LICENSE) ("Copyright (c) 2026 Weave
Summer"). `qis_spec/QIS-1_v1.0_spec.md` §15.2 describes a mixed licensing strategy
for the wider project (CC-BY spec document, Apache-2.0 reference implementation, MIT
test suite); that is a statement about the project's plans, not the terms of this
checkout.
