use std::collections::HashMap;
use super::inst_sel::{SelectionDAG, ValueType};
use super::registers::{RegClass, WopRegInfo};
use crate::Result;

#[derive(Debug, Clone)]
pub struct LiveRange {
    pub vreg: u32,
    pub start: u32,
    pub end: u32,
    pub reg_class: RegClass,
    pub phys_reg: Option<u8>,
    pub spill_slot: Option<u32>,
}

#[derive(Debug, Clone)]
pub struct AllocationResult {
    pub vreg_to_preg: HashMap<u32, u8>,
    pub spill_count: u32,
    pub num_regs_used: HashMap<RegClass, u32>,
}

pub struct RegAlloc {
    pub live_ranges: Vec<LiveRange>,
    pub reg_info: WopRegInfo,
    pub used_regs: HashMap<RegClass, Vec<bool>>,
    pub spill_count: u32,
}

impl RegAlloc {
    pub fn new(reg_info: WopRegInfo) -> Self {
        let mut used_regs = HashMap::new();
        used_regs.insert(RegClass::GPR, vec![false; 36]);
        used_regs.insert(RegClass::WaveReg, vec![false; 36]);
        used_regs.insert(RegClass::PredReg, vec![false; 36]);
        used_regs.insert(RegClass::CtrlReg, vec![false; 36]);
        used_regs.insert(RegClass::AddrReg, vec![false; 36]);

        if let Some(gpr_used) = used_regs.get_mut(&RegClass::GPR) {
            gpr_used[0] = true;
            gpr_used[12] = true;
            gpr_used[13] = true;
            gpr_used[14] = true;
        }

        Self {
            live_ranges: Vec::new(),
            reg_info,
            used_regs,
            spill_count: 0,
        }
    }

    pub fn compute_liveness(&mut self, dag: &SelectionDAG) {
        let mut ranges: HashMap<u32, (u32, u32, RegClass)> = HashMap::new();

        let mut ids: Vec<u32> = dag.nodes.keys().copied().collect();
        ids.sort();

        for (order, &id) in ids.iter().enumerate() {
            if let Some(node) = dag.nodes.get(&id) {
                let class = match node.value_type {
                    ValueType::Wave => RegClass::WaveReg,
                    ValueType::V4F32 | ValueType::V8F32 | ValueType::V16F32 => RegClass::WaveReg,
                    ValueType::I1 => RegClass::PredReg,
                    ValueType::Ptr => RegClass::AddrReg,
                    _ => RegClass::GPR,
                };

                let entry = ranges.entry(id).or_insert((order as u32, order as u32, class));
                entry.1 = order as u32;
                entry.2 = class;

                for &inp in &node.inputs {
                    if dag.nodes.contains_key(&inp) {
                        let inp_entry = ranges.entry(inp).or_insert((order as u32, order as u32, RegClass::GPR));
                        inp_entry.1 = order as u32;
                    }
                }
            }
        }

        for (vreg, (start, end, class)) in ranges {
            self.live_ranges.push(LiveRange {
                vreg,
                start,
                end,
                reg_class: class,
                phys_reg: None,
                spill_slot: None,
            });
        }

        self.live_ranges.sort_by_key(|lr| lr.start);
    }

    pub fn allocate(&mut self) -> Result<AllocationResult> {
        let mut vreg_to_preg = HashMap::new();
        let mut num_regs_used = HashMap::new();
        num_regs_used.insert(RegClass::GPR, 0u32);
        num_regs_used.insert(RegClass::WaveReg, 0u32);
        num_regs_used.insert(RegClass::PredReg, 0u32);
        num_regs_used.insert(RegClass::CtrlReg, 0u32);
        num_regs_used.insert(RegClass::AddrReg, 0u32);

        let mut active: Vec<usize> = Vec::new();

        for i in 0..self.live_ranges.len() {
            let current_start = self.live_ranges[i].start;

            let mut to_free: Vec<(RegClass, u8)> = Vec::new();
            active.retain(|&idx| {
                if self.live_ranges[idx].end < current_start {
                    if let Some(pr) = self.live_ranges[idx].phys_reg {
                        to_free.push((self.live_ranges[idx].reg_class.clone(), pr));
                    }
                    false
                } else {
                    true
                }
            });

            for (class, pr) in to_free {
                if let Some(used) = self.used_regs.get_mut(&class) {
                    used[pr as usize] = false;
                }
            }

            let lr_class = self.live_ranges[i].reg_class;
            let allocatable = self.reg_info.get_allocatable(lr_class);
            let mut found_reg = None;

            for &reg in &allocatable {
                if let Some(used) = self.used_regs.get(&lr_class) {
                    if !used[reg as usize] {
                        found_reg = Some(reg);
                        break;
                    }
                }
            }

            if let Some(reg) = found_reg {
                self.live_ranges[i].phys_reg = Some(reg);
                vreg_to_preg.insert(self.live_ranges[i].vreg, reg);
                if let Some(used) = self.used_regs.get_mut(&lr_class) {
                    used[reg as usize] = true;
                }
                if let Some(count) = num_regs_used.get_mut(&lr_class) {
                    *count += 1;
                }
                active.push(i);
            } else {
                let slot = self.spill_count;
                self.live_ranges[i].spill_slot = Some(slot);
                self.spill_count += 1;
            }
        }

        Ok(AllocationResult {
            vreg_to_preg,
            spill_count: self.spill_count,
            num_regs_used,
        })
    }

    pub fn get_allocation(&self, vreg: u32) -> Option<u8> {
        self.live_ranges.iter()
            .find(|lr| lr.vreg == vreg)
            .and_then(|lr| lr.phys_reg)
    }
}
