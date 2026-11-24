# Review — QIS-1 Instruction Set & Encoding

Deep review of `qis-isa` as exported on 2026-11-25, at git `aee927a`, 127 files,
1,119,535 bytes.

**Verdict in one line:** the repository is a sound, honestly-gated *documentation
and static-audit snapshot* of a larger ISA project, and an unsound *implementation*
of an instruction set — the three encoders in the tree disagree, the shared field
packers corrupt immediates, and the LLVM target they serve cannot be built from
anything that was exported. Details and evidence below.

## 1. Method

Three registers are kept separate throughout:

- **observed** — a command was run here and its output is quoted.
- **inferred** — the quoted evidence supports the claim, but a component was not
  executed (all C++ claims are in this register: no LLVM toolchain is available
  and no `.td` layer was exported, so the C++ was *transcribed into Python* and the
  transcription exercised, not compiled).
- **assumed** — a premise supplied for the sake of the review.

What was done, in order:

1. Read every top-level document (`README.md`, `docs/ARCHITECTURE.md` — a 3-line
   stub before this pass, `PROVENANCE.json`, `LICENSE`, `.gitattributes`,
   `.gitignore`, `Makefile`, `.github/workflows/ci.yml`).
2. Read the specification (`qis_spec/QIS-1_v1.0_spec.md`, 631 lines; its `README.md`
   and build script) and every encoding table
   (`qis_llvm_backend/QISWaveEncoding.h`, `QISWave.h`, `QISWaveInstrInfo.*`,
   `QISWaveMCCodeEmitter.cpp`, `QISWaveDisassembler.cpp`,
   `llvm_qis_backend/qis_llvm_emitter/instr_emitter.py`,
   `qis_llvm_backend/pop_isa_map.py`,
   `gcc_qis_backend/gcc/config/riscv/riscv-qiswave.h`).
3. Read all five root validators and the two backend audits, to establish *what
   they actually check* (structure, not behaviour).
4. Ran every self-check the repository advertises, plus import smoke tests, the
   spec build, the Rust sketch, and a pytest control experiment.
5. Wrote three throwaway probes in `%TEMP%` (no repository file was touched):
   - `probe_encode.py` — exercised the real Python emitter, and transcribed
     `encodeR/I/S/B/J/U` + `decodeR/I/S/B/J/U` from the C++ to test round-trip;
   - `probe2.py` — NOP word decode, PSI register numbering, field-overlap bit maps;
   - `count_probe.py` — instruction counts per source.
6. Wrote the documents, then re-ran the gate.

Environment: Windows, Python 3.13.5 (`D:\soft\anaconda3`), cargo present, pandoc
present, make **absent**, ruff **absent**, torch present. No network, no installs.

## 2. Commands and exit codes

All commands run from the repository root unless noted. `[OK]`/`[MISS]`/scores are
quoted from the actual output.

