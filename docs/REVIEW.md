# Deep review — weave-qis

**Date:** 2026-11-24 · **Reviewer:** autonomous deep-review pass (replaces the
earlier failed attempt) · **Repository:** `weave-qis` @ export commit
`a68ec4a0ce57ee1e455592095faafa563aa9da41` · **Verdict:** see §6.

This document records what was read, what was run, and what the evidence
supports. Claims are separated into **observed** (a command produced it),
**inferred** (the code/evidence implies it) and **assumed** (a premise). Any
number quoted below was produced in this session.

## 1. Method

**Constraints honoured**

- Only `README.md`, `docs/*.md` were edited in the repository. `PROVENANCE.json`
  and every hash-pinned fixture were left untouched (verified by the final
  `python verify.py`).
- No network, no `pip install`, no git commit/push, no sibling-repository edits.
- Every command ran with a 120 s (or shorter) timeout and its exit code captured.
- Commands that write `.qis`/`.qis2` outputs (`qsl_compiler*.py`,
  `qis_sim_v2.py <file>`, `qis2mem.py`, `qis_spec_build.py`) were executed in an
  isolated copy, `%TEMP%\qis-review-run`, made with
  `robocopy <repo> %TEMP%\qis-review-run /MIR`. This matters: running
  `python qsl_compiler.py demo_qsl.qs` in the real tree **rewrites
  `demo_qsl.qis`** (the current compiler emits 25 bytes, the checked-in file is
  29 bytes), which would have broken the provenance hash check.
- pytest was given a fresh `--basetemp` because the default
  `%TEMP%\pytest-of-<user>` directory denies access in this environment.
- Scratch logs were written under `%TEMP%`, never into the repository.

**Environment (observed)**

```
Python 3.13.5
pandoc.exe 2.12
Windows, console code page GBK (cp936)
```

**Not exercised (limits of this review)**

- No LLVM/Clang, GCC, Rust/Cargo, Coq, iverilog or Verilator build: the C++/Rust
  backends, Coq proofs and RTL cross-validation were read, not rebuilt.
- No sibling repositories (`weave-rtl`, `weave-os`, `weave-neuro`,
  `weave-quantum`, `weave-qslc`) were present, so integration paths were not run.
- The `atomic_printer_chain` domain material was not analysed beyond confirming
  it has no import edge to QIS.

## 2. Files read

| Group | Files |
|---|---|
| Repository meta | `README.md`, `docs/ARCHITECTURE.md`, `DEPENDENCIES.md`, `PROVENANCE.json` (structure + per-path counts), `verify.py` (all 102 lines), `Makefile`, `.github/workflows/ci.yml`, `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`, `.gitattributes` |
| Spec | `qis_spec/README.md`, `qis_spec/QIS-1_v1.0_spec.md` (all 631 lines), `qis_spec/qis_spec_build.py` (header + CLI) |
| Compilers | `qsl_compiler.py` (all 276 lines), `qsl_compiler_v2.py` (header, encoder block, codegen driver, CLI), `qsl_compiler_v3.py` (header, type system index, `_codegen`, `main`), `qsl_compiler_prod.py` (header, `QISOp`, `LIROp`, `QISEmitter`, CLI) |
| Simulators / debugger | `qis_sim_v2.py` (loader + step + CLI), `qis_sim_v3_optimized.py` (header + memory pool + CLI), `qis_simulator.py` (header + main), `qis_debugger.py` (opcode table, decoder, loader, simulator/CLI), `qis_gdb.py` (header + command registration) |
| Tooling | `qis2mem.py` (all), `qis_perf/README.md`, `qis_perf/analyzer.py` (idle detection), `qis_emit_validate.py` / `qis_isel_validate.py` / `qis_llvm_validate.py` / `qis_linker_validate.py` / `qis_ra_validate.py` (headers + main), `qsl_optimizer.py` (header), `qis_wave_embedding.py` (header) |
| Formal | `qis_formal/__init__.py`, `qis_formal/reference.py` (header), `qis_formal/coq_verify.py` / `verify_target.py` (main behaviour), `qis_formal/VERIFIED_TARGET.json` (listing) |
| Backends | `llvm_qis_backend/README.md`, `gcc_qis_backend/README.md`, `qis_pytorch_backend/qis_ops.py` (header), `wop-llvm/Cargo.toml`, `wop-llvm/src/main.rs` (header), `qis_llvm_backend/` file inventory |
| Tests | `tests/conftest.py` (all 161 lines), `tests_joint/conftest.py`, suite file inventory, `tests_qis_spec/test_qis_spec_build.py` (failure sites), `tests_qis_formal/*` (imports), `tests_qis_gdb/*` (imports) |
| Companion docs | `atomic_printer_chain/README.md` (header), `qsl_viz_engine/engine.py` (header), `shared_constants.py` (all) |

