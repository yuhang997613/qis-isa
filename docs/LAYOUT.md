# Layout — QIS-1 Instruction Set & Encoding

What each top-level entry is for, which ones are hash-gated, and where a new piece
of work belongs. Read this before adding a file.

## Top level at a glance

```
qis-isa/
├── verify.py                  <- the gate everyone runs
├── PROVENANCE.json            <- the hash manifest the gate reads (do not edit)
├── qis_*_validate.py          <- root-level static auditors (5)
├── qis_patches.py             <- monorepo runtime patch layer (not ISA code)
├── perf_report.json           <- orphaned chip-perf artifact (hash-gated)
├── verify_integration_report.json <- orphaned GUI-run artifact (hash-gated)
├── README.md                  <- editable: the front door
├── LICENSE, Makefile, .gitignore, .gitattributes
├── docs/                      <- editable: ARCHITECTURE / REVIEW / LAYOUT
├── .github/workflows/ci.yml   <- editable: the CI gate
├── qis_spec/                  <- the published v1.0 standard + its builder
├── qis_llvm_backend/          <- the LLVM target implementation (65 files)
├── llvm_qis_backend/          <- TableGen/Clang patch + Python emitter
├── gcc_qis_backend/           <- GCC machine description + peephole model
├── qis_pytorch_backend/       <- torch operator shims
├── wop-llvm/                  <- standalone Rust target sketch (cargo crate)
├── tests/                     <- pytest tree, monorepo-dependent (not runnable here)
├── tests_joint/               <- pytest tree, monorepo-dependent (not runnable here)
└── tests_qis_spec/            <- pytest tree for qis_spec_build (runnable in principle)
```

## Purpose of each directory

| Path | Purpose | Runs here? | Editable? |
|---|---|---|---|
| `.` (root) | The gate (`verify.py`), the provenance manifest, the static auditors, the two orphan JSONs, this documentation set | `verify.py` yes | Only `README.md`, `Makefile`, `docs/`, `.github/`; everything else is hash-gated |
| `docs/` | Human documentation: architecture, review evidence, layout rules | n/a | Yes — not in `PROVENANCE.json` |
| `.github/workflows/` | CI definition. Must contain only commands whose exit 0 was observed | n/a | Yes |
| `qis_spec/` | The **published standard**: `QIS-1_v1.0_spec.md` (normative text), its rendered `.html`, the CSS, and `qis_spec_build.py` (pandoc/fpdf multi-format builder) | `qis_spec_build.py --format html` → exit 0 | No (all hash-gated) |
| `qis_llvm_backend/` | The **LLVM target implementation**: subtarget, target machine, instr/reg/frame info, ISel, RegAlloc, MC emit, disassembler, ELF, linker, LTO, JIT, runtime C, linker script. Plus `*_DESIGN.md` phase documents, asm/C fixtures, and Python models (`isel_patterns.py`, `pop_isa_map.py`, validators, e2e model) | Python models yes; C++ never compiled (no `.td`) | No |
| `llvm_qis_backend/` | **Patch set for llvm-project** (`RISCV/`, `clang/`) *plus* a dependency-free Python assembler/`.qis2` writer/pattern matcher in `qis_llvm_emitter/`, and `tests/test_emit.py` | Emitter imports exit 0; demo exits 1 | No |
| `gcc_qis_backend/` | **Patch set for GCC's RISC-V port** (`gcc/config/riscv/riscv-qiswave.{md,h,c}`) plus `qis_gcc_emitter/` (peephole model, demo) and `tests/test_peephole.py` | `python -m …demo` exit 0 | No |
| `qis_pytorch_backend/` | PyTorch shims for the ISA's ALU semantics (`qis_ops.py`) and one end-to-end model (`qis_resnet_mnist.py`) | imports (torch present) | No |
| `wop-llvm/` | A **self-contained cargo crate** re-implementing the same pipeline in Rust (13 files, no dependencies, 9 unit tests) | `cargo test --offline` → 9 passed | No |
| `tests/` | Broad pytest tree (9 files) covering encoder cross-checks, PCU cross-verify, debugger, wave unit, QSL compiler, QRN rate | **No** — imports `nostos.*`, `qsl_compiler_v2`, `qis_debugger`, `pcu_definition` (not exported) | No |
| `tests_joint/` | pytest tree (7 files) for monorepo-wide paradigms (`weave_summer_os`, `papercrane`) | **No** — same reason | No |
| `tests_qis_spec/` | pytest for `qis_spec_build.py`: tool detection, pandoc output, fpdf PDF, CLI, report integrity | In principle (needs pandoc + pytest); pytest is broken in this environment | No |

## Editing rules

1. **`PROVENANCE.json` is the fence.** Every file listed there is hash-gated: any
   byte change fails `python verify.py`. That includes all source, all spec assets,
   both root JSONs, and the three nested `README.md` files.
2. **Outside the fence** (verified against the manifest): `README.md`, `Makefile`,
   `.github/workflows/*.yml`, everything under `docs/`, and any *new* file you add.
   Adding files does not break the gate; editing listed files does.
3. **Do not add a new file whose name shadows a gated one** (e.g. a second
   `README.md` at a path already listed) — you would not be able to edit it.
4. **Do not put generated output in the tree.** Build the spec into `%TEMP%` /
   `$TMPDIR` (`--output-dir`), and let rustc use `CARGO_TARGET_DIR`.

## Where new code belongs

