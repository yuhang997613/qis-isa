# Architecture — Weave QIS / QSL toolchain

This document maps the repository as it actually is: which modules exist, how
data flows through them, which byte layouts they assume, where the test seams
are, and which sibling repositories the code reaches into. It is based on
reading the sources and on commands run during the review; the command ledger
lives in [REVIEW.md](REVIEW.md).

Scope note: this is an **export slice**. The RTL definitions (`qis_pkg.vh`,
`qis_top.v`, `cricket_v2.v`), the Rust `qslc` compiler and the OS loader live in
`weave-rtl`, `weave-qslc` and `weave-os`. Several modules assume those siblings
are checked out next to this repository.

## 1. Module map

| Component | Role | Key entry points | Depends on |
|---|---|---|---|
| `qsl_compiler.py` | QIS-1-lineage compiler: line-oriented QSL → `QIS1` + variable-length stream; also NumPy `psi_*` wave reference ops | `QSLCompiler.compile_file`, CLI | NumPy |
| `qsl_compiler_v2.py` | **Canonical** QSL v2 compiler: lexer/parser/semantic/codegen → `QIS2` 4-byte words, 40-opcode v3.4 map | `QSLCompilerV2.compile`, `--check` | stdlib only |
| `qsl_compiler_prod.py` | HIR/MIR/LIR “production” pipeline → `QIS2` with 10-byte header | `QSLCompiler`, `QISEmitter`, CLI | stdlib only |
| `qsl_compiler_v3.py` | QSL v3/v4/v5 language lab: generics, traits, ADTs, ownership, multi-level IR, PGO/AI passes → `QIS4` | `QSLCompilerV3.compile`, `main()` demo | stdlib only |
| `qsl_optimizer.py` | IR-level CFG/folding/DCE/scheduling passes; wraps `QSLCompilerV2` | `main()` demo | `qsl_compiler_v2` |
| `qis_sim_v2.py` | Decodes `QIS1`/`QIS2`, executes wave ops, batch/debug/JSON modes | `QisSimV2`, `--selftest`, `--debug` | NumPy, `qsl_compiler_v2` |
| `qis_simulator.py` | Six-stage cycle simulator mirroring `cru_chip.v` + 9 submodules | `QisSimulator`, `main()` self-tests | NumPy, `qsl_compiler_v2` |
| `qis_sim_v3_optimized.py` | Performance-oriented QIS1-style simulator: memory pool, instruction cache, batch decode | `Qis_sim_v3`, `main()` | NumPy, `qsl_compiler.psi_*` |
| `qis_debugger.py` | 32-bit-word decoder, six-stage pipeline, VCD, RTL cross-validator | `load_qis_binary`, `QISSimulator`, CLI | stdlib only |
| `qis_perf/` | IPC/cycles/family mix/hotspots on top of `qis_debugger`, with idle detection | `python -m qis_perf` | `qis_debugger` |
| `qis_gdb.py` | GDB Python extension: 8 `qis-*` commands, mock `gdb` for standalone use | `register_commands`, CLI self-test | `qis_debugger` (optional) |
| `qis2mem.py` | Converts the 18-byte-header `QIS2` (qslc stream) to RTL-format words | CLI | stdlib only |
| `qis_formal/` | Coq models + executable Python reference semantics + cross-validation | `python -m qis_formal`, `coq_verify.py` | Coq (optional) |
| `qis_spec/` | QIS-1 v1.0 spec Markdown/HTML + multi-format builder | `qis_spec_build.py` | pandoc, fpdf2, markdown |
| `qis_perf_demo.py`, `run_regression.py`, `run_e2e_v3.py`, `smoke_test_qsl.py` | Drivers and smoke tests | CLI | compilers/simulators |
| `qis_emit_validate.py`, `qis_isel_validate.py`, `qis_ra_validate.py`, `qis_linker_validate.py` | Static scorers for the C++ LLVM backend phases | CLI | filesystem |
| `qis_llvm_validate.py` | TableGen validator (expects `*.td` files) | CLI | `qis_llvm_backend/**/*.td` |
| `qis_llvm_backend/` | Full LLVM target: ISel, RegAlloc, LTO, linker, ELF, JIT | C++/Python | LLVM (external) |
| `llvm_qis_backend/`, `gcc_qis_backend/` | RISC-V `Xqiswave` skeletons + Python emitters | module demos, pytest | Python only |
| `qis_pytorch_backend/` | QIS operators as PyTorch functions + ResNet/MNIST demo | module | `torch` |
| `wop-llvm/` | Rust LLVM-style 5-pass backend (`.qs` → asm/binary) | Cargo binary | Rust toolchain |
| `qsl_viz_engine/` | QSL/QIS visualisation pipeline (HLSL sample → HTML viewers) | `engine.py` | `weave_summer_os`, `truecore` (optional) |
| `atomic_printer_chain/` | Manufacturing study (atomic printer/engraving); **no import edge to QIS** | scripts | Python only |
| `shared_constants.py`, `shared_mixins.py` | Physical constants and mixins used by wave/quantum modules | import | NumPy |

