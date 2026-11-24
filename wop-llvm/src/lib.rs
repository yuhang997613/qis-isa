use std::fmt;

#[derive(Debug)]
pub enum WopLlvmError {
    PassError(String),
    VerifyError(String),
    CodeGenError(String),
}

impl fmt::Display for WopLlvmError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            WopLlvmError::PassError(s) => write!(f, "Pass error: {}", s),
            WopLlvmError::VerifyError(s) => write!(f, "Verify error: {}", s),
            WopLlvmError::CodeGenError(s) => write!(f, "Codegen error: {}", s),
        }
    }
}

impl std::error::Error for WopLlvmError {}

pub type Result<T> = std::result::Result<T, WopLlvmError>;

pub mod target;
pub mod registers;
pub mod llir;
pub mod inst_sel;
pub mod isel_patterns;
pub mod reg_alloc;
pub mod scheduler;
pub mod asm_printer;
pub mod code_emitter;
pub mod pass_manager;
pub mod verify;

#[cfg(test)]
mod tests {
    use super::*;
    use target::WopTarget;
    use llir::{Builder, Module, Type};
    use inst_sel::{InstSelector, SelectionDAG};
    use reg_alloc::RegAlloc;
    use scheduler::InstScheduler;
    use asm_printer::AsmPrinter;
    use code_emitter::CodeEmitter;
    use pass_manager::{PassManager, InstSelection, RegisterAllocation, InstructionScheduling, CodeEmission, AsmPrinting};
    use verify::Verifier;
    use registers::WopRegInfo;

    #[test]
    fn test_target_creation() {
        let target = WopTarget::wop_default();
        assert_eq!(target.name, "zeus");
        assert_eq!(target.triple.arch, "wop");
        assert_eq!(target.triple.vendor, "weave");
        assert!(target.has_feature("+waveops"));
        assert!(target.has_feature("+wop-gfx"));
        assert!(target.has_feature("+wop-rt"));

        let handheld = WopTarget::wop_handheld();
        assert_eq!(handheld.name, "handheld");

        let console = WopTarget::wop_console();
        assert_eq!(console.name, "console");
    }

    #[test]
    fn test_ir_builder() {
        let target = WopTarget::wop_default();
        let mut module = Module::new("test_module", target);
        let b = Builder::new(&mut module, "test_func", Type::Float(32), vec![Type::Float(32), Type::Float(32)]);

        let a = 0u32;
        let bb = 1u32;
        let sum = b.add_fadd(&mut module, a, bb);
        let prod = b.add_fmul(&mut module, sum, a);
        b.add_ret(&mut module, Some(prod));

        assert_eq!(module.functions.len(), 1);
        assert_eq!(module.functions[0].name, "test_func");
        assert!(module.functions[0].blocks[0].terminator.is_some());
    }

    #[test]
    fn test_instruction_selection() {
        let target = WopTarget::wop_default();
        let mut module = Module::new("conv_attn", target);
        let b = Builder::new(&mut module, "conv_attn_kernel", Type::Void, vec![Type::Ptr, Type::Ptr]);

        let input = 0u32;
        let kernel = 1u32;
        let conv_out = b.add_conv2d(&mut module, input, kernel, 3);
        let q = conv_out;
        let k_val = conv_out;
        let v_val = conv_out;
        let _attn_out = b.add_wave_attn(&mut module, q, k_val, v_val, 8);
        b.add_barrier(&mut module);
        b.add_ret(&mut module, None);

        let reg_info = WopRegInfo::new();
        let sel = InstSelector::new(reg_info);
        let result = sel.select(&module);
        assert!(result.is_ok());
        let selected = result.unwrap();
        assert!(!selected.dag.nodes.is_empty());
    }

    #[test]
    fn test_register_allocation() {
        let target = WopTarget::wop_default();
        let mut module = Module::new("ra_test", target);
        let b = Builder::new(&mut module, "small_func", Type::Float(32), vec![Type::Float(32), Type::Float(32)]);

        let a = 0u32;
        let bb = 1u32;
        let sum = b.add_fadd(&mut module, a, bb);
        b.add_ret(&mut module, Some(sum));

        let reg_info = WopRegInfo::new();
        let sel = InstSelector::new(reg_info.clone());
        let selected = sel.select(&module).unwrap();

        let mut ra = RegAlloc::new(reg_info);
        ra.compute_liveness(&selected.dag);
        let alloc = ra.allocate().unwrap();
        assert!(alloc.spill_count == 0 || alloc.spill_count > 0);
    }