## 3. Commands and results

All rows are **observed**. `cwd` is the isolated copy unless noted. `%TEMP%`
logs held the full output; only the decisive lines are quoted.

| # | Command | Exit | Observed output (short) |
|---:|---|---:|---|
| 1 | `python verify.py` | 0 | `ok provenance` / `ok python-compile` / `ok readme-links` / `PASS` |
| 2 | `python qsl_compiler.py demo_qsl.qs` | 0 | argv ignored; 19 `*.qs` processed: `11 [DONE]`, `8 [FAIL]`; `[SAVE] demo_qsl.qis: 25 bytes` |
| 3 | `python qsl_compiler_v2.py demo_qsl_v3.qs` | 0 | **no output** (bare file argument is a no-op) |
| 4 | `python qsl_compiler_v2.py --check demo_qsl.qs demo_qsl_v2.qs demo_qsl_v3.qs` | 0 | `demo_qsl.qs: PASS (36 bytes)`, `demo_qsl_v2.qs: PASS (84 bytes)`, `demo_qsl_v3.qs: PASS (132 bytes)`, `3/3 PASS (0 SKIP)` |
| 5 | `python -c "from qsl_compiler_v2 import QSLCompilerV2; open('api_out.qis2','wb').write(QSLCompilerV2().compile_file('demo_qsl.qs'))"` | 0 | wrote `36` bytes |
| 6 | `python qis_sim_v2.py --selftest` | **1** | `Decoder v3: 15/18 PASS`; `Simulator Self-Test: 21/24 PASS`; `[FINAL: FAIL]` |
| 7 | `python qis_sim_v2.py demo_qsl.qis2` | **1** | `AttributeError: 'IdentExpr' object has no attribute 'name'` (treats `.qis2` as `.qs`) |
| 8 | `python qis_sim_v2.py demo_qsl.qs` | **1** | `QISv2 Pipeline: 18/21 PASS`; `[FAIL] 3 tests failed` |
| 9 | `python qis_sim_v2.py --debug demo_qsl.qis2` | 0 | `[LOAD] demo_qsl.qis2: 32 bytes QISv2 code`; `Total: 5 instructions, 30 cycles` |
| 10 | `python qis_sim_v2.py --debug prod_out.qis2` | 0 | 9 instructions decoded as `QOP` with dimensions 518/80/… (garbage) |
| 11 | `python qis_sim_v3_optimized.py` | 0 | `指令数: 100`, `37,477 inst/s`; benchmark section reports `总指令: 0` |
| 12 | `python qis_debugger.py test_hello_wave.qis2` | 0 | `Loaded 5 instructions`; `Cycles: 10000`, `Retired: 5`, `IPC: 0.001` |
| 13 | `python qis_debugger.py demo_qsl.qis2` | 0 | `Loaded 6 instructions`: `qent`, `qq`, `qq`, `qq`, `qq`, `qq` (not the programme) |
| 14 | `python -m qis_perf test_hello_wave.qis2` | 0 | `[test_hello_wave.qis2] inst=5 cycles=9 IPC=0.556 stall=0 barriers=0` |
| 15 | `python qis_gdb.py` | 0 | standalone self-test: `[OK] 载入 test_hello_wave.qis2: 5 指令` |
| 16 | `python -m pytest tests_qis_gdb -q` | 0 | `16 passed in 0.70s` |
| 17 | `python -m pytest tests_qis_formal -q` | 0 | `91 passed in 0.24s` |
| 18 | `python -m pytest tests_qis_spec tests_qis_gdb tests_qis_formal -q` | **1** | `3 failed, 117 passed in 16.20s` |
| 19 | `python -m pytest tests -q` | **2** | collection interrupted: `4 errors` (`nostos`, `pcu_definition`, `qslc/tests/independent_sim/qis2.py`) |
| 20 | `python -c "import qis_spec"` (and 6 more packages) | 0 | `qis_spec`, `qis_formal`, `qis_perf`, `qsl_viz_engine`, `llvm_qis_backend.qis_llvm_emitter`, `gcc_qis_backend.qis_gcc_emitter`, `qis_pytorch_backend.qis_ops` all import |
| 21 | `python -c "import wop_llvm"` | **1** | `ModuleNotFoundError` — expected: `wop-llvm` is a Rust crate, not a Python package |
| 22 | `python qsl_compiler_v3.py demo_qsl_v3.qs` | **1** | prints `QIS Binary: 36 bytes (magic: QIS4)`, `40 bytes (magic: QIS5)`, then `UnicodeEncodeError: 'gbk' codec can't encode character '\u2591'` |
| 23 | `python qsl_compiler_prod.py demo_prod.qs -o prod_out.qis2` | 0 | `HIR: 19`, `MIR: 6`, `LIR: 6`, `Binary: 42 bytes` |
| 24 | `python qis_debugger.py prod_out.qis2` | 0 | `Loaded 6 instructions`: `wconv, wconv, wconv, nop, wconv, wconv` (source has wconv/watt/wpool/mrt/barrier) |
| 25 | `python qis2mem.py test_hello_wave.qis2 %TEMP%\hello.mem` | 0 | `n_insts 5 -> 6 words incl HLT`; words `0x10000004, 0x14000008, 0x18000002, 0xF0000000, 0x90000000, 0xFF000000` |
| 26 | `python qis2mem.py demo_qsl.qis2 %TEMP%\demo.mem` | **1** | `struct.error: unpack_from requires a buffer of at least 38 bytes … (actual 36)` |
| 27 | `python qis_isel_validate.py` | 0 | `Phase 3 文件行数: 2589`, `综合评分: 40/40 = 100/100` |
| 28 | `python qis_emit_validate.py` | 0 | `Phase 5 文件行数: 2098`, `综合评分: 158/158 = 100/100` |
| 29 | `python qis_llvm_validate.py` | **1** | `FileNotFoundError: … qis_llvm_backend\QISWaveInstrInfo.td` |
| 30 | `python qis_formal/coq_verify.py` | **1** | `UnicodeEncodeError: 'gbk' codec can't encode character '\u2713'` |
| 31 | `python qis_formal/verify_target.py` | **1** | `FileNotFoundError: [WinError 2]` launching an external tool |
| 32 | `python qis_spec/qis_spec_build.py --format all --output-dir %TEMP%\qis-spec-out` | 0 | HTML/PDF/DOCX built; EPUB failed: `metadata.xml: openBinaryFile: does not exist`; still exit 0 |
| 33 | `pandoc --version` | 0 | `pandoc.exe 2.12` |
| 34 | `python verify.py` (in the real repository, after this review’s edits) | 0 | `ok provenance` / `ok python-compile` / `ok readme-links` / `PASS` |