| # | Command | Exit | Observed (abridged) |
|---:|---|---:|---|
| 1 | `python verify.py` | **0** | `ok provenance` / `ok python-compile` / `ok readme-links` / `PASS` |
| 2 | `python qis_isel_validate.py` | **0** | `Phase 3 落地 17 个文件`, `[MISS] IntrinsicsQISWave.td 缺失`, `综合评分: 40/40 = 100/100` |
| 3 | `python qis_emit_validate.py` | **0** | `158/158 = 100/100`, `Opcode: 24/24`, `助记符: 50/50`, `测试段: 17/17` |
| 4 | `python qis_ra_validate.py` | **0** | `40/40 = 100/100`, `TM 集成 hook: 3/3` |
| 5 | `python qis_linker_validate.py` | **0** | `93/93 = 100/100`, `Relocation 类型 (11 个)` all OK |
| 6 | `python qis_llvm_validate.py` | **1** | `扫描目录: qis_llvm_backend` → `找到 0 个 .td 文件` → `FileNotFoundError: …/QISWaveInstrInfo.td` (traceback at `qis_llvm_validate.py:113`) |
| 7 | `python qis_llvm_backend/validate_tablegen.py` | **1** | `[FAIL] 主 TableGen 文件: QISWave.td 不存在` → `[FAIL] 文件缺失, 终止验证` |
| 8 | `python qis_llvm_backend/isel_patterns.py` | **0** | `[PASS] 所有 15 条 pattern 匹配并发射成功, 覆盖率 15/15 = 100%` |
| 9 | `python qis_llvm_backend/qis_lto_validate.py` | **0** | `通过: 12 失败: 0 完成度: 100.0%`, `Phase 7 全部通过` |
| 10 | `python qis_llvm_backend/test_qsl_to_qis2_e2e.py` | **0** | `33/33 QIS-1 指令全覆盖`, `Total: 42, Passed: 42, Failed: 0` |
| 11 | `python -m llvm_qis_backend.qis_llvm_emitter.demo` | **1** | `SyntaxError: Line 2: '    # QIS 汇编: …' -> Cannot parse` |
| 12 | `python -m gcc_qis_backend.qis_gcc_emitter.demo` | **0** | `统计: {'applied': 2, 'by_pattern': {'mul+add → MAC': 2}}` |
| 13 | import smoke: `qis_spec.qis_spec_build`, `gcc_qis_backend.qis_gcc_emitter[.peephole]`, `llvm_qis_backend.qis_llvm_emitter[.instr_emitter,.pattern_match]` | **0** ×6 | `OK <module>` each |
| 14 | import smoke: `qis_pytorch_backend/qis_ops.py`, `qis_llvm_backend/{isel_patterns,pop_isa_map,validate_tablegen}.py`, `qis_patches.py` | **0** ×5 | loaded via `importlib`, `qis_ops` exposes `qent`, `qft`, `qq`, `qwt` |
| 15 | `python qis_spec/qis_spec_build.py --format html --output-dir %TEMP%\qis_spec_out` | **0** | `[OK] 成功 html → QIS-1_v1.0_spec.html (38.0 KB)` |
| 16 | `cargo test --offline` in a copy of `wop-llvm` under `%TEMP%` | **0** | `test result: ok. 9 passed; 0 failed` |
| 17 | `python -m pytest tests_qis_spec -q` | **2** | `ERROR collecting test session` — `FileNotFoundError: …WeaveSummer\.dsh_tmp` |
| 18 | `python -m pytest <trivial test> -q` in `%TEMP%` | **2** | same shape — `FileNotFoundError: C:\Users\lenovo\pytorch` |
| 19 | `python -m pytest tests -q` | **2** | same collection failure as #17 |
| 20 | `cargo check --offline` in `wop-llvm` **in place** | **101** | `current package believes it's in a workspace when it's not` (parent monorepo `Cargo.toml`) |
| 21 | `git log --oneline -5` / `git status --porcelain` | **0** | one commit `aee927a`; clean tree |
| 22 | `python %TEMP%\qis_probe\{probe_encode,probe2,count_probe}.py` | **0** ×3 | analysis output quoted in §4 |

Notes that matter for interpreting the table:

- **#17/#18 together** are the control experiment: pytest fails identically on a
  one-assert test *outside* this repository, so rows 17 and 19 are an environment
  defect, not a repository signal. pytest was therefore not used as evidence
  anywhere and is not in CI.
- **#20 is environmental**, not a defect of the crate: the parent WeaveSummer
  directory is a cargo workspace that does not list `wop-llvm`. Row 16 (a clean copy
  in `%TEMP%`, equivalent to a fresh checkout) is the meaningful result, and is what
  CI replicates.
- **#2** exits 0 while printing `[MISS] IntrinsicsQISWave.td`. That is transparent
  but worth stating plainly: a green validator does not mean every expected file is
  present.

## 3. What the validators actually check

Every root validator is a **static text audit**. `qis_isel_validate.py`, for
example, reads the 17 C++ files, counts lines, and greps for class names, method
names, `setOperationAction`/`addRegisterClass` call sites and test sections, then
prints `40/40 = 100/100`. No C++ is compiled, no encoding is executed, no
instruction is simulated. `qis_emit_validate.py` (158 checks) and
`qis_linker_validate.py` (93 checks) are the same pattern.

This is a legitimate design for a repository that cannot build its own C++, and the
output is unusually honest about being a "Phase N 静态分析". But the score is a
**presence metric**, not a correctness metric. The defects in §4 (F3–F8) live inside
files that these validators count as `[OK]`.

## 4. Findings

Severity is assigned by blast radius for a consumer of the ISA data.

### F1 — Version drift: six instruction counts, four version labels, three opcode tables (High)

Observed counts, each from a different source file:

| Count | Source | Basis |
|---:|---|---|
| 18 | `qis_spec/QIS-1_v1.0_spec.md` §2.1–2.2 | 4 QOP + 4 WOP + 4 MOP + 3 TOP + 3 SYS |
| 20 | `qis_llvm_backend/QIS_LLVM_LEGEND_PLAN.md` §1 | heading "完整指令 Legend (20 条核心)" |
| 23 | `perf_report.json` | `pcu_constants.instructions = 23`, 7 families (QOP/WOP/MOP/TOP/POP/EMQ/SYS) |
| 18 declared, "27" claimed | `gcc_qis_backend/gcc/config/riscv/riscv-qiswave.h` | comment `/* 27 条 QIS 指令的 UNSPEC 常量 */` above an 18-entry `enum qis_unspec` |
| 39 opcodes / 50 mnemonics / 43 `Op` members | `QISWaveEncoding.h`, `instr_emitter.py` | counted by probe |
| 45 | `qis_spec/README.md` line 9, `QIS-1_v1.0_spec.md` line 20 | banner: "现行 SSOT = QIS-1 v3.3: 45 条指令 / 12 功能族" |

Version labels present: **v1.0** (spec), **v3.0** (`pop_isa_map.py` docstring),
**v3.3** (banners), **v3.4** (`instr_emitter.py` `Op` comments).

Opcode numbers for the same mnemonic differ across three tables (see README
§"Three encodings disagree"), e.g. `WCONV` is `0x10` in the spec, `0x20` in
`QISWaveEncoding.h`. Register files differ too: the spec §8.1 lists
`f0–f31` / `m0–m15` / `v0–v7` / `STATE`; the backend has GPR 32×32-bit / PSI
16×16-bit / ACC 1×64-bit.

*Impact:* no consumer can cite "the QIS-1 opcode for X" from this repository
without naming a version and a file. *Mitigation already present:* the v3.3 banners
are explicit that v1.0 is historical — the drift is documented, just not resolved.
*Action:* declare one canonical table per version inside this repository, or make
every table carry a `# version:` header that a validator cross-checks.

### F2 — The LLVM target cannot be built, and two validators prove it by crashing (High)

Observed: zero `.td` files in the entire tree (`Get-ChildItem -Recurse -Filter *.td`
→ 0); no `CMakeLists.txt` at root or in `qis_llvm_backend/`.

Root causes visible in source:

- `QISWave.h:14` — `#include "llvm/IR/IntrinsicsQISWave.h"` (a generated header).
- `QISWaveInstrInfo.cpp:31,33,41,49,56,227` — `QISWave::GPRRegClass`,
  `QISWave::ADD`, `QISWave::WCONV_RR`, `QISWave::COPY_TO_PSI`, `QISWave::JALR`:
  all TableGen-generated. Note `WCONV_RR` here vs `WCONV` in the emitter — the two
  files do not even agree on the generated symbol names, which is what one expects
  from code that was never compiled together.
- `qis_llvm_validate.py:113` reads `QISWaveInstrInfo.td` unconditionally;
  `validate_tablegen.py` requires `QISWave.td`. Both crash/fail (rows 6–7).
- `qis_isel_validate.py:128` lists `IntrinsicsQISWave.td` among expected files and
  reports it `[MISS]`.

*Impact:* every claim of the form "LLVM backend implements X" is a claim about
source text. *Action:* either export the `.td` layer and a `CMakeLists.txt`, or
rename the directory to make it a design reference and remove the validator
expectations. As it stands, two of seven self-checks are red for a structural
reason that cannot be fixed inside this repository.

### F3 — The shared field packers corrupt immediates and registers (High, inferred)