## 2. The four compile chains

All four share the same conceptual pipeline, but each stops at a different
encoding and only one is wired to a consumer.

```
QSL source
  → lexer → tokens → parser → AST
  → semantic analysis / type check / borrow check
  → HIR → MIR (optimisation) → LIR (register allocation, scheduling)
  → instruction selection + emit → .qis / .qis2 / .qis4
```

### 2.1 `qsl_compiler.py` — QIS-1 / `cricket_v2.v` chain

- Input: line-oriented QSL v1. `_compile_line` recognises only the substrings
  `= load(`, `= qwt(`, `= wconv(`, `= attn(`, `= wpool(`, `= wmix(`, `store(`,
  `ttc(` and `export`; every other line is **silently ignored**.
- Output: `QIS1` magic followed by variable-length words assembled by
  `encode_qop` / `encode_wop` / `encode_top` (`encode_mop` and `encode_sys` are
  never called).
- Target: `cricket_v2.v` (external). The module docstring explicitly says this
  is a *parallel* front end, not an older version of `qsl_compiler_v2.py`.
- CLI: `__main__` never reads `sys.argv`; it globs `*.qs` in the working
  directory and compiles all of them. It prints `[FAIL]` per bad file and still
  exits 0.
- Also exports the NumPy `psi_load/qwt/wconv/watt/wpool/wmix` reference
  implementations, which is the only thing other modules import from it
  (`qis_sim_v3_optimized.py:30`).

### 2.2 `qsl_compiler_v2.py` — canonical QSL v2 → QIS2 chain

- Source is decompiled output (`# Source Generated with Decompyle++`) from a
  Python 3.12 `.pyc`; nevertheless it is the most complete and most imported
  compiler.
- Pipeline: `Lexer.tokenize` → `Parser.parse_program` → `SemanticAnalyzer` →
  `CodeGen` (`_pass2_codegen`) → patch list → bytes.
- Output: `QIS2` magic, then 4-byte words with **no container header**.
  `encode_op` (line 51) is the single 4-byte emitter; `encode_qop` is a
  deprecated compatibility shim that warns.
- Opcode map: 40 `OP_*` constants (lines 22–33), grouped QOP 14, WOP 4, MOP 4,
  WOPX 4, EWOP 3, MOPX 4, SYS 7. Operands live in `b1..b3` only; the opcode byte
  never carries operand bits (a documented fix for 126 RTL-invalid instructions
  in the earlier `v2.1` encoding).
- CLI: only `--check [files]` is implemented (lines 2141–2161). A bare file
  argument produces no output and exit 0.
- Import graph: `qis_sim_v2`, `qis_simulator`, `qsl_optimizer`, `run_regression`,
  `smoke_test_qsl`, `tests/test_qsl_compiler.py`, `tests/test_isa_encoder_crosscheck.py`,
  and the root `test_qsl_*.py` scripts. This is what makes it the canonical chain.

### 2.3 `qsl_compiler_prod.py` — HIR/MIR/LIR “production” chain

- Pipeline is explicit and cleanly separated: `Lexer` → `Parser` → `HIRBuilder`
  → `MIROptimizer` → `LIRBuilder` (`LIRPCUScheduler`) → `QISEmitter`.
- Container: `QIS2` + `<H` version `0x0200` + `<I` instruction count (10-byte
  header), then 4-byte words with `op[5:0] | rd[9:6] | rs1[13:10] | rs2[17:14]
  | imm[31:18]`, then a `SYS_NOP` word and a `<I` checksum.