Additional counts obtained by script (observed):

```
qis_debugger.QISOpCode members: 27   (8 families: QOP 4, WOP 4, MOP 4, TOP 3,
                                      POP 3, EMQ 2, BRH 4, SYS 3)
qsl_compiler_v2 OP_* constants: 40
qsl_compiler_prod.QISOp members: 18  (enum never used by the emitter)
qis_spec table instruction rows: 18  (5 families)
PROVENANCE.json: 332 files, 2,765,389 bytes, 99 .py, 28 test_*.py
```

## 4. Findings

Severity is assigned by impact on a user trying to compile, run or trust the
toolchain. “Observed” items were reproduced by a command above.

### F-01 — Critical — the `QIS2` magic denotes at least three incompatible containers

**Observed.** Python v2 emits `magic + 4-byte words` (36 B for `demo_qsl.qs`);
`qslc` emits an 18-byte header (`test_hello_wave.qis2`, 81 B); `prod` emits a
10-byte header (42 B). `qis2mem.py` parses only the 18-byte form and fails on the
Python-v2 form (command 26). `qis_sim_v2` strips only 4 bytes and ignores any
header (command 9 vs 10). `qis_debugger` assumes a 10-byte header and a
`bits[5:0]` opcode (command 12/13).

**Impact.** No producer/consumer pair is documented; a file that “loads” may
decode to meaningless instructions without error. This is the root cause of most
other findings.

