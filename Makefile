# qis-isa — convenience wrapper around the checks CI runs.
#
# Every recipe below is the exact command executed by .github/workflows/ci.yml.
# `make` is optional: this host may not have it, so CI invokes the commands
# directly. `cargo` is deliberately NOT part of `ci` — cargo refuses to build
# wop-llvm while this checkout sits inside the parent monorepo's cargo workspace
# (exit 101); the CI `wop-llvm` job runs it from a clean checkout instead.

PY ?= python
export PYTHONIOENCODING ?= utf-8

.DEFAULT_GOAL := ci
.PHONY: ci all verify validators scripts imports rust help

ci: verify validators scripts imports
all: ci

help:
	@echo "make verify      - hash gate, python compile, root README links (verify.py)"
	@echo "make validators  - the five static ISA auditors that exit 0"
	@echo "make scripts     - the three self-checking reference scripts"
	@echo "make imports     - import smoke tests for the Python packages"
	@echo "make rust        - cargo test for wop-llvm (needs a standalone checkout)"
	@echo "make ci          - verify + validators + scripts + imports"

verify:
	$(PY) verify.py

validators:
	$(PY) qis_isel_validate.py
	$(PY) qis_emit_validate.py
	$(PY) qis_ra_validate.py
	$(PY) qis_linker_validate.py

scripts:
	$(PY) qis_llvm_backend/isel_patterns.py
	$(PY) qis_llvm_backend/qis_lto_validate.py
	$(PY) qis_llvm_backend/test_qsl_to_qis2_e2e.py

imports:
	$(PY) -c "import qis_spec.qis_spec_build"
	$(PY) -c "import gcc_qis_backend.qis_gcc_emitter, gcc_qis_backend.qis_gcc_emitter.peephole"
	$(PY) -c "import llvm_qis_backend.qis_llvm_emitter, llvm_qis_backend.qis_llvm_emitter.instr_emitter, llvm_qis_backend.qis_llvm_emitter.pattern_match"

# Not part of `ci`: see the header comment.
rust:
	cd wop-llvm && cargo test --offline