- **Encoding defect**: `QISEmitter._encode_inst` writes `inst.op.value`, where
  `inst.op` is a `LIROp` whose values are 0–16, not the ISA opcodes 0x00–0xF0
  declared in `QISOp`. `QISOp`, `encode_qis_word` and `encode_qis_inst` have no
  callers. The emitter therefore produces opcode bytes that mean SYS_NOP (0x10),
  SYS_BARRIER (0x0F) and so on when read as ISA opcodes.
- No module imports this compiler.

### 2.4 `qsl_compiler_v3.py` — QSL v4/v5 language lab

- Largest source in the repository (4,313 lines): extended type system, traits,
  ADTs, ownership/borrow checker, comptime/macros, HIR/MIR/LIR, optimisation
  passes, auto-vectorisation, PGO and an “AI-assisted optimizer”.
- Output: `QIS4` magic with its **own** opcode space
  (`QOP 0x00 / WOP 0x40 / MOP 0x80 / TOP 0xC0 / SYS 0xE0`, 4–129 B records).
  Its docstring states no RTL core can execute QIS4 output.
- The demo prints “magic: QIS5” for the `opt_level=4` instance, but `_codegen`
  still writes `b'QIS4'`; there is no `QIS5` literal anywhere in the file.
- CLI: `main()` takes no arguments and compiles a baked-in demo; it crashes on a
  GBK console when printing the `U+2591` block character.

### 2.5 Rust companions

- `wop-llvm/` is a Cargo crate implementing an LLVM-style pipeline
  (`inst_sel → reg_alloc → scheduler → code_emitter → asm_printer`) over a
  `.qs` input; it is independent of the Python chains.
- The sibling repository `weave-qslc` contains the Rust `qslc` compiler. Its
  output format is the 18-byte-header `QIS2` container described in §3.3;
  `tests/test_qsl_qrn_default_rate.py:44` tries to load
  `qslc/tests/independent_sim/qis2.py` from this tree and fails because the
  sibling is absent.

## 3. Encoding invariants and container formats

Five conventions share two magic values. This is the single most important
architectural fact in the repository.

### 3.1 QIS-1 v1.0 normative encoding

From `qis_spec/QIS-1_v1.0_spec.md`:

```
[prefix 2–4 bit][opcode 4–8 bit][operands N×Nb bit]        4–1032 bit total
prefix 00 → QOP (4–32 bit)
       01 → WOP (8–128 bit)
       10 → MOP (16–256 bit)
       11 → TOP/SYS (4–1032 bit)
```

Real encoders in `qsl_compiler.py`:

| Family | Bytes | Layout implemented |
|---|---|---|
| QOP | 1 + data | `[00][subclass:2][quant:2][phase:2]` |
| WOP | 2 + data, big-endian | `[01][subclass:2][head:4][tail:4][param:4]` |
| MOP | 3 (dead code) | documented `[1010][subclass:2][src:6][dst:6]`, but `encode_mop(0,1,2)` returns `14 00 02` instead of the documented `a0 42` because of an operator-precedence error (`src & 0x3F << 6`) and a `hi/lo` split that drops the prefix |
| TOP | 1–2 + data | `TTC 0b1100_0000|addr`, `TMR 0b1101_0000|addr_hi` + `addr_lo` |
| SYS | 1 | `0b1100_0000 | subclass<<4` (never called) |

Latent overflow: `encode_wop` documents `head:4` but callers pass `dim >> 4`
(up to 64 for a 1024-wide wave), which spills into the prefix bits.

### 3.2 QIS2 as emitted by `qsl_compiler_v2.py`

4-byte fixed. `b0` is always the opcode; `b1..b3` are operands (zero-padded).

```
QOP  : b0 = 0x00..0x0D, b1..b3 = operand bytes
WOP  : b0 = 0x10 | subclass<<2, b1 = tail<<4 | param, b2 = head
MOP  : b0 = opcode, b1 = src[5:0]<<2 | dst[5:4],
       b2 = dst[3:0]<<4 | extra[11:8], b3 = extra[7:0]
WOPX : b0 = 0xC0..0xC3, b1 = kps, b2 = rows, b3 = cols
EWOP : 8 bytes, b0 = 0xD0..0xD2, b1 = src_a, b2 = dst, b3 = src_b,
       b4 = sub-opcode, b5..b6 = dim, b7 = pad
SYS  : 0xF0 BARRIER, 0xF1 NOP, 0xF2 NUKE, 0xF3 DUMP, 0xF5 ASSERT,
       0xF6 VERIFY, 0xFF HLT (0xF4 reserved; no linear extrapolation)
```

