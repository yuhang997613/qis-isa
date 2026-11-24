use super::code_emitter::CodeEmitter;
use super::inst_sel::{InstSelector, SelectionDAG, SelOp};
use super::llir::Module;
use super::reg_alloc::{AllocationResult, RegAlloc};
use super::registers::WopRegInfo;
use super::scheduler::{InstScheduler, ScheduledInst};
use super::target::WopTarget;
use super::asm_printer::AsmPrinter;
use crate::{Result, WopLlvmError};

pub struct CodeGenContext {
    pub target: WopTarget,
    pub reg_info: WopRegInfo,
    pub dag: Option<SelectionDAG>,
    pub alloc: Option<AllocationResult>,
    pub sched: Option<Vec<ScheduledInst>>,
    pub binary: Option<Vec<u8>>,
    pub asm_text: Option<String>,
}

pub trait Pass {
    fn name(&self) -> &str;
    fn run(&self, module: &mut Module, cg: &mut CodeGenContext) -> Result<()>;
}

pub struct PassManager {
    passes: Vec<Box<dyn Pass>>,
}

impl PassManager {
    pub fn new(_target: WopTarget) -> Self {
        Self { passes: Vec::new() }
    }

    pub fn add_pass(&mut self, pass: Box<dyn Pass>) {
        self.passes.push(pass);
    }

    pub fn run(&self, module: &mut Module) -> Result<CodeGenContext> {
        let mut cg = CodeGenContext {
            target: module.target.clone(),
            reg_info: WopRegInfo::new(),
            dag: None,
            alloc: None,
            sched: None,
            binary: None,
            asm_text: None,
        };

        for pass in &self.passes {
            pass.run(module, &mut cg)?;
        }

        Ok(cg)
    }
}

pub struct InstCombine;
impl Pass for InstCombine {
    fn name(&self) -> &str { "instcombine" }
    fn run(&self, _module: &mut Module, _cg: &mut CodeGenContext) -> Result<()> {
        Ok(())
    }
}

pub struct DCE;
impl Pass for DCE {
    fn name(&self) -> &str { "dce" }
    fn run(&self, _module: &mut Module, _cg: &mut CodeGenContext) -> Result<()> {
        Ok(())
    }
}

pub struct InstSelection;
impl Pass for InstSelection {
    fn name(&self) -> &str { "instsel" }
    fn run(&self, module: &mut Module, cg: &mut CodeGenContext) -> Result<()> {
        let sel = InstSelector::new(cg.reg_info.clone());
        let selected = sel.select(module)?;
        cg.dag = Some(selected.dag);
        Ok(())
    }
}

pub struct RegisterAllocation;
impl Pass for RegisterAllocation {
    fn name(&self) -> &str { "regalloc" }
    fn run(&self, _module: &mut Module, cg: &mut CodeGenContext) -> Result<()> {
        let dag = cg.dag.as_ref().ok_or_else(|| WopLlvmError::PassError("No DAG before regalloc".into()))?;
        let mut ra = RegAlloc::new(cg.reg_info.clone());
        ra.compute_liveness(dag);
        let alloc = ra.allocate()?;

        if let Some(dag_mut) = &mut cg.dag {
            for (vreg, &preg) in &alloc.vreg_to_preg {
                if let Some(node) = dag_mut.nodes.get_mut(vreg) {
                    node.reg = Some(preg);
                }
            }
        }

        cg.alloc = Some(alloc);
        Ok(())
    }
}

pub struct InstructionScheduling;
impl Pass for InstructionScheduling {
    fn name(&self) -> &str { "sched" }
    fn run(&self, _module: &mut Module, cg: &mut CodeGenContext) -> Result<()> {
        let dag = cg.dag.as_ref().ok_or_else(|| WopLlvmError::PassError("No DAG before scheduling".into()))?;

        let mut sched = InstScheduler::new();
        let mut ids: Vec<u32> = dag.nodes.keys().copied().collect();
        ids.sort();

        for &id in &ids {
            if let Some(node) = dag.nodes.get(&id) {
                let preds: Vec<u32> = node.inputs.iter()
                    .filter(|inp| dag.nodes.contains_key(inp))
                    .copied()
                    .collect();
                sched.add_node(id, node.op, preds);
            }
        }

        let scheduled = sched.schedule();
        cg.sched = Some(scheduled);
        Ok(())
    }
}

