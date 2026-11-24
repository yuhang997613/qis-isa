# Architecture — QIS-1 Instruction Set & Encoding

This document describes how the pieces of this repository fit together: what
compiles, what is only text, which invariants hold across the parts, where the
seams for extension are, and which repositories consume the output.

The short version: there are **three independent implementations of the same ISA**
in the tree (a C++ LLVM target, a Python reference emitter, and a Rust sketch),
**one published specification** that predates all three, and **one set of static
validators** that checks the C++ for completeness by reading it as text. They do
not share a definition of the opcode space. That is the architecture's defining
property and its main risk.

## Component map

| Layer | Component | Files | Consumes | Produces | State |
|---|---|---|---|---|---|
| L0 Spec | Published standard v1.0 | `qis_spec/QIS-1_v1.0_spec.md`, `.html` | — | 18-instruction table, memory model, ABI | Frozen 2026-06-21; banner says superseded by v3.3 |
| L0 Spec | Spec build tool | `qis_spec/qis_spec_build.py` | pandoc / fpdf2 | `.html` `.epub` `.docx` `.pdf` | `--format html` verified (exit 0) |
| L1 Encoding | Opcode + field + fixup tables | `qis_llvm_backend/QISWaveEncoding.h` | (hand-written) | 39 opcodes, 8 funct3, 8 funct7, 7 fixups, 50 mnemonics | Compiled by nothing in this repo |
| L2 LLVM target | Subtarget / TargetMachine | `QISWaveSubtarget.*`, `QISWaveTargetMachine.*` | L1 | pass pipeline, `-mattr` parsing | Text only; needs generated `.inc` |
| L2 LLVM target | InstrInfo / RegInfo / FrameLowering | `QISWaveInstrInfo.*`, `QISWaveRegisterInfo.*`, `QISWaveFrameLowering.*` | L1 | copy/load/store, branch analysis, 3 register classes | Text only |
| L2 LLVM target | ISel | `QISWaveISelLowering.*`, `QISWaveISelDAGToDAG.cpp` | L1, generated `.td` | MachineInstr from SelectionDAG | Text only; `IntrinsicsQISWave.td` missing |
| L2 LLVM target | RegAlloc | `QISWaveRegisterAllocator.*` | L2 ISel output | allocated MachineInstr | Text only |
| L2 LLVM target | Emit | `QISWaveMCInstLower.cpp`, `QISWaveMCCodeEmitter.cpp`, `QISWaveAsmPrinter.cpp`, `QISWaveDisassembler.cpp` | L1 | 4-byte words, `.s` text, MCInst | Text only; encoders defective (see REVIEW F3–F5) |
| L2 LLVM target | ELF / link / LTO | `QISWaveELFObject*`, `QISWaveELFSymbolParser`, `QISWaveLinker`, `QISWaveGCSections`, `QISWaveLTO*`, `QISWaveThinLTO` | L2 Emit | `.o`, linked image | Text only |
| L2 LLVM target | Runtime | `QISWaveJIT.cpp`, `QISWaveJITExec.cpp`, `jit_api.c`, `loader.c`, `runtime_stub.c`, `qiswave.ld` | linked image | execution | C compilable in principle; never built here |
| L3 Python reference | Assembler + QIS2 writer | `llvm_qis_backend/qis_llvm_emitter/instr_emitter.py` | its own `Op` enum | `.qis2` bytes | Runs; lossy (REVIEW F6) |
| L3 Python reference | ISel pattern model | `qis_llvm_backend/isel_patterns.py` | its own pattern table | matched instructions | Runs, 15/15 |
| L3 Python reference | POP sub-opcode map | `qis_llvm_backend/pop_isa_map.py` | 7-bit POP base + 3-bit sub-op | encode/decode + self-test | Runs |
| L3 Python reference | E2E QSL→QIS2 model | `qis_llvm_backend/test_qsl_to_qis2_e2e.py` | own op set | 42 assertions | Runs, 42/42 |
| L4 Backend shims | TableGen/Clang patch | `llvm_qis_backend/RISCV/`, `llvm_qis_backend/clang/` | LLVM source tree | subtarget + feature name | 3 of 5 advertised files present |
| L4 Backend shims | GCC machine description | `gcc_qis_backend/gcc/config/riscv/riscv-qiswave.{md,h,c}` | GCC RISC-V port | RTL patterns, expander hooks | 18 UNSPECs; header claims 27 |
| L4 Backend shims | GCC peephole model | `gcc_qis_backend/qis_gcc_emitter/peephole.py` | instruction list | rewritten list | Runs, demo exit 0 |
| L4 Backend shims | Rust target sketch | `wop-llvm/src/*.rs` (13 files) | own LLIR | asm / code / verify | `cargo test`: 9 passed |
| L4 Backend shims | PyTorch ops | `qis_pytorch_backend/qis_ops.py`, `qis_resnet_mnist.py` | torch | tensor ops | Imports (torch present) |
| L5 Audit | Static validators | `qis_isel_validate.py`, `qis_emit_validate.py`, `qis_ra_validate.py`, `qis_linker_validate.py`, `qis_llvm_validate.py` | L2 text | score + PASS/FAIL | 4 green, 1 red |
| L5 Audit | Backend audits | `qis_llvm_backend/validate_tablegen.py`, `qis_lto_validate.py` | L2 text | score + PASS/FAIL | 1 red, 1 green |
| L6 Gate | Repository self-check | `verify.py`, `PROVENANCE.json` | all files | PASS/FAIL + hash gate | Green |