**Recommendation.** Version the container (`QIS2.0`, `QIS2.1`, `QIS4`) or put a
format tag in the header; make one loader the reference and have every consumer
reuse it. Pin the choice in `qis_pkg.vh` (weave-rtl) and in this repo.

### F-02 — High — debugger starts executing 8 bytes before the instruction stream

**Observed.** For the 5-instruction qslc image `test_hello_wave.qis2`,
`qis2mem` (offset 18) yields `WCONV, WATT, WPOOL, BARRIER, 0x90`, while
`qis_debugger` (offset 10) reports `qq, qq, wconv, watt, wpool` (commands 12,
25). The two extra `qq` instructions come from the 8 metadata bytes at offsets
10–17 being decoded as instructions; the last two real instructions are never
seen.

**Impact.** Cycle counts, IPC and `qis_perf` reports for qslc-produced binaries
are wrong (10000 cycles / IPC 0.001 for a 5-instruction file).

**Recommendation.** Fix `load_qis_binary` to `offset = 18` for the qslc container
(or dispatch on container version) and add a regression test using
`test_hello_wave.qis2` that asserts the mnemonic list.

### F-03 — High — `qsl_compiler_prod.py` does not emit ISA opcodes

**Observed (source + runtime).** `QISEmitter._encode_inst` writes
`inst.op.value`; `inst.op` is a `LIROp` with values 0–16, while the ISA opcodes
are in the unused `QISOp` enum (0x00–0xF0). `QISOp`, `encode_qis_word` and
`encode_qis_inst` have no callers. The emitted 42-byte image decodes as
`wconv, wconv, wconv, nop, wconv, wconv` (command 24), not the five-statement
source.

**Impact.** The “production” compiler cannot produce an executable image, yet its
CLI exits 0 and prints a plausible HIR/MIR/LIR summary.

**Recommendation.** Map `LIROp → QISOp` at emission (or delete the chain);
add a golden-byte test for `demo_prod.qs`.

### F-04 — High — the v3/QIS4 chain has no consumer and its CLI is not a compiler driver

**Observed.** `qsl_compiler_v3.py demo_qsl_v3.qs` ignores the file argument,
compiles a baked-in demo, prints `magic: QIS4` and `magic: QIS5`, then crashes
with `UnicodeEncodeError` (command 22). No module imports
`qsl_compiler_v3`. Its own docstring says no RTL core executes QIS4 and
`weave_summer_os.qsl.qis_loader` rejects it.

**Impact.** 4,313 lines of language work are unreachable from the toolchain and
from the command line; the “QIS5” label is cosmetic (`_codegen` always writes
`b'QIS4'`).

**Recommendation.** Either add a `QIS4` loader/simulator and a real
`argv`-driven CLI, or move the file to an `experiments/` area and document it as
non-executable.

### F-05 — High — compiler CLIs ignore their arguments and exit 0 on failure