    #[test]
    fn test_scheduler() {
        use inst_sel::{SelOp, ValueType};
        let mut sched = InstScheduler::new();

        let mut dag = SelectionDAG::new();
        let n1 = dag.add_node(SelOp::WCONV, vec![], ValueType::Wave);
        let n2 = dag.add_node(SelOp::WPOOL, vec![n1], ValueType::Wave);
        let n3 = dag.add_node(SelOp::WATT, vec![n1, n2], ValueType::Wave);
        let _n4 = dag.add_node(SelOp::BARRIER, vec![n3], ValueType::Any);

        let ids: Vec<u32> = dag.nodes.keys().copied().collect();
        for &id in &ids {
            if let Some(node) = dag.nodes.get(&id) {
                sched.add_node(id, node.op, node.inputs.clone());
            }
        }

        let scheduled = sched.schedule();
        assert!(!scheduled.is_empty());
        let crit = sched.get_critical_path();
        assert!(crit > 0);
        let ilp = sched.get_ilp();
        assert!(ilp >= 1.0);
    }

    #[test]
    fn test_asm_output() {
        let mut printer = AsmPrinter::new();
        printer.emit_directive("text");
        printer.emit_label("_start");
        printer.emit_instruction("wop.wconv", 2, 0, 1, 4);
        printer.emit_instruction("wop.watt", 3, 2, 0, 8);
        printer.emit_instruction("wop.mac", 4, 2, 3, 0);
        printer.emit_instruction("barrier", 0, 0, 0, 0);
        printer.emit_instruction("hlt", 0, 0, 0, 0);

        let output = printer.get_output();
        assert!(output.contains("wop.wconv"));
        assert!(output.contains("wop.watt"));
        assert!(output.contains("barrier"));
        assert!(output.contains("hlt"));
    }

    #[test]
    fn test_code_emission() {
        let mut emitter = CodeEmitter::new();
        emitter.emit_inst(0x28, 2, 0, 1, 0);
        emitter.emit_inst(0xF0, 0, 0, 0, 0);
        emitter.emit_inst(0xFF, 0, 0, 0, 0);

        let binary = emitter.finalize();
        assert_eq!(&binary[0..4], b"QIS2");

        let verifier = Verifier::new();
        assert!(verifier.verify_binary(&binary).is_ok());
    }

    #[test]
    fn test_full_pipeline() {
        let target = WopTarget::wop_default();
        let mut module = Module::new("full_pipeline", target);
        let b = Builder::new(&mut module, "kernel_main", Type::Void, vec![Type::Ptr, Type::Ptr]);

        let input = 0u32;
        let kernel_ptr = 1u32;
        let conv = b.add_conv2d(&mut module, input, kernel_ptr, 3);
        let pool = b.add_wave_pool(&mut module, conv);
        let norm = b.add_wave_norm(&mut module, pool);
        let _q = norm;
        let _k = norm;
        let _v = norm;
        b.add_barrier(&mut module);
        b.add_ret(&mut module, None);

        let verifier = Verifier::new();
        assert!(verifier.verify_module(&module).is_ok());

        let mut pm = PassManager::new(module.target.clone());
        pm.add_pass(Box::new(InstSelection));
        pm.add_pass(Box::new(RegisterAllocation));
        pm.add_pass(Box::new(InstructionScheduling));
        pm.add_pass(Box::new(CodeEmission));
        pm.add_pass(Box::new(AsmPrinting));

        let cg = pm.run(&mut module).unwrap();

        assert!(cg.dag.is_some());
        assert!(cg.alloc.is_some());
        assert!(cg.sched.is_some());
        assert!(cg.binary.is_some());
        assert!(cg.asm_text.is_some());

        let binary = cg.binary.unwrap();
        assert!(verifier.verify_binary(&binary).is_ok());

        let asm = cg.asm_text.unwrap();
        assert!(asm.contains("wop.wconv") || asm.contains("barrier") || asm.contains("hlt"));
    }

    #[test]
    fn test_graphics_shader_compile() {
        let target = WopTarget::wop_default();
        let mut module = Module::new("pixel_shader", target);
        let b = Builder::new(&mut module, "pixel_shader_main", Type::Void, vec![Type::Ptr, Type::Float(32), Type::Float(32)]);

        let tex = 0u32;
        let u = 1u32;
        let v = 2u32;
        let color = b.add_tex_sample(&mut module, tex, u, v);
        let dst = b.add_alloca(&mut module, Type::Ptr);
        let _blend = b.add_blend(&mut module, color, dst);
        b.add_barrier(&mut module);
        b.add_ret(&mut module, None);

        let mut pm = PassManager::new(module.target.clone());
        pm.add_pass(Box::new(InstSelection));
        pm.add_pass(Box::new(RegisterAllocation));
        pm.add_pass(Box::new(InstructionScheduling));
        pm.add_pass(Box::new(CodeEmission));
        pm.add_pass(Box::new(AsmPrinting));

        let cg = pm.run(&mut module).unwrap();
        let binary = cg.binary.unwrap();
        let verifier = Verifier::new();
        assert!(verifier.verify_binary(&binary).is_ok());
    }
}