## Encoding pipeline

The intended C++ path, left to right. Every arrow after L2 is real code in this
repository; the L2 entry point is not buildable here because the generated
TableGen `.inc` files are absent.

```
LLVM IR
  │  (llvm_qis_backend/RISCV/RISCVSubtargetXqiswave.{h,cpp} declares the target)
  ▼
SelectionDAG
  │  QISWaveISelLowering.cpp   — i64 → i32 split, complex → PSI, intrinsics
  ▼
DAG-to-DAG ISel
  │  QISWaveISelDAGToDAG.cpp   — 11 Select* functions (WCONV/WATT/WPOOL/WMIX/QWT/
  │                              MMV/MCONV2D/MQA/BARRIER/addr)
  ▼
MachineInstr  ──► QISWaveRegisterAllocator.cpp (live intervals, hints, spill)
  │              QISWaveFrameLowering.cpp / QISWaveInstrInfo.cpp (frame, branches)
  ▼
MCInst        ──► QISWaveMCInstLower.cpp (operand remapping)
  ▼
32-bit word   ──► QISWaveMCCodeEmitter.cpp ──► QISWave::encodeR/I/S/B/J/U (L1)
  │                4 bytes, little-endian, one word per instruction
  ├──► QISWaveAsmPrinter.cpp   → .s text
  ├──► QISWaveDisassembler.cpp → MCInst (reverse)
  ▼
ELF object    ──► QISWaveELFObjectWriter.cpp / QISWaveELFSymbolParser.cpp
  ▼
Linked image  ──► QISWaveLinker.cpp (+ QISWaveGCSections.cpp, 11 R_QISWAVE_* relocs)
  ▼
.qis2 / ELF   ──► loader.c (QIS2 header magic, ELF64)  ──┐
                  QISWaveJIT.cpp / QISWaveJITExec.cpp ──┴──► execution
```

The Python reference path is parallel and self-contained:

```
assembly text ──(QISAsmParser)──► QISInstruction list ──(QIS2Writer)──►
    b"QIS2" | u16 version | u32 count | u32 word × N
```

Its word layout is *not* the C++ layout: 6-bit opcode at `[5:0]`, 4-bit
`rd`/`rs1`/`rs2`, 14-bit immediate at `[31:18]`. The C++ path uses an 8-bit opcode
and 5-bit registers. The two cannot be mixed.

## Invariants

What the code actually guarantees, with the file that guarantees it.

1. **One word per instruction.** Every builder in `QISWaveEncoding.h` returns
   `uint32_t`; `QISWaveMCCodeEmitter::encodeInstruction` writes exactly four
   little-endian bytes. The spec's 4–1032-bit variable-length format
   (`QIS-1_v1.0_spec.md` §2.3, Appendix A.3) has **no implementation** here.