pub struct PrologEpilogInsertion;
impl Pass for PrologEpilogInsertion {
    fn name(&self) -> &str { "prologepilog" }
    fn run(&self, _module: &mut Module, _cg: &mut CodeGenContext) -> Result<()> {
        Ok(())
    }
}

pub struct CodeEmission;
impl Pass for CodeEmission {
    fn name(&self) -> &str { "emit" }
    fn run(&self, _module: &mut Module, cg: &mut CodeGenContext) -> Result<()> {
        let dag = cg.dag.as_ref().ok_or_else(|| WopLlvmError::PassError("No DAG before emission".into()))?;
        let alloc = cg.alloc.as_ref().ok_or_else(|| WopLlvmError::PassError("No allocation before emission".into()))?;

        let mut emitter = CodeEmitter::new();
        let mut ids: Vec<u32> = dag.nodes.keys().copied().collect();
        ids.sort();

        for &id in &ids {
            if let Some(node) = dag.nodes.get(&id) {
                if node.op == SelOp::COPY {
                    continue;
                }
                let rd = node.reg.unwrap_or(0);
                let rs1 = node.inputs.first().and_then(|i| alloc.vreg_to_preg.get(i)).copied().unwrap_or(0);
                let rs2 = node.inputs.get(1).and_then(|i| alloc.vreg_to_preg.get(i)).copied().unwrap_or(0);
                let imm = node.imm.map(|i| i as u16).unwrap_or(0);
                emitter.emit_inst(node.op as u8, rd, rs1, rs2, imm);
            }
        }

        cg.binary = Some(emitter.finalize());
        Ok(())
    }
}

pub struct AsmPrinting;
impl Pass for AsmPrinting {
    fn name(&self) -> &str { "asmprint" }
    fn run(&self, _module: &mut Module, cg: &mut CodeGenContext) -> Result<()> {
        let dag = cg.dag.as_ref().ok_or_else(|| WopLlvmError::PassError("No DAG before asm printing".into()))?;
        let alloc = cg.alloc.as_ref().ok_or_else(|| WopLlvmError::PassError("No allocation before asm printing".into()))?;

        let mut printer = AsmPrinter::new();
        printer.emit_directive("text");
        printer.emit_directive("arch wop");

        let mut ids: Vec<u32> = dag.nodes.keys().copied().collect();
        ids.sort();

        for &id in &ids {
            if let Some(node) = dag.nodes.get(&id) {
                if node.op == SelOp::COPY {
                    continue;
                }
                let rd = node.reg.unwrap_or(0);
                let rs1 = node.inputs.first().and_then(|i| alloc.vreg_to_preg.get(i)).copied().unwrap_or(0);
                let rs2 = node.inputs.get(1).and_then(|i| alloc.vreg_to_preg.get(i)).copied().unwrap_or(0);
                let imm = node.imm.map(|i| i as u16).unwrap_or(0);
                let op_name = sel_op_name(node.op);
                printer.emit_instruction(op_name, rd, rs1, rs2, imm);
            }
        }

        cg.asm_text = Some(printer.get_output().to_string());
        Ok(())
    }
}

fn sel_op_name(op: SelOp) -> &'static str {
    match op {
        SelOp::WCONV => "wop.wconv",
        SelOp::WATT => "wop.watt",
        SelOp::WPOOL => "wop.wpool",
        SelOp::WNORM => "wop.wnorm",
        SelOp::MSP => "wop.msp",
        SelOp::MRT => "wop.mrt",
        SelOp::MAC => "wop.mac",
        SelOp::MMA => "wop.mma",
        SelOp::LD => "ld",
        SelOp::ST => "st",
        SelOp::BARRIER => "barrier",
        SelOp::NOP => "nop",
        SelOp::HLT => "hlt",
        SelOp::JMP => "jmp",
        SelOp::JAL => "jal",
        SelOp::BEQ => "beq",
        SelOp::BNE => "bne",
        SelOp::COPY => "copy",
        _ => "wop.unknown",
    }
}
