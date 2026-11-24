# QIS-1 Instruction Set & Encoding

QIS-1 variable-length instruction set: specification, opcode tables, encoders/decoders, ISA consistency validators, LLVM/GCC/PyTorch backend shims.

> One repository, one subproject. Part of a fine-grained portfolio extracted
> from the WeaveSummer monorepo (source commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`).

## What is in here

| Component | Files | Size |
|---|---:|---:|
| `qis_llvm_backend` | 65 | 548 KiB |
| `tests` | 7 | 94 KiB |
| `(root)` | 8 | 90 KiB |
| `tests_joint` | 7 | 82 KiB |
| `wop-llvm` | 14 | 73 KiB |
| `qis_spec` | 5 | 68 KiB |
| `gcc_qis_backend` | 9 | 59 KiB |
| `llvm_qis_backend` | 9 | 46 KiB |
| `qis_pytorch_backend` | 2 | 28 KiB |
| `tests_qis_spec` | 1 | 6 KiB |

127 files, 1.1 MiB.

## Quick start

```bash
git clone https://github.com/yuhang997613/qis-isa.git
cd qis-isa
python verify.py
```

## Verification

`python verify.py` checks every file hash in `PROVENANCE.json`, compiles the
Python sources and resolves README links. CI runs the same check.

## Provenance

Extracted from the WeaveSummer monorepo at commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`. Every file's
source path, source hash and export hash is recorded in `PROVENANCE.json`.

## License

MIT.