2. **Field placement for R-type** is self-consistent between encoder and
   decoder: `op[7:0]`, `funct3[10:8]`, `rs2[15:11]`, `rs1[20:16]`, `rd[25:21]`,
   `funct7[29:26]`. `encodeR` and `decodeR` agree; `encodeI/S/B/J` and their
   decoders do not (REVIEW F3).
3. **Register encoding is 5 bits with fixed base addresses**:
   `REG_GPR_BASE = 0`, `REG_PSI_BASE = 32`, `REG_ACC = 48`
   (`QISWaveEncoding.h`). The emitter's own `encodePhysReg` violates the PSI base
   (REVIEW F5), so this is a stated invariant, not a working one.
4. **HLT carries a full-word signature.** `encodeHLT()` returns
   `0xFFFFFF00 | OP_HLT = 0xFFFFFFFF`, and the decoder accepts either
   `Op == OP_HLT` or the all-ones word. NOP does *not*: it emits `0x00000013`,
   a RISC-V `ADDI x0,x0,0` (REVIEW F4).
5. **Register classes are exactly three**: `GPR` (32 × 32-bit), `PSI`
   (16 × 16-bit complex), `ACC` (1 × 64-bit) — `QISWaveRegisterAllocator.h`
   `QISRegClass`, `QISWaveRegisterInfo.h` hints, and the 4 `addRegisterClass`
   calls the ISel validator counts. The spec's §8.1 register file (`f0–f31` wave
   registers, `m0–m15` matrix, `v0–v7` vector, `STATE`) has **no counterpart** in
   the backend.
6. **Relocations are an 11-value closed set** `R_QISWAVE_*`
   (`QISWaveLinker.h`), verified by `qis_linker_validate.py`.
7. **Fixup kinds are an 8-value set** `fixup_qiswave_*` (`QISWaveEncoding.h`).
   The enum starts at 0, which collides with LLVM's `FK_NONE`; the cast to
   `MCFixupKind` in `QISWaveMCCodeEmitter.cpp` is therefore unsafe (source
   inspection; REVIEW F8).
8. **Hash gate.** `verify.py` requires all 127 `PROVENANCE.json` files to exist
   with matching SHA-256 (text normalised CRLF→LF). Any edit to a hash-gated file
   fails the gate. `README.md`, `docs/*.md`, `Makefile` and
   `.github/workflows/*.yml` are outside the gate by design.
9. **Python side imports cleanly.** `qis_spec.qis_spec_build`,
   `llvm_qis_backend.qis_llvm_emitter[.instr_emitter|.pattern_match]`,
   `gcc_qis_backend.qis_gcc_emitter[.peephole]` all import with exit 0, and the
   loose modules (`isel_patterns.py`, `pop_isa_map.py`, `validate_tablegen.py`,
   `qis_patches.py`) load via `importlib`. CI depends on this.

## Extension points

Where a change must land, in dependency order. This is the part of the document
to read before adding anything.

### Adding an instruction

| # | File | Change |
|---|---|---|
| 1 | external `qis_rtl/qis_pkg.vh` | the RTL SSOT opcode (not in this repo) |
| 2 | `qis_llvm_backend/QISWaveEncoding.h` | `enum OpCode`, `MNEMONIC_TABLE` row, `F3_`/`F7_` choice |
| 3 | `qis_llvm_backend/QISWaveMCCodeEmitter.cpp` | `switch (Opcode)` case → op/f3/f7 mapping |
| 4 | `qis_llvm_backend/QISWaveDisassembler.cpp` | `lookupLLVMOpcode` reverse mapping |
| 5 | `qis_llvm_backend/QISWaveInstrInfo.cpp` | copy/frame behaviour if the instruction touches registers |
| 6 | `qis_llvm_backend/QISWaveISelDAGToDAG.cpp` + `QISWaveISelLowering.h` | `Select<NAME>` + SDNode, if it is selectable |
| 7 | `llvm_qis_backend/qis_llvm_emitter/instr_emitter.py` | `Op` member + `LATENCY` entry (Python mirror) |
| 8 | `qis_llvm_backend/isel_patterns.py` | pattern entry, or the family coverage check drops below 100% |
| 9 | `qis_spec/QIS-1_v1.0_spec.md` | **do not** — v1.0 is frozen and hash-gated |
| 10 | `qis_emit_validate.py` / `qis_isel_validate.py` | extend the expected-name lists, or the new opcode is unchecked |

