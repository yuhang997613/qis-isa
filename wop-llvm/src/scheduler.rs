use std::collections::HashMap;
use super::inst_sel::SelOp;

#[derive(Debug, Clone)]
pub struct SchedNode {
    pub node_id: u32,
    pub op: SelOp,
    pub latency: u32,
    pub predecessors: Vec<u32>,
    pub successors: Vec<u32>,
    pub cycle: Option<u32>,
    pub issue_slot: Option<u32>,
}

#[derive(Debug, Clone)]
pub struct ScheduledInst {
    pub node_id: u32,
    pub cycle: u32,
    pub slot: u32,
}

pub struct SchedulerModel {
    pub op_latencies: HashMap<SelOp, u32>,
    pub issue_width: u32,
    pub max_in_flight: u32,
}

impl Default for SchedulerModel {
    fn default() -> Self {
        let mut op_latencies = HashMap::new();
        op_latencies.insert(SelOp::WCONV, 4);
        op_latencies.insert(SelOp::WATT, 8);
        op_latencies.insert(SelOp::WPOOL, 2);
        op_latencies.insert(SelOp::WNORM, 3);
        op_latencies.insert(SelOp::MSP, 3);
        op_latencies.insert(SelOp::MRT, 3);
        op_latencies.insert(SelOp::MAC, 1);
        op_latencies.insert(SelOp::MMA, 4);
        op_latencies.insert(SelOp::LD, 2);
        op_latencies.insert(SelOp::ST, 2);
        op_latencies.insert(SelOp::BARRIER, 0);
        op_latencies.insert(SelOp::NOP, 0);
        op_latencies.insert(SelOp::HLT, 0);
        op_latencies.insert(SelOp::COPY, 0);
        op_latencies.insert(SelOp::JMP, 1);
        op_latencies.insert(SelOp::JAL, 1);
        op_latencies.insert(SelOp::BEQ, 1);
        op_latencies.insert(SelOp::BNE, 1);

        Self {
            op_latencies,
            issue_width: 4,
            max_in_flight: 64,
        }
    }
}

pub struct InstScheduler {
    pub nodes: Vec<SchedNode>,
    pub model: SchedulerModel,
    pub current_cycle: u32,
    node_map: HashMap<u32, usize>,
}

impl InstScheduler {
    pub fn new() -> Self {
        Self {
            nodes: Vec::new(),
            model: SchedulerModel::default(),
            current_cycle: 0,
            node_map: HashMap::new(),
        }
    }

    pub fn add_node(&mut self, node_id: u32, op: SelOp, preds: Vec<u32>) {
        let latency = self.model.op_latencies.get(&op).copied().unwrap_or(1);
        let idx = self.nodes.len();
        self.node_map.insert(node_id, idx);

        let mut pred_indices = Vec::new();
        for &p in &preds {
            if let Some(&pred_idx) = self.node_map.get(&p) {
                pred_indices.push(pred_idx);
            }
        }

        self.nodes.push(SchedNode {
            node_id,
            op,
            latency,
            predecessors: preds,
            successors: Vec::new(),
            cycle: None,
            issue_slot: None,
        });

        for pred_idx in pred_indices {
            self.nodes[pred_idx].successors.push(node_id);
        }
    }

    pub fn schedule(&mut self) -> Vec<ScheduledInst> {
        let mut result = Vec::new();
        let mut ready: Vec<usize> = Vec::new();
        let mut remaining = vec![0usize; self.nodes.len()];

        for (i, node) in self.nodes.iter().enumerate() {
            let mut preds_remaining = 0;
            for &p in &node.predecessors {
                if self.node_map.contains_key(&p) {
                    preds_remaining += 1;
                }
            }
            remaining[i] = preds_remaining;
            if preds_remaining == 0 {
                ready.push(i);
            }
        }

        let mut cycle = 0u32;
        while !ready.is_empty() {
            let mut next_ready = Vec::new();
            let mut slot = 0u32;

            while slot < self.model.issue_width && !ready.is_empty() {
                let node_idx = ready.remove(0);
                self.nodes[node_idx].cycle = Some(cycle);
                self.nodes[node_idx].issue_slot = Some(slot);

                result.push(ScheduledInst {
                    node_id: self.nodes[node_idx].node_id,
                    cycle,
                    slot,
                });

                for &succ in &self.nodes[node_idx].successors.clone() {
                    if let Some(&succ_idx) = self.node_map.get(&succ) {
                        if remaining[succ_idx] > 0 {
                            remaining[succ_idx] -= 1;
                            if remaining[succ_idx] == 0 {
                                next_ready.push(succ_idx);
                            }
                        }
                    }
                }

                slot += 1;
            }

            ready.extend(next_ready);
            cycle += 1;
        }

        self.current_cycle = cycle;
        result
    }

    pub fn get_critical_path(&self) -> u32 {
        let mut memo = HashMap::new();
        let mut max_path = 0u32;

        for i in 0..self.nodes.len() {
            let p = self.critical_path_rec(i, &mut memo);
            if p > max_path {
                max_path = p;
            }
        }
        max_path
    }

    fn critical_path_rec(&self, idx: usize, memo: &mut HashMap<usize, u32>) -> u32 {
        if let Some(&p) = memo.get(&idx) {
            return p;
        }

        let mut max_pred = 0u32;
        for &p in &self.nodes[idx].predecessors {
            if let Some(&pred_idx) = self.node_map.get(&p) {
                let pp = self.critical_path_rec(pred_idx, memo);
                if pp > max_pred {
                    max_pred = pp;
                }
            }
        }

        let path = max_pred + self.nodes[idx].latency;
        memo.insert(idx, path);
        path
    }

    pub fn get_ilp(&self) -> f64 {
        let total_latency: u32 = self.nodes.iter().map(|n| n.latency).sum();
        let critical = self.get_critical_path();
        if critical == 0 {
            return 1.0;
        }
        total_latency as f64 / critical as f64
    }
}

impl Default for InstScheduler {
    fn default() -> Self {
        Self::new()
    }
}