Invariants that the code deliberately enforces:

1. **Opcode byte never carries operands.** The module documents that the earlier
   `v2.1` packing produced 126 RTL-invalid instructions out of 317, 65 of them
   from `encode_wop` placing `head` in the opcode byte.
2. **Subclasses are validated before masking.** `encode_wop` rejects anything
   outside `(0,1,2,3)` instead of silently aliasing with `& 3`.
3. **SYS opcodes come from a table, not arithmetic.** `HLT` is `0xFF`, not
   `0xF0 | 7`.
4. **4-byte alignment** for every instruction except the 8-byte EWOP form.

### 3.3 Container formats

| Format | Magic | Header | Instruction word | Producer | Known consumer |
|---|---|---|---|---|---|
| QIS1 stream | `QIS1` | none (4 bytes) | variable-length, big-endian headers | `qsl_compiler.py` | `qis_sim_v3_optimized.py` (its own decode), RTL `cricket_v2.v` (external) |
| QIS2 bare | `QIS2` | none (4 bytes) | 4 bytes, `b0` opcode | `qsl_compiler_v2.py` | `qis_sim_v2.py` |
| QIS2 qslc/RTL | `QIS2` | **18 bytes**: magic(4) + version(2) + n_insts(4) + 8 bytes metadata | 4 bytes LE, qslc stream: `op[7:0] dest[11:8] rs1[15:12] rs2[19:16] imm[31:20]`; trailer `HLT`; symbol table (`entry_point`, `_end`) appended | Rust `qslc` (sibling repo) | `qis2mem.py` (converts to RTL `op[31:24] rd[23:20] rs1[19:16] rs2[15:12] imm[11:0]`) |
| QIS2 10-byte | `QIS2` | **10 bytes**: magic(4) + version(2) + n_insts(4) | 4 bytes LE, `op[5:0] rd[9:6] rs1[13:10] rs2[17:14] imm[31:18]`; trailer `SYS_NOP` + checksum | `qsl_compiler_prod.py` | `qis_debugger.py` (header matches; opcode values are LIR ordinals, so mnemonics are wrong) |
| QIS4 | `QIS4` | none (4 bytes) | 4–129 bytes, bases 0x00/0x40/0x80/0xC0/0xE0 | `qsl_compiler_v3.py` | **none in this slice** |

The 18-byte qslc header and the 10-byte debugger header agree on the first ten
bytes (magic, version at 4, count at 6), which is why `qis_debugger` can read the
count of a qslc image but starts executing **eight bytes early**.

### 3.4 Observed interoperability

| Producer → consumer | Result |
|---|---|
| `qsl_compiler_v2` → `qis_sim_v2` | Works: `--debug demo_qsl.qis2` → `Total: 5 instructions, 30 cycles`, exit 0 |
| `qsl_compiler_v2` → `qis_debugger` / `qis_perf` | Mis-decodes: 36-byte bare-magic file yields 6 nonsense instructions (`qent`, `qq`, …) |
| `qslc` (`test_hello_wave.qis2`) → `qis2mem` | Works: `n_insts 5 -> 6 words incl HLT`, exit 0 |
| `qslc` → `qis_debugger` | Off by 8: reports `qq, qq, wconv, watt, wpool`; `qis2mem` shows `WCONV, WATT, WPOOL, BARRIER, 0x90` |
| `qsl_compiler_v2` → `qis2mem` | Fails: `struct.error: unpack_from requires a buffer of at least 38 bytes … (actual 36)` |
| `qsl_compiler_prod` → `qis_debugger` | Header parsed, mnemonics wrong (`wconv` repeated); opcode bytes are `LIROp` ordinals |

## 4. Simulator and debugger data flow