**Observed.** (a) `qsl_compiler.py` never reads `sys.argv`; it compiles all 19
`*.qs` in cwd, reports 8 failures, exits 0. (b) `qsl_compiler_v2.py <file>`
prints nothing and exits 0; only `--check` exists. (c) `qsl_compiler_v3.py`
ignores argv. (d) `qis_spec_build.py` exits 0 after failing to build the
requested EPUB.

**Impact.** CI and users cannot distinguish success from failure; a scripted
build silently produces nothing or stale output.

**Recommendation.** Implement `input.qs [-o out]` for v2, aggregate a non-zero
exit on any `[FAIL]`, and make the spec builder propagate per-format failures.

### F-06 — Medium — silent statement dropping in the v1 compiler

**Observed.** `_compile_line` has no terminal `else`. `demo_qsl.qs` line 12
(`Ψ_mix = wnorm(...)`) produces no diagnostic and no instruction; the following
`store(Ψ_mix, …)` uses the default dimension. The compiled debug trace contains
`STORE ψ_mix` twice and no `WNORM`.

**Impact.** Programs compile “successfully” with missing operations — a
correctness hazard for wave-field kernels.

**Recommendation.** Raise or warn on unknown statements; keep an explicit
`unsupported` counter.

### F-07 — Medium — stale self-test expectations make the simulator exit 1

**Observed.** `qis_sim_v2.py --selftest` reports 3 encoding failures:
`POP_PTR got 68 expected 69`, `POP_PQC got 72 expected 74`,
`EMQ_CPMG got 84 expected 85` (command 6). The encoders return
`0x44/0x48/0x54`, which match `_POP_BY_SUB`/`_EMQ_BY_SUB` and
`qis_debugger.QISOpCode`; the expectations `0x45/0x4A/0x55` are the pre-v3.4
form where the second argument was packed into byte 0. The v3.4 refactor moved
operands to `b1` and documented why; the test expectations were not updated.

**Impact.** `--selftest` and `qis_sim_v2.py <file>` always exit 1, masking any
real regression.

**Recommendation.** Update the three expectations (or assert the documented
`b0` + operand split) and rerun.

### F-08 — Medium — CLI crashes on Windows/GBK consoles

**Observed.** `qsl_compiler_v3.py` (`\u2591`) and `qis_formal/coq_verify.py`
(`\u2713`) die with `UnicodeEncodeError` (commands 22, 30). `tests/conftest.py`
documents a UTF-8 contract (`PYTHONIOENCODING`/`PYTHONUTF8`) that the CLIs do not
apply to their own stdout.

**Impact.** Two entry points are unusable on the default Chinese Windows console,
even when the underlying computation succeeds.

**Recommendation.** Reconfigure `sys.stdout` with `errors="replace"` (or set UTF-8
mode) at process start; use ASCII fallbacks for banners.

### F-09 — Medium — version sprawl with no single source of truth

**Observed.** The tree simultaneously contains:

| Label | Count/claim | Where |
|---|---|---|
| QIS-1 v1.0 | 18 instructions / 5 families | `qis_spec/QIS-1_v1.0_spec.md` |
| “v3.3” | 45 instructions / 12 families | `qis_spec/README.md:9`, component READMEs |
| “v3.4” | 40 `OP_*` constants | `qsl_compiler_v2.py:22-33`; 39 occurrences tree-wide |
| QIS4 | own bases, 4–129 B | `qsl_compiler_v3.py` |
| “QIS5” | print label only | `qsl_compiler_v3.py:4187` |

`qis_pkg.vh`, the stated SSOT for v3.3/v3.4, is not in the slice.

**Impact.** Any instruction count or opcode statement is true only relative to
one file; readers cannot tell which is current.

**Recommendation.** Import or vendor the SSOT (or a generated opcode table) and
delete prose counts from component READMEs; one table, one generator.

### F-10 — Medium — systematic documentation drift

**Observed.**

