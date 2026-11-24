use super::inst_sel::SelectionDAG;
use super::llir::Module;
use super::reg_alloc::AllocationResult;
use crate::{Result, WopLlvmError};
use std::collections::HashSet;

pub struct Verifier;

impl Verifier {
    pub fn new() -> Self {
        Verifier
    }

    pub fn verify_module(&self, module: &Module) -> Result<()> {
        for func in &module.functions {
            if func.blocks.is_empty() {
                return Err(WopLlvmError::VerifyError(format!("Function {} has no basic blocks", func.name)));
            }
            for (_i, block) in func.blocks.iter().enumerate() {
                let mut referenced_values = HashSet::new();
                for inst in &block.insts {
                    for &op in &inst.operands {
                        referenced_values.insert(op);
                    }
                }
                for p in &func.params {
                    if referenced_values.contains(&p.id) {
                    }
                }
            }
        }
        Ok(())
    }

    pub fn verify_dag(&self, dag: &SelectionDAG) -> Result<()> {
        for (&id, node) in &dag.nodes {
            for &inp in &node.inputs {
                if inp != 0 && !dag.nodes.contains_key(&inp) {
                    return Err(WopLlvmError::VerifyError(format!("DAG node {} references missing input {}", id, inp)));
                }
            }
        }
        Ok(())
    }

    pub fn verify_allocation(&self, alloc: &AllocationResult) -> Result<()> {
        let mut used: std::collections::HashMap<u8, u32> = std::collections::HashMap::new();
        for (&vreg, &preg) in &alloc.vreg_to_preg {
            if let Some(&other_vreg) = used.get(&preg) {
                return Err(WopLlvmError::VerifyError(format!("Register {} double-allocated to vreg {} and {}", preg, other_vreg, vreg)));
            }
            used.insert(preg, vreg);
        }
        Ok(())
    }

    pub fn verify_binary(&self, binary: &[u8]) -> Result<()> {
        if binary.len() < 12 {
            return Err(WopLlvmError::VerifyError("Binary too short for QIS2 header".into()));
        }
        if &binary[0..4] != b"QIS2" {
            return Err(WopLlvmError::VerifyError("Invalid QIS2 magic".into()));
        }
        let version = u16::from_le_bytes([binary[4], binary[5]]);
        if version != 0x0200 {
            return Err(WopLlvmError::VerifyError(format!("Unsupported QIS2 version: 0x{:04x}", version)));
        }
        if binary.len() < 4 + 2 + 4 {
            return Err(WopLlvmError::VerifyError("Binary truncated before count field".into()));
        }
        let count = u32::from_le_bytes([binary[6], binary[7], binary[8], binary[9]]);
        let expected_len = 4 + 2 + 4 + (count as usize + 1) * 4 + 4;
        if binary.len() != expected_len {
            return Err(WopLlvmError::VerifyError(format!("Binary length mismatch: got {}, expected {}", binary.len(), expected_len)));
        }

        let payload_end = binary.len() - 4;
        let computed: u32 = binary[..payload_end].iter().map(|&b| b as u32).sum();
        let stored = u32::from_le_bytes([binary[payload_end], binary[payload_end+1], binary[payload_end+2], binary[payload_end+3]]);
        if computed != stored {
            return Err(WopLlvmError::VerifyError(format!("Checksum mismatch: computed {}, stored {}", computed, stored)));
        }
        Ok(())
    }
}

impl Default for Verifier {
    fn default() -> Self {
        Self::new()
    }
}