```
                    ┌──────────────── qis_sim_v2.py ────────────────┐
 .qis/.qis2 ──load──▶ strip 4-byte magic ─▶ family = b>>4 ─▶ execute ─▶
                    │ register file (dict[int, complex64 array])    │
                    │ trace / JSON / batch / debug output           │
                    └───────────────────────────────────────────────┘

                    ┌──────────────── qis_debugger.py ──────────────┐
 .qis2 ──────load──▶ requires magic QIS2 ─▶ header 10 B ─▶ decode     ─▶
                    │ QISSimulator: IF/ID/EX/MEM/WB-adjacent 6-stage │
                    │ pipeline (IDLE,BARRIER,COMPUTE,TUNNEL,SCHED,   │
                    │ WBACK), RegFile, history, VCD, cross-validator │
                    └───────────────────────────────────────────────┘

 qis_perf ──uses──▶ QISSimulator.step() in a loop with idle detection
                    (`all pipe stages empty && PC >= len(insts)`),
                    bypassing the “runs to max_cycles without HLT” behaviour.
```

- `qis_sim_v2.QisSimV2` keeps a dict of complex64 wave registers keyed by index,
  with names/shapes tracked separately. `test_compile_and_run` invokes
  `QSLCompilerV2` in-process, so the simulator is also a compiler driver.
- `qis_simulator.QisSimulator` mirrors `cru_chip.v` and nine submodules
  (`cricket_v2`, `barrier_ctrl`, `cru_tunnel`, `dewdrop`, `stream`, `qtm_gates`,
  `moe_router`, `pcu_scheduler`, `emram_ctrl`). Its `main()` runs four
  self-tests and imports `QSLCompilerV2` inside one of them.
- `qis_sim_v3_optimized` decodes the **QIS1** prefix layout (`family = b>>6`,
  `sub = b>>4` for QOP, `sub = b>>2` for WOP) and adds a memory pool,
  instruction cache and batch executor. Its benchmark section reports
  `总指令: 0` and 0 % cache/pool hit rates even after the run printed
  `指令数: 100`; the counters are not carried into the benchmark report.
- `qis_debugger.QISSimulator` decodes 32-bit words (`op = word & 0x3F`). Its
  `run(max_cycles)` returns when `step()` reports HLT; for images without HLT it
  exhausts `max_cycles` (observed: 10,000 cycles for a 5-instruction file).
  `qis_perf` compensates by detecting an empty pipe and `PC >= len(insts)`
  (observed: 9 cycles for the same file).
- `qis_gdb` is a thin GDB command layer over `qis_debugger`; when `gdb` is not
  importable it installs a mock and exposes a standalone self-test
  (`[OK] 载入 test_hello_wave.qis2: 5 指令`, exit 0).

## 5. Formal and validation layer

- `qis_formal/reference.py` implements bit-accurate Python semantics for
  `Wave`, `RegisterFile`, `qwt_semantics`, `wconv_semantics`, `wnorm_semantics`
  and `barrier_semantics`, plus executable properties (`prop_qwt_preserves_psi`,
  `prop_pc_monotonic`, …) that mirror the Coq lemmas.
- `qis_formal/*.v` contains the Coq models (core, full ISA, hybrid, refinement,
  FSM, energy budget, failure contract, lowering refinement, domain folding).
- `coq_verify.py` parses the Coq sources and optionally invokes `coqc`;
  `verify_target.py` drives external verification tools. In this environment both
  exit 1 (missing external tool / GBK console crash while printing `✓`).
- Root validators `qis_isel_validate.py`, `qis_ra_validate.py`,
  `qis_emit_validate.py`, `qis_linker_validate.py` are static scorers over the
  `qis_llvm_backend` C++ sources. The observed runs report
  `Phase 3 文件行数: 2589 / 综合评分: 40/40 = 100/100` for
  `qis_isel_validate.py` and
  `Phase 5 文件行数: 2098 / 综合评分: 158/158 = 100/100` for
  `qis_emit_validate.py` (both exit 0).
- `qis_llvm_validate.py` is the exception: it requires
  `qis_llvm_backend/QISWaveInstrInfo.td`, which is not in the slice, and aborts.

## 6. Test seams

| Suite | Config | Imports under test | Status |
|---|---|---|---|
| `tests_qis_gdb/` | none | `qis_gdb`, `qis_debugger` | 16 passed |
| `tests_qis_formal/` | none | `qis_formal.reference`, `qis_debugger` | 91 passed |
| `tests_qis_spec/` | none | `qis_spec_build` | 13 passed, 3 failed (missing `metadata.xml`/EPUB) |
| `tests/` | `conftest.py` (a `nostos` conftest) | `qsl_compiler_v2`, `qis_debugger`, `nostos`, `qslc` | cannot collect: 4 import errors |
| `tests_joint/` | shared fixtures | `weave_summer_os`, `papercrane`, `global_toolchain_adapter` | requires sibling repos |
| root `test_*.py` | plain scripts | `qsl_compiler_v2`, `qis_sim_v2` | runnable, not pytest-collected |
| root `test_brh_*.py`, `test_branch_e2e.py` | plain scripts | `qsl_compiler_v2`, `qis_sim_v2` | branch/BRH end-to-end |