- `llvm_qis_backend/README.md` lists `RISCVInstrInfoXqiswave.td` and
  `RISCVRegisterInfoXqiswave.td`; neither exists in `llvm_qis_backend/`.
- `gcc_qis_backend/README.md` lists `riscv-qiswave-c.c`; absent.
- `qis_spec/README.md` lists `metadata.xml`, `.epub`, `.pdf`, `.docx`; only
  `.md`, `.html`, `.css` are in `PROVENANCE.json`.
- The export-stub `README.md`/`docs/ARCHITECTURE.md` claimed a generic layout
  and pointed at a non-existent deep-review section (replaced by this review).

**Impact.** Users follow links to missing files; the three `tests_qis_spec`
failures are a direct consequence (`metadata.xml` missing).

**Recommendation.** Generate per-component file lists from the tree, or state
“excluded from this slice” next to generated artefacts.

### F-11 — Medium — dead, broken and missing modules

**Observed.**

- `qis_llvm_validate.py` aborts on missing `QISWaveInstrInfo.td` (command 29);
  no `.td` file is shipped although the validator’s docstring describes scanning
  them.
- `qis_formal/verify_target.py` exits 1 trying to launch an absent external
  tool (command 31).
- Missing imports: `qis_disasm_test` (`qis_simulator.py:65`,
  `qsl_optimizer.py:639`), `truecore`, `circuits`, `encodelab`
  (`qsl_viz_engine/`). Some are guarded, so import succeeds but features fail.
- Dead code: `encode_mop`/`encode_sys` (never called; `encode_mop(0,1,2)`
  returns `14 00 02` instead of the documented `a0 42`), `QISOp` and
  `encode_qis_*` in `qsl_compiler_prod.py`, `qis_simulator.py` (no importers).

**Impact.** Static scorers give a false sense of verification (100/100) while a
sibling validator cannot run; dead encoders hide bugs.

**Recommendation.** Delete dead encoders or wire them; ship the `.td` inputs or
delete the validator; replace unguarded sibling imports with explicit errors.

### F-12 — Medium — the test suite is not standalone and CI does not run it

**Observed.** `python -m pytest tests -q` exits 2 with four collection errors
(missing `nostos`, `pcu_definition`, `qslc/tests/independent_sim/qis2.py`)
(command 19). `tests/conftest.py` is a `nostos` conftest. CI
(`.github/workflows/ci.yml`) runs only `compileall` and `verify.py`; it never
runs pytest, `--check` or `--selftest`. The three working suites total 120
tests (117 passed, 3 failed).

**Impact.** Regressions in encoding, simulation and the debugger are invisible to
CI; the repository looks green while F-01–F-07 persist.

**Recommendation.** Add a CI matrix running `tests_qis_gdb`, `tests_qis_formal`,
`tests_qis_spec` and `qsl_compiler_v2 --check`; mark sibling-dependent suites
with `skipif`/`importorskip`.

### F-13 — Low — stale checked-in artefacts

**Observed.** `demo_qsl.qis` is 29 bytes / SHA-256 `6d915816…`; the current
`qsl_compiler.py` produces 25 bytes / `a4dbb9af…`. The file does not match its
producer, and re-running the compiler in-tree would invalidate the provenance
hash.

**Impact.** Anyone comparing source and artefact gets contradictory behaviour;
fixtures cannot be regenerated without touching `PROVENANCE.json`.

**Recommendation.** Regenerate fixtures through the export tool, or mark
fixtures as read-only inputs with a `make regen` path that updates provenance.

### F-14 — Low — unrelated 54-file subsystem in the slice

**Observed.** `atomic_printer_chain/` is an atomic-scale printer/engraving
manufacturing study (README, 17 docs, scripts, 25 output files) with no import
edge to QIS. It is the second-largest directory after `qis_llvm_backend` (54 vs
65 files) and accounts for ~411 KiB.

**Impact.** Increases repository surface and review cost; unrelated to the stated
subsystem scope.

**Recommendation.** Split it into its own publication unit or explain why it is
bundled.