| You are adding | Put it in | Also update |
|---|---|---|
| A new instruction’s encoding | `qis_llvm_backend/QISWaveEncoding.h` (`OP_*`, `MNEMONIC_TABLE`) | `QISWaveMCCodeEmitter.cpp` switch, `QISWaveDisassembler.cpp` `lookupLLVMOpcode`, `qis_emit_validate.py` expected lists, `llvm_qis_backend/qis_llvm_emitter/instr_emitter.py` (`Op`, `LATENCY`), `qis_llvm_backend/isel_patterns.py` if selectable |
| A new ISel pattern (C++) | `QISWaveISelDAGToDAG.cpp` (`Select<NAME>`) + `QISWaveISelLowering.h` | `qis_isel_validate.py` `Select` list, otherwise the new pattern is unchecked |
| An equivalent ISel pattern in Python | `qis_llvm_backend/isel_patterns.py` | keep family coverage at 100% or the script's tail assertion fails |
| A new encoding format (R/I/S/B/J/U variant) | `QISWaveEncoding.h` (`encodeX`) | `getBinaryCodeForInstr` dispatch **and** `getInstruction` dispatch **and** `qis_emit_validate.py` |
| A new relocation | `QISWaveLinker.h` (`R_QISWAVE_*`) + `QISWaveELFObjectWriter.cpp` | `qis_linker_validate.py` relocation list |
| A new ELF/linker/JIT feature | `qis_llvm_backend/QISWave{ELFObjectWriter,ELFObjectReader,Linker,GCSections,LTO,ThinLTO,JIT,JITExec}.cpp` | the matching `QISWAVE_*_DESIGN.md`, plus a root `qis_*_validate.py` if you want it audited |
| A new backend for another compiler | a **new top-level directory** `foo_qis_backend/` with `README.md`, `qis_foo_emitter/`, `tests/` | no root validator unless it carries C++ that cannot be compiled here |
| A new static auditor | repository root, name `qis_<area>_validate.py`; copy the shape of `qis_isel_validate.py` (`ROOT = Path(__file__).resolve().parent`, `[OK]`/`[MISS]` lines, score, exit code) | `Makefile` target and `.github/workflows/ci.yml` step — **only if it exits 0** |
| A new dependency-free reference model | beside the thing it models (`qis_llvm_backend/`, `qis_spec/`) with an `if __name__ == "__main__"` self-check | `docs/ARCHITECTURE.md` component map, README feature list |
| A new CI check | `.github/workflows/ci.yml` | `Makefile`, and record the observed exit code in `docs/REVIEW.md` §2 |
| Documentation | `docs/ARCHITECTURE.md` (how it fits), `docs/REVIEW.md` (evidence), `docs/LAYOUT.md` (this file), `README.md` (front door) | keep every link resolvable — `verify.py` checks the root README’s links |

## Conventions observed in the tree (follow them)

- **Validators** live at the root, are named `qis_<phase>_validate.py`, print a
  `[OK]`/`[MISS]` line per expected file, a per-category score, a `综合评分: N/N`
  line, and a `状态:` line. Exit 0 on success. They are Chinese-language output;
  set `PYTHONIOENCODING=utf-8` when capturing.
- **Design documents** live beside the code they describe, named
  `QISWAVE_<AREA>_DESIGN.md`, and are written before the code (Phase N → Phase N+1
  hand-off sentences at the end).
- **Python emitters** live in a package `<backend>_qis_emitter/` or
  `qis_<backend>_emitter/` with an `__init__.py` re-exporting the public names and a
  `demo.py` with a module-level `main()`.
- **Tests** live in `tests/` beside the component (backend directories) or in a
  repo-level `tests_*/` tree; they are named `test_<subject>.py`.
- **Fixtures** are checked in next to the code that greps them
  (`emit_test.s`, `legal_test.c`, `ra_test.c`, `lto_test.s`) — the validators search
  for section names such as `test_r_type` inside them, so renaming a section breaks
  a validator.

## Anti-patterns present here — do not extend them

| Pattern | Where | Why it hurts |
|---|---|---|
| A second opcode table | `QISWaveEncoding.h` vs `instr_emitter.py` (`Op`) vs the spec vs `riscv-qiswave.h` `UNSPEC_*` | four numbering schemes, no cross-check; any new instruction multiplies the drift |
| A README that advertises absent files | all three nested `README.md` files | readers cannot trust the structure sections; `verify.py` only checks the root README |
| A validator that requires an unexported file | `qis_llvm_validate.py`, `validate_tablegen.py` | permanently red CI signal, so "red" stops meaning "regression" |
| Orphan data at the root | `perf_report.json`, `verify_integration_report.json` | hash-gated, unreadable by any code here, implies an ownership that does not exist |
| Real-world patching in an ISA repo | `qis_patches.py` | monkey-patches monorepo physics modules; belongs where those modules live |
| Documentation claims retired by a banner instead of a redirect | `qis_spec/README.md`, `QIS-1_v1.0_spec.md` | the banner is the right instinct, but the referenced SSOT (`qis_rtl/qis_pkg.vh`, `docs/QIS_ISA_SPEC.md`) is outside the export |

## If this ever becomes buildable

The natural shape, consistent with upstream LLVM practice, would be:

```
qis_llvm_backend/
├── CMakeLists.txt            add_llvm_target(QISWaveCodeGen ...)
├── QISWave.td                target definition, includes the three below
├── QISWaveInstrInfo.td
├── QISWaveRegisterInfo.td
├── QISWaveISelPatterns.td
├── QISWaveInstrFormats.td
└── IntrinsicsQISWave.td
```

Those are exactly the files `QISWave.h:14` includes,
`QISWaveInstrInfo.cpp:31–56` references, and `qis_llvm_validate.py:113` /
`validate_tablegen.py` demand. Restoring them would turn rows 6–7 of the review's
command matrix green without changing a line of the existing C++ — and would let a
round-trip test catch the encoder defects (review F3–F8) that static auditing cannot.