The C++ `encodeI/S/B/J` in `QISWaveEncoding.h` are not merely undocumented — their
field placement overlaps other fields. Transcribed and exercised (probe #22):

| Instruction written | Word emitted | Decoded back |
|---|---|---|
| `addi r3, r5, 0x123` (`encodeI`, header:148) | `0x00AB1910` | `rd=11`, `rs1=5`, `imm=0xA` |
| `sw r7, 0x123(r5)` (`encodeS`, header:160) | `0x12053DF1` | `rs2=7`, `rs1=5`, `imm=0x13B` (funct3 read back as 5, f7 as 4) |
| `beq r1, r2, +0x40` (`encodeB`, header:174) | `0x04011763` | `rs1=1`, `rs2=2`, `imm=0x4E` |
| `jal r3, +0x400` (`encodeJ`, header:200) | `0x00130062` | `imm=0x30800` (and `rd` is not decoded at all) |
| `lui r3, 0x12345000` (`encodeU`, header:192) | `0x091B2880` | decoder's `word & 0xFFFFF000` = `0x091B2000` |

Bit-level cause, computed in probe #22:

```
encodeI: op<<0 f3<<8 rd<<16 rs1<<21 imm12<<11 f7<<26
  bits 16–20 shared by rd and imm[5:9]
  bits 21–22 shared by rs1 and imm[10:11]
  → 23 of 32 bits uniquely assigned, 7 collisions

encodeS: imm[4:0]<<7 vs f3<<8
  bits 7,8,9,10,11 collide (op[7], f3[0:2], rs2[0])
```

The disassembler reads the fields it *expects* (`decodeI` takes `rd` from `[20:16]`
and `imm` from `[31:20]`), so encoder and decoder were written to two different
layouts. Only R-type is self-consistent — `add r3,r5,r7` round-trips exactly.

*Impact:* any downstream user of `encodeI/S/B/J` gets silently wrong code. *Action:*
fix the shifts (`imm<<20` for I-type, RISC-V-style split for S/B/J), or replace the
helpers with the disassembler's layout and add a round-trip test — see F13.

### F4 — `NOP` emits a RISC-V word and disassembles as `OR` (Medium, inferred)

`QISWaveMCCodeEmitter.cpp:147` — `case QISWave::NOP: return 0x00000013;`
("ADDI x0, x0, 0 (standard NOP)"). Under this repository's own opcode table the low
byte `0x13` is `OP_QRD`, and `lookupLLVMOpcode(F3_RR, F7_NORMAL, 0x13)` returns
`QISWave::OR` (probe #22). The file's own opcode enum has no `0x13` entry for
NOP — NOP is `0x00`.

*Impact:* NOP is invisible in disassembly and becomes an arithmetic op. *Action:*
emit `OP_NOP` (`0x00`) with a reserved encoding, or teach the disassembler about
`0x13`.

### F5 — PSI register numbering contradicts itself (Medium, inferred)

Three encodings of the same register class:

```
QISWaveEncoding.h  encodePSI(N)               = 32 + (N & 0x1F)   → P0 = 32
MCCodeEmitter.cpp  encodePhysReg(Pn)          = Reg - P0          → P0 = 0
Disassembler.cpp   decodePhysReg(x)           = x<32 → R(x); 32..47 → P(x-32)
```

So `P0` is emitted as `0` and read back as `R0`; `P1` → `R1`; `P15` → `R15`. The
`REG_PSI_BASE = 32` constant documented as an invariant in `QISWaveEncoding.h:107`
is not what the emitter does.

*Impact:* every spilled or passed PSI value silently becomes a GPR. *Action:* delete
one of the two mappings; the header constant is the one the disassembler implements.

### F6 — The Python reference emitter is lossy, and validates nothing (High, observed)

`llvm_qis_backend/qis_llvm_emitter/instr_emitter.py`, exercised directly (probe #22):

```
enc(BARRIER) = 0x00000030   enc(TTC) = 0x00000030   collide=True
enc(HLT)     = 0x0000003F   → decode_word → NOP      (silent misdecode)
BARRIER round-trip: in=BARRIER word=0x00000030 out=TTC     op_match=False
HLT     round-trip: in=HLT     word=0x0000003F out=NOP     op_match=False
imm=0x3FFF → 0x3FFF ; imm=0x4000 → 0x0000 ; imm=0x7FFF → 0x3FFF ; imm=-1 → 0x3FFF
```

Causes: `encode_inst` masks the opcode to 6 bits (`op_low = int(op) & 0x3F`), stores
4-bit registers and a 14-bit immediate; the range check
`0 <= (imm & 0x3FFF) <= 0x3FFF` (line 162) is a tautology, so out-of-range
immediates are silently truncated instead of rejected.

The module docstring claims the emitter "默认使用 8-bit" opcode and offers
`encode_inst_8bit`, but no such function exists; `encode_inst_extended` also
truncates to 6 bits and then ORs the high 2 bits into `[1:0]`, which overwrite
`op_low`. The `BARRIER` collision *is* documented (lines 26–34, 211–217), the `HLT`
misdecode is not.

*Impact:* a `.qis2` file produced by the documented path can contain a halt that
executes as a nop, or a barrier that executes as TTC. *Action:* implement the
promised 8-bit path or reject opcodes > 0x3F; add a `decode→encode` equality test
over all `Op` members (that one test finds HLT and BARRIER immediately).

### F7 — `LUI`/`AUIPC` drop their immediate (Medium, inferred)

`QISWaveMCCodeEmitter.cpp:114–115` dispatch `LUI`/`AUIPC` with `F3_RR`, so
`getBinaryCodeForInstr` ends in `encodeR`, which never reads `Imm`. Probe:

```
lui r3, 0x12345000 → 0x00600080
lui r3, 0x00001000 → 0x00600080   identical=True
```

`encodeU` (header:192) exists but is unreachable — no dispatch case uses `F3_*` that
maps to it, and no decoder path calls `decodeU` except through `lookupLLVMOpcode`.

*Impact:* every 20-bit constant load compiles to the same wrong word. *Action:* give
`LUI`/`AUIPC` a real U-type dispatch (a `F3_U`), call `encodeU`, and wire `decodeU`
into `getInstruction`.

### F8 — Fixup kinds are cast into LLVM's `MCFixupKind` at offset 0 (Medium, inferred)

`QISWaveEncoding.h:119–129` numbers `fixup_qiswave_call = 0 … fixup_qiswave_relax = 7`.
`QISWaveMCCodeEmitter.cpp:175` does `MCFixup::create(0, Expr, (MCFixupKind)FixupKind)`.
In LLVM, target-specific fixups must start at `FirstTargetFixupKind`; value 0 is
`FK_NONE` and 1–7 collide with `FK_Data_1/2/4/8`, `FK_PCRel_*`. The seven declared
kinds therefore alias core fixups.

*Impact:* relocation kinds would be misinterpreted by `MCAsmBackend`. *Action:*
`NumTargetFixupKinds` must live after `FirstTargetFixupKind`, as upstream targets do.

### F9 — The advertised demo is broken (Low, observed)

`python -m llvm_qis_backend.qis_llvm_emitter.demo` → exit 1,
`SyntaxError: Line 2: '    # QIS 汇编: …' -> Cannot parse`.
`demo.py:34–39` uses `#` both as a comment and as an immediate prefix; the parser
(`instr_emitter.py:252–257`) strips only `//` and `;`. The GCC demo works
(`gcc_qis_backend/README.md` is the better entry point).

### F10 — Two of three pytest trees are not self-contained (Medium, observed by inspection)

`tests/` and `tests_joint/` import modules that were not exported:
`weave_summer_os.*` (51 matching lines), `nostos.*` (21), `qsl_compiler*` (17),
`pcu_definition` (11), `papercrane.*`, `global_*`. `tests/conftest.py:32,39,107`
alone pulls `global_toolchain_adapter`, `crane_self_ref_emergence` and
`nostos.desktop.ui`. Only `tests_qis_spec/` targets a module inside this repository.
Neither tree can pass in a clean checkout of this repository alone, and neither is
wired into CI (which is the right call, but should be stated in the README — it now
is).

### F11 — Nested READMEs advertise files that do not exist; the gate does not check them (Low, observed)

`verify.py:78–91` link-checks **only the root** `README.md`. Consequently these
dangling references are green:

| Referenced | Where | Exists |
|---|---|---|
| `RISCV/RISCVInstrInfoXqiswave.td` | `llvm_qis_backend/README.md` structure | no |
| `RISCV/RISCVRegisterInfoXqiswave.td` | same | no |
| `gcc/common/config/riscv/riscv-qiswave-c.c` | `gcc_qis_backend/README.md` | no |
| `qis_formal/QIS_Formal.v` | `llvm_qis_backend/README.md` | no |
| `../qis_debugger.py` | both backend READMEs | no |
| `metadata.xml`, spec `.pdf`/`.epub`/`.docx` | `qis_spec/README.md` | no (only `.md`, `.html`, `.css`) |
| `qis_spec/QIS-1_v1.0_spec.pdf` asserted by `tests_qis_spec` | `TestReport.test_metadata_xml` | no |

The `qis_spec/README.md` asset table describes a five-format publication; only the
Markdown and HTML survived the export.

### F12 — Two orphaned, hash-gated root JSONs (Low, observed)

`perf_report.json` (14.9 KB) and `verify_integration_report.json` (7.3 KB) parse as
valid JSON but belong to other subprojects: the first is `perf_eval.py` output about
a `qis_pcu_v3` chip (cells, TSMC N5/N4/N3 process binding, IPC 0.0025), the second
is a desktop-GUI integration run (13 windows, quantum API probes, screenshots under
`C:\…\WeaveSummer\screenshots\`). No file in this repository reads either. They are
listed in `PROVENANCE.json`, so removing them would fail the hash gate.

### F13 — Nothing tests a round trip (Medium)

There is no test, in either language, that encodes an instruction and decodes it
back and compares. That single missing test is the common cause of F3, F4, F5, F6
and F7 — each was found in minutes by writing that test outside the repository.
`tests/test_isa_encoder_crosscheck.py` (31.7 KB) looks like it should be that test,
but it imports `qsl_compiler_v2` and `nostos.isa.ssot` (F10), so it has never run
here.

### F14 — The spec's encoding is not implemented (Medium)

`QIS-1_v1.0_spec.md` §2.3 and Appendix A.3 define a 4–1032-bit variable-length
format with a 2-bit family prefix; Appendix A.1 defines a 32-bit
`[31:18 imm][17:14 rs2][13:10 rs1][9:6 rd][5:0 op]` layout. Neither matches
`QISWaveEncoding.h` (8-bit opcode, funct3/funct7) nor `instr_emitter.py` (6-bit
opcode). The v3.3 banner's "定长 4B + 0x80 宽两字" scheme is also absent. So of the
three encoding schemes the repository talks about, **none is implemented end to
end**, and the one that is partially implemented (QISWave) is the one with no spec
document in the tree.

### F15 — GCC UNSPEC set is a fourth taxonomy (Low, observed)

`riscv-qiswave.h` declares 18 `UNSPEC_*` values (comment claims 27) including
`UNSPEC_TTM`, `UNSPEC_TTQ`, `UNSPEC_POP_POE`, `UNSPEC_POP_PTR`, `UNSPEC_POP_PQC`,
`UNSPEC_EMQ_RABI`, `UNSPEC_EMQ_CPMG` — mnemonics that appear in no other table in
this repository (POP appears only in `pop_isa_map.py` and `perf_report.json`).

### F16 — `qis_patches.py` is not ISA code (Info)

It monkey-patches `dual_domain_bridge` (`TunnelingTwoWayConverter.__init__`,
`QuantumState`) to tune TTC fidelity, PCU utilisation and eMRAM pre-allocation. It
imports cleanly (imports are function-local) but has no effect on anything in this
repository, and its subject matter belongs to the monorepo. It is the only root
Python file with no ISA content.

### F17 — Anonymisation placeholder left inside a runnable script (Low, observed)

`qis_llvm_backend/test_qsl_to_qis2_e2e.py:46` contains verbatim:

```python
ROOT = Path("[ANONYMIZED-PATH]").resolve()
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "qis_llvm_backend"))
sys.path.insert(0, str(ROOT / "gcc_qis_backend"))
```

The export pipeline replaced an absolute path with the literal string
`[ANONYMIZED-PATH]` (and the Author line at :25 with `[ANONYMIZED]`), so `ROOT`
resolves to a non-existent directory under the current working directory. The script
still passes 42/42 because it imports nothing from those paths — but any other file
in the export that had depended on such a `ROOT` would fail only when run from a
different directory, which is exactly the kind of defect a CI run from a clean
checkout is supposed to catch and this one cannot. No other file in the tree
contains the marker.

### F18 — Dead tables and unreachable encode/decode paths (Low, observed)

`qis_emit_validate.py` scores `助记符: 50/50` on `MNEMONIC_TABLE`, but nothing reads
that table. Symbol-use counts across `*.py`/`*.c`/`*.cpp`/`*.h`:

| Symbol | References | Reachable? |
|---|---:|---|
| `MNEMONIC_TABLE` | 4, all inside `QISWaveEncoding.h` (declaration, `MNEMONIC_COUNT`, `findMnemonic`) | **No** — no emitter, printer or parser consumes it |
| `findMnemonic` | 1 (its own definition) | **No** |
| `MnemonicInfo::IsQIS` | 1 (declaration) | **No** — the 22 `true` flags are never read |
| `encodePSI` / `encodeACC` | 1 each (definitions) | **No** — `MCCodeEmitter` uses its own `encodePhysReg`, which disagrees (F5) |
| `encodeU` | 4: definition, `MCCodeEmitter::encodeU` stub, header decl, validator | **No** — the stub returns 0 and no dispatch case reaches it (F7) |
| `decodeU` | 3: definition, header decl, validator | **No** — `getInstruction` has no `F3` case that calls it |
| `perf_report.json`, `verify_integration_report.json` | 0 readers | **No** (F12) |
| `tests/`, `tests_joint/` (16 files) | n/a | **No** — cannot import their dependencies (F10) |

Four separate dead surfaces (a mnemonic table, a register-encoder, a U-type
encoder/decoder pair, and two test trees) is the pattern to watch:
`qis_emit_validate.py` rewards *presence*, so a table that nothing uses still scores
100%. When adding a validator, count a symbol as present only if something other than
its own file references it.

## 5. What is sound

Not everything here needs fixing. These hold up:

- **The hash gate is real and meaningful** (`verify.py`): it verifies existence,
  SHA-256 of every provenance entry, `py_compile`s every Python file, and resolves
  root-README links. Text hashing normalises CRLF→LF, and `.gitattributes` pins
  `* -text`, so the gate is line-ending robust. It goes green from a clean tree.
- **Validators are transparent about being static.** They print `[MISS]` rather
  than pretending, and their output names the phase and file count. A reader is not
  misled about *method*, only potentially about *correctness* (F1–F8).
- **The Python reference models genuinely run, dependency-free, and self-check**:
  `isel_patterns.py` 15/15, `qis_lto_validate.py` 12/12,
  `test_qsl_to_qis2_e2e.py` 42/42 over 33 opcodes. These are the most valuable
  executable artefacts in the repository.
- **The Rust sketch is independently real**: 13 files, zero dependencies,
  `cargo test` → 9 passed. It is the only component with executable unit tests.
- **The drift is documented, not hidden.** The v3.3 banners in
  `qis_spec/README.md:9` and `QIS-1_v1.0_spec.md:20` state exactly which document is
  historical and where the current SSOT lives.
- **Licensing is unambiguous** for this tree: MIT (`LICENSE`).

## 6. Readiness verdict

| Intended use | Verdict | Why |
|---|---|---|
| Read/publish the QIS-1 v1.0 standard | **Ready** | complete, self-contained, rendered HTML builds (exit 0) |
| Cite QIS-1 opcodes/latencies as authoritative | **Not ready** | F1: 6 counts, 4 version labels, 3 opcode tables, no SSOT here |
| Use as an LLVM/GCC backend | **Not ready** | F2: no `.td`, no CMake, generated symbols missing, 2 validators red |
| Emit `.qis2` with the Python emitter | **Not ready for production** | F6: `BARRIER`→`TTC`, `HLT`→`NOP`, silent immediate truncation |
| Build a hardware/emulator model from the encoding tables | **Not ready** | F3/F4/F5/F7: field layout inconsistent between encoder and decoder |
| Audit backend completeness / track phase progress | **Ready** | that is precisely what the validators do, and they are green |
| Prototype ISA algorithms in Python or PyTorch | **Ready** | reference models and `qis_ops.py` import and run |
| Use as a CI integrity gate for the artefact itself | **Ready** | `verify.py` + 8 green checks; CI now runs exactly these |
| Use `tests/` or `tests_joint/` as the test suite | **Not ready** | F10: imports modules outside the export |

**Overall:** PASS as a *documentation + static-audit snapshot*. NOT READY as an
*instruction-set implementation or toolchain*. The gap between those two verdicts is
entirely explained by F2 (unbuildable C++) plus F13 (no round-trip test): the code
that would expose F3–F8 has never been executed.

Prioritised remediation, cheapest first:

1. Add one round-trip test (encode→decode→compare) over both encoders. It will fail
   on F3/F4/F5/F6/F7 immediately and stays valuable afterwards.
2. Fix or delete the two red validators so "green" means "everything advertised
   exists" (F2).
3. Make `instr_emitter` reject opcodes it cannot represent instead of truncating
   (F6) — a correctness cliff at a documented boundary is better than silent loss.
4. Add a `# version:` header to every opcode table and a validator that cross-checks
   them (F1).
5. Extend `verify.py` link checking to every `README.md` in the tree (F11).

## 7. Limits of this review

- **No C++ was compiled** (no LLVM source tree, no network). All statements about
  the C++ encoders/decoders are *inferred* from a faithful transcription of their
  field arithmetic, quoted in §4 and reproducible with the appendix script. The
  conclusions about F3/F4/F5/F7/F8 are strong because the arithmetic is simple and
  the two sides were transcribed independently, but they are not "ran it" results.
- **`make` is not installed** on this host, so the `Makefile` was not executed. CI
  therefore calls the same commands directly, and the `Makefile` is a convenience
  wrapper whose recipes are byte-identical to the CI steps.
- **pytest could not be used** (environment-wide collection failure, rows 17–18), so
  no statement here is based on a pytest outcome.
- The `--format epub/docx/pdf` paths of the spec builder were not exercised (pandoc
  is present, but only HTML was run); their absence from the export (F11) means the
  assertions in `tests_qis_spec` around `metadata.xml` would fail.
- Only the exported tree was reviewed. Claims about `qis_rtl/qis_pkg.vh`,
  `docs/QIS_ISA_SPEC.md`, `qsl_compiler` or `nostos.isa.ssot` are limited to how
  this repository references them.

## Appendix — reproducing the encoding findings

Write to `%TEMP%\probe.py` and run `python %TEMP%\probe.py` from the repository root.
It needs no third-party packages and writes nothing into the repository.

```python
import sys
sys.path.insert(0, ".")                       # repository root
from llvm_qis_backend.qis_llvm_emitter import instr_emitter as ie

# --- F6: the Python emitter ---
print("enc(BARRIER)=0x%08X enc(TTC)=0x%08X" % (
    ie.encode_inst(ie.Op.BARRIER, 0, 0, 0, 0), ie.encode_inst(ie.Op.TTC, 0, 0, 0, 0)))
w = ie.encode_inst(ie.Op.HLT, 0, 0, 0, 0)
print("HLT word=0x%08X decodes as %s" % (w, ie.decode_word(w).op.name))
print("imm 0x4000 -> word 0x%08X -> imm 0x%04X" % (
    ie.encode_inst(ie.Op.WCONV, 1, 2, 3, 0x4000),
    ie.decode_word(ie.encode_inst(ie.Op.WCONV, 1, 2, 3, 0x4000)).imm))

# --- F3/F4/F7: transcription of QISWaveEncoding.h + QISWaveDisassembler.cpp ---
def encodeR(op, f3, rs2, rs1, rd, f7):        # header:136
    return ((op & 0xFF) | ((f3 & 7) << 8) | ((rs2 & 0x1F) << 11) |
            ((rs1 & 0x1F) << 16) | ((rd & 0x1F) << 21) |
            ((f7 & 0xF) << 26) | ((op & 3) << 30))

def encodeI(op, f3, rd, rs1, imm, f7):        # header:148
    return ((op & 0xFF) | ((f3 & 7) << 8) | ((rd & 0x1F) << 16) |
            ((rs1 & 0x1F) << 21) | ((imm & 0xFFF) << 11) | ((f7 & 0xF) << 26))

def decodeI(b):                               # Disassembler.cpp:124
    imm = (b >> 20) & 0xFFF
    return dict(rd=(b >> 16) & 0x1F, rs1=(b >> 21) & 0x1F,
                imm=(imm - 0x1000 if imm & 0x800 else imm))

w = encodeI(0x10, 1, 3, 5, 0x123, 0)          # addi r3, r5, 0x123
print("I-type word=0x%08X -> %s   (wrote rd=3 imm=0x123)" % (w, decodeI(w)))
print("R-type add r3,r5,r7 word=0x%08X" % encodeR(0x10, 0, 7, 5, 3, 0))
print("NOP 0x00000013 -> lookupLLVMOpcode(RR,NORMAL,0x13) = OR  (OP_QRD table entry)")
print("LUI imm dropped: 0x%08X vs 0x%08X" % (
    encodeR(0x80, 0, 0, 0, 3, 0), encodeR(0x80, 0, 0, 0, 3, 0)))
```

Observed output (this review, verbatim — exit 0):

```
enc(BARRIER)=0x00000030 enc(TTC)=0x00000030
HLT word=0x0000003F decodes as NOP
imm 0x4000 -> word 0x0000C850 -> imm 0x0000
I-type word=0x00AB1910 -> {'rd': 11, 'rs1': 5, 'imm': 10}   (wrote rd=3 imm=0x123)
R-type add r3,r5,r7 word=0x00653810
NOP 0x00000013 -> lookupLLVMOpcode(RR,NORMAL,0x13) = OR  (OP_QRD table entry)
LUI imm dropped: 0x00600080 vs 0x00600080
```

The last line is two encodings of `lui` with different immediates producing the
same word: the assertion is that they *must* differ, and they do not.