`tests/conftest.py` is inherited from the `nostos` (weave-os) project and
documents two environment contracts that matter here: a shared Tk root and a
UTF-8 subprocess encoding contract (`PYTHONIOENCODING`/`PYTHONUTF8`). The
repository CLIs do not apply that contract to their own stdout, which is why
the v3 compiler and `coq_verify.py` crash under a GBK console.

## 7. Cross-repository edges (import evidence)

| Sibling repo | Modules | Evidence |
|---|---|---|
| `weave-os` | `weave_summer_os` (52 import sites), `nostos` (10) | `qsl_viz_engine/util.py:25` (`QISLoader`), `tests_joint/test_p2_reversible_meta.py:15`, `tests/conftest.py:107` (`nostos.desktop.ui`); `qsl_compiler_v3.py:15` notes that `weave_summer_os.qsl.qis_loader` rejects `QIS4` |
| `weave-neuro` | `papercrane` (8), `global_toolchain_adapter` (3), `crane_self_ref_emergence` (3), `game_pipeline` (3), `global_moe_physical_router` (2) | `demo_swarm.py:15`, `tests_joint/test_paradigm_e2e.py:22-25`, `tests_joint/test_new_modules_e2e.py` |
| `weave-quantum` | `tunneling_closed_loop` (5), `qtm_adaptive_quant` (1) | `qis_patches.py` |
| `weave-rtl` | `emram_unified_pool` (1), `pcu_definition` (1), `rtl_python_cosim` (2) | `qis_patches.py`, `tests/test_pcu_v3_cross_verify.py:25` |
| `weave-silicon` | `physical_detail_engine` (1), `performance_evaluator` (1), `full_chip_100k_integration` (2), `h100_comparison` (2) | `shared_mixins.py`, `tests_joint/test_new_modules_e2e.py` |
| `weave-qslc` | Rust `qslc` compiler + `qslc/tests/independent_sim/qis2.py` | `tests/test_qsl_qrn_default_rate.py:44` |

Additional non-local imports that are **not** listed in `DEPENDENCIES.md` and are
not present locally: `qis_disasm_test` (`qis_simulator.py:65`,
`qsl_optimizer.py:639`), `truecore` (`qsl_viz_engine/util.py:45`), `circuits` and
`encodelab` (`qsl_viz_engine/`). Some are guarded by `try/except`, so the modules
still import; the functionality they provide is unavailable.

## 8. Provenance invariants

- `PROVENANCE.json` pins **332 files** (2,765,389 bytes) with `path`,
  `source_path`, `size`, `source_sha256`, `sha256`; `verify.py` re-hashes every
  file and fails on any mismatch.
- The export rule excludes build output, datasets/weights, waveforms,
  synthesis products, logs, vendored toolchains and secrets.
- `README.md` and `docs/*.md` are **not** in `PROVENANCE.json`. Documentation can
  therefore be corrected without breaking the hash check; code and fixtures
  cannot.
- `.gitattributes` marks `*.qis`, `*.qis2`, `*.pdf`, `*.gds` as binary and forces
  LF for text.

## 9. Architectural risk summary

The detailed findings and severities are in [REVIEW.md](REVIEW.md). In
architectural terms:

1. There is no single source of truth for the encoding. The container header,
   opcode field position and instruction count each vary by producer, and the
   consumers assume different combinations.
2. The only working end-to-end pair is `qsl_compiler_v2.py` + `qis_sim_v2.py`.
   Everything else is either disconnected (v3, prod, wop-llvm) or reads a
   different dialect (debugger/perf).
3. The “production” compiler and the TableGen validator give the appearance of
   completeness while being non-functional for their stated purpose.
4. Documentation drift is systematic: README file lists, instruction counts and
   version labels disagree with the tree.
5. CI validates syntax and provenance, not behaviour; none of the encoding
   mismatches above are caught by `.github/workflows/ci.yml`.