## 5. Test health

| Suite | Collected | Passed | Failed | Notes |
|---|---:|---:|---:|---|
| `tests_qis_gdb` | 16 | 16 | 0 | GDB command surface, `qis_debugger` loader |
| `tests_qis_formal` | 91 | 91 | 0 | Python reference props + debugger cross-validation |
| `tests_qis_spec` | 13 | 10 | 3 | EPUB generation + `metadata.xml` lookup; pandoc 2.12 present |
| Combined required run | 120 | 117 | 3 | 16.20 s |
| `tests/` | — | — | — | collection aborted (4 import errors) |
| `tests_joint/` | — | — | — | requires sibling repos; not run |

The three spec failures are slice-completeness failures, not logic failures:
`qis_spec/metadata.xml` is absent from `PROVENANCE.json`, so pandoc cannot build
the EPUB, and two tests assert the EPUB. HTML, PDF and DOCX build successfully
when the builder is pointed at a scratch output directory.

## 6. Readiness verdict

**Verdict: research preview / partially working toolchain — not production-ready,
but useful as a specification and as a reference implementation of one working
path.**

| Dimension | Score | Basis |
|---|---:|---|
| Specification (v1.0) | 4/5 | Complete 631-line normative document; internally consistent; historical relative to later ISAs |
| Canonical Python chain (`qsl_compiler_v2` + `qis_sim_v2`) | 3/5 | Compiles and simulates the bundled demos; no file CLI; 3 stale self-tests; silent type errors on bad input |
| Simulator/debugger ecosystem | 2/5 | Three simulators with three decoders; debugger mis-reads qslc images by 8 bytes; perf built on top |
| Production compiler | 1/5 | Non-ISA opcodes; unused opcode enum; no consumer |
| v3/v4/v5 language work | 2/5 | Impressive language surface; no executable target; CLI crash |
| Formal layer | 2/5 | Coq models + 91 passing Python property tests; Coq path not runnable here |
| LLVM/GCC/PyTorch/Rust backends | 2/5 | Substantial C++ target and validators; TableGen validator broken; backends not built in this review |
| Tests and CI | 1/5 | One third of the required suites fails; root suite cannot collect; CI runs neither |
| Documentation | 2/5 → **4/5 after this pass** | README/ARCHITECTURE/REVIEW rewritten from evidence; component READMEs still drifted |

**What the repository is good for today**

- Reading the QIS-1 v1.0 specification and the design rationale embedded in the
  compiler docstrings (the v2 encoder comments are unusually candid about past
  encoding bugs).
- Compiling and simulating the bundled QSL demos through exactly one path:
  `QSLCompilerV2` → `QIS2` bare → `qis_sim_v2`.
- Studying a large, if uneven, portfolio of ISA/compiler/backend experiments.

**What would change the verdict to “usable toolchain”**

1. Pick one container format and one opcode table; make every loader reject
   other versions with a clear error (fixes F-01, F-02).
2. Fix `qsl_compiler_prod` emission or remove it (F-03).
3. Give the v2/v3 compilers a real `input.qs -o out` CLI with non-zero exits
   (F-05), and update the three stale self-tests (F-07).
4. Add CI that runs the three working suites plus `--check`, and make the spec
   suite skip (not fail) when generated artefacts are excluded (F-12, F-10).
5. Regenerate or explicitly quarantine stale fixtures (F-13).

**What would not change it:** more prose. The remaining risk is behavioural and is
concentrated in byte-level compatibility, not in missing documentation.

## 7. Post-review verification

After replacing `README.md`, `docs/ARCHITECTURE.md` and creating `docs/REVIEW.md`,
the repository self-check was rerun **in the real tree**:

```
python verify.py
ok   provenance
ok   python-compile
ok   readme-links
PASS
[exit=0]
```

`README.md` and `docs/*.md` are not listed in `PROVENANCE.json`, so editing them
does not invalidate the 332 pinned hashes; the check confirms no code or fixture
was modified by this review.