### Adding an encoding format

`QISWaveEncoding.h` (new `encodeX`) → `QISWaveMCCodeEmitter::getBinaryCodeForInstr`
dispatch on `F3` → `QISWaveDisassembler::getInstruction` dispatch on `F3` (both
switches must stay in lockstep) → `qis_emit_validate.py` method list.

### Adding or changing a backend

Each backend is a sibling top-level directory with its own `README.md`, its own
Python emitter package, and `tests/`. A new backend should also get a root-level
`*_validate.py` if it carries C++ that cannot be compiled here — that is the only
mechanical check this repository has. See [LAYOUT](LAYOUT.md).

### Adding a validator

Follow `qis_isel_validate.py`: locate `ROOT = Path(__file__).resolve().parent`, read
the C++ as text, print `[OK]`/`[MISS]` per file, print a score, exit non-zero only
on a hard failure. Two existing validators exit 1 because a missing file is a hard
failure for them — decide that policy deliberately, because a red validator in CI
is only acceptable if the missing input is genuinely optional.

### Changing CI

`.github/workflows/ci.yml` must contain only commands whose exit status has been
observed to be 0 in a clean checkout. The red commands (`qis_llvm_validate.py`,
`validate_tablegen.py`, the LLVM `demo` module, `pytest`) are documented in
[REVIEW](REVIEW.md) and excluded on purpose.

## Cross-repo consumers

This export is one node of a larger tree. The following identifiers are referenced
by files here but live elsewhere; counts are matching lines per token across the
repository (`.py`/`.md`/`.c`/`.h`/`.cpp`/`.rs`/`.vh`/`.yml`/`.ld`, excluding
`.git` and `PROVENANCE.json`).

| External artefact | Matching lines here | What consumes it | Why it is not here |
|---|---|---|---|
| `weave_summer_os` (OS kernel, `qsl.*`, `kernel.*`, `integrations.*`) | 51 | `tests_joint/test_p2/p3/p4`, `test_paradigm_e2e.py` | separate subproject |
| `qis_debugger` (`.qis2` loader/executor used as the runtime of record) | 30 | `instr_emitter.py` docstrings, `gcc`/`llvm` READMEs, `test_emit.py`, `test_qis_debugger.py` | monorepo root, not exported |
| `qis_rtl/qis_pkg.vh` (RTL SSOT: opcodes + `LAT_*` latency constants) | 19 (`qis_rtl`), 42 (`qis_pkg.vh`) | `instr_emitter.py` (`Op`, `LATENCY`), `qis_spec/README.md` banner, both backend READMEs | RTL subproject |
| `qsl_compiler` / `qsl_compiler_v2` (QSL front end producing `.qis2`) | 17 | `tests/test_isa_encoder_crosscheck.py`, `tests/test_qsl_compiler.py` | compiler subproject |
| `nostos.*` (`nostos.isa.ssot` opcodes/latencies, `nostos.backend`, `nostos.desktop.ui`) | 21 | `tests/conftest.py`, `test_qis_wave_unit.py`, `test_isa_encoder_crosscheck.py` | OS/desktop subproject |
| `pcu_definition` (PCU instruction model) | 11 | `tests/test_pcu_v3_cross_verify.py` | monorepo root |
| `docs/QIS_ISA_SPEC.md`, `docs/ISA_CONSISTENCY_CHECKLIST.md` (the "current" v3.3 spec) | 3 | `qis_spec/README.md` banner, `QIS-1_v1.0_spec.md` banner | docs tree |
| `papercrane.*` (`papercrane.config`, `papercrane.papercrane`) | — | `test_paradigm_e2e.py` | paper subproject |
| `qis_formal/QIS_Formal.v` | 1 | `llvm_qis_backend/README.md` §参考 | formal-verification subproject |

The practical consequence: **this repository cannot be the source of truth for an
opcode number.** It can only be a snapshot of one. Consumers that need the current
value must read `qis_rtl/qis_pkg.vh` (RTL) or `docs/QIS_ISA_SPEC.md` (prose) from
the monorepo, and none of those three agree with each other today (REVIEW F1).
