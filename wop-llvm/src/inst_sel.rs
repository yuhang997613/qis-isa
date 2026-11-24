#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
#[repr(u8)]
#[allow(non_camel_case_types)]
pub enum SelOp {
    // ── QOP (v3.4 完整 nibble) ──
    QQ = 0x00,
    QLOAD = 0x01,
    QFFT = 0x02,
    QIFFT = 0x03,
    QFT = 0x04,
    QSIN = 0x05,
    QCOS = 0x06,
    QEXP = 0x07,
    QWT = 0x08,
    QENERGY = 0x09,
    QPHASE = 0x0A,
    QRD = 0x0B,
    QENT = 0x0C,
    QRN = 0x0D,
    WCONV = 0x10,
    WATT = 0x14,
    WPOOL = 0x18,
    WNORM = 0x1C,
    MSP = 0x20,
    MRT = 0x24,
    MAC = 0x28,
    MMA = 0x2C,
    TTC = 0x30,
    TTM = 0x34,
    TTQ = 0x38,
    POP_POE = 0x40,
    POP_PTR = 0x44,
    POP_PQC = 0x48,
    EMQ_RABI = 0x50,
    EMQ_CPMG = 0x54,
    BEQ = 0x60,
    BNE = 0x64,
    JMP = 0x68,
    JAL = 0x6C,
    LD = 0x70,
    ST = 0x74,
    // ── SCALAR (v3.1) ──
    PASS = 0x90,
    ADD = 0x94,
    MUL = 0x98,
    MAX = 0x9C,
    // ── HYBRID (v3.3, 与 SCALAR 共享 0x9x) ──
    HYB_H2LOG = 0x92,
    HYB_HADD = 0x95,
    HYB_HMUL = 0x99,
    HYB_HMAC = 0x9D,
    HYB_HPACK = 0x9E,
    HYB_HUNPACK = 0x9F,
    // ── SEC (v3.2, 0xAx/0xBx) ──
    SEC_HMAC = 0xA0,
    SEC_INTENT = 0xA4,
    SEC_FILTER = 0xA8,
    PQC_KEM = 0xB0,
    PQC_SIGN = 0xB4,
    QKD_DETECT = 0xB8,
    // ── WOPX 波场扩展族 (v3.4) ──
    WCONV2D = 0xC0,
    WPOOL2D = 0xC1,
    WNORM2D = 0xC2,
    WMIX = 0xC3,
    // ── EWOP 扩展波操作族 (v3.4, 8B) ──
    EWADD = 0xD0,
    EWMUL = 0xD1,
    EWSUM = 0xD2,
    // ── MOPX 矩阵扩展族 (v3.4) ──
    MQX = 0xE0,
    MMV = 0xE1,
    MCL = 0xE2,
    MTR = 0xE3,
    // ── LLVM 内部伪操作 ── 永不发射到二进制, 故挪到 0xEC+ 避开真实码位
    //   (原 0xE0/0xE4/0xE8 与 v3.4 MOPX 族撞车)
    COPY = 0xEC,
    REG_SEQ = 0xED,
    UNDEF = 0xEE,
    // ── SYS (v3.4) ──
    BARRIER = 0xF0,
    NOP = 0xF1,
    NUKE = 0xF2,
    DUMP = 0xF3,
    ASSERT = 0xF5,
    VERIFY = 0xF6,
    HLT = 0xFF,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum ValueType {
    I1,
    I8,
    I16,
    I32,
    I64,
    F16,
    F32,
    F64,
    Ptr,
    V4F32,
    V8F32,
    V16F32,
    Wave,
    Any,
}

#[derive(Debug, Clone)]
pub struct DAGNode {
    pub id: u32,
    pub op: SelOp,
    pub inputs: Vec<u32>,
    pub value_type: ValueType,
    pub reg: Option<u8>,
    pub imm: Option<i64>,
}

#[derive(Debug, Clone)]
pub struct SelectionDAG {
    pub nodes: std::collections::HashMap<u32, DAGNode>,
    pub root: u32,
    pub next_id: u32,
}

impl SelectionDAG {
    pub fn new() -> Self {
        Self {
            nodes: std::collections::HashMap::new(),
            root: 0,
            next_id: 1,
        }
    }

    pub fn add_node(&mut self, op: SelOp, inputs: Vec<u32>, vt: ValueType) -> u32 {
        let id = self.next_id;
        self.next_id += 1;
        self.nodes.insert(
            id,
            DAGNode {
                id,
                op,
                inputs,
                value_type: vt,
                reg: None,
                imm: None,
            },
        );
        id
    }

    pub fn add_node_with_imm(&mut self, op: SelOp, inputs: Vec<u32>, vt: ValueType, imm: i64) -> u32 {
        let id = self.next_id;
        self.next_id += 1;
        self.nodes.insert(
            id,
            DAGNode {
                id,
                op,
                inputs,
                value_type: vt,
                reg: None,
                imm: Some(imm),
            },
        );
        id
    }
}

impl Default for SelectionDAG {
    fn default() -> Self {
        Self::new()
    }
}

#[derive(Debug, Clone)]
pub enum PatternCond {
    Always,
    HasFeature(String),
    IsVector,
    IsScalar,
    IsWave,
    SmallImm(i64, i64),
}

#[derive(Debug, Clone)]
pub enum OperandPattern {
    Reg(u8),
    Imm,
    InputReg(usize),
    InputImm(usize),
    TempReg,
}

#[derive(Debug, Clone)]
pub struct SelPattern {
    pub ir_opcode: super::llir::Opcode,
    pub condition: PatternCond,
    pub wop_op: SelOp,
    pub operands_pattern: Vec<OperandPattern>,
}

use super::llir::{Function, Instruction, Module, Opcode};
use super::registers::WopRegInfo;
use crate::Result;

pub struct SelectedDAG {
    pub dag: SelectionDAG,
    pub entry: u32,
}

pub struct InstSelector {
    pub reg_info: WopRegInfo,
    pub patterns: Vec<SelPattern>,
}

impl InstSelector {
    pub fn new(reg_info: WopRegInfo) -> Self {
        Self {
            reg_info,
            patterns: crate::isel_patterns::populate_wop_patterns(),
        }
    }

    pub fn add_pattern(&mut self, pattern: SelPattern) {
        self.patterns.push(pattern);
    }

    pub fn select(&self, module: &Module) -> Result<SelectedDAG> {
        let mut dag = SelectionDAG::new();
        let mut last_node = 0u32;

        for func in &module.functions {
            for (_block_idx, block) in func.blocks.iter().enumerate() {
                for inst in &block.insts {
                    let nodes = self.select_instruction(inst, &mut dag, func)?;
                    if let Some(&n) = nodes.last() {
                        last_node = n;
                    }
                }
            }
        }

        let hlt = dag.add_node(SelOp::HLT, vec![], ValueType::Any);
        if last_node != 0 {
            dag.root = dag.add_node(SelOp::NOP, vec![last_node, hlt], ValueType::Any);
        } else {
            dag.root = hlt;
        }

        Ok(SelectedDAG {
            dag,
            entry: 0,
        })
    }

    fn select_instruction(
        &self,
        inst: &Instruction,
        dag: &mut SelectionDAG,
        _func: &Function,
    ) -> Result<Vec<u32>> {
        let mut nodes = Vec::new();

        match inst.opcode {
            Opcode::FAdd | Opcode::FMul => {
                let a = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::F32);
                let b = dag.add_node(SelOp::COPY, vec![inst.operands[1]], ValueType::F32);
                let mac = dag.add_node(SelOp::MAC, vec![a, b], ValueType::F32);
                nodes.push(a);
                nodes.push(b);
                nodes.push(mac);
            }
            Opcode::Add | Opcode::Mul => {
                let a = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::I32);
                let b = dag.add_node(SelOp::COPY, vec![inst.operands[1]], ValueType::I32);
                let mac = dag.add_node(SelOp::MAC, vec![a, b], ValueType::I32);
                nodes.push(a);
                nodes.push(b);
                nodes.push(mac);
            }
            Opcode::Conv2d => {
                let input = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::Wave);
                let kernel = dag.add_node(SelOp::COPY, vec![inst.operands[1]], ValueType::Wave);
                let size = if inst.operands.len() > 2 {
                    dag.add_node_with_imm(SelOp::COPY, vec![], ValueType::I32, inst.operands[2] as i64)
                } else {
                    dag.add_node_with_imm(SelOp::COPY, vec![], ValueType::I32, 1)
                };
                let wconv = dag.add_node(SelOp::WCONV, vec![input, kernel, size], ValueType::Wave);
                nodes.push(input);
                nodes.push(kernel);
                nodes.push(size);
                nodes.push(wconv);
            }
            Opcode::WaveAttn => {
                let q = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::Wave);
                let k = dag.add_node(SelOp::COPY, vec![inst.operands[1]], ValueType::Wave);
                let v = dag.add_node(SelOp::COPY, vec![inst.operands[2]], ValueType::Wave);
                let heads = if inst.operands.len() > 3 {
                    dag.add_node_with_imm(SelOp::COPY, vec![], ValueType::I32, inst.operands[3] as i64)
                } else {
                    dag.add_node_with_imm(SelOp::COPY, vec![], ValueType::I32, 8)
                };
                let watt = dag.add_node(SelOp::WATT, vec![q, k, v, heads], ValueType::Wave);
                nodes.push(q);
                nodes.push(k);
                nodes.push(v);
                nodes.push(heads);
                nodes.push(watt);
            }
            Opcode::WavePool => {
                let input = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::Wave);
                let wpool = dag.add_node(SelOp::WPOOL, vec![input], ValueType::Wave);
                nodes.push(input);
                nodes.push(wpool);
            }
            Opcode::WaveNorm => {
                let input = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::Wave);
                let wnorm = dag.add_node(SelOp::WNORM, vec![input], ValueType::Wave);
                nodes.push(input);
                nodes.push(wnorm);
            }
            Opcode::TextureSample => {
                let tex = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::I32);
                let u = dag.add_node(SelOp::COPY, vec![inst.operands[1]], ValueType::F32);
                let v = if inst.operands.len() > 2 {
                    dag.add_node(SelOp::COPY, vec![inst.operands[2]], ValueType::F32)
                } else {
                    dag.add_node_with_imm(SelOp::COPY, vec![], ValueType::F32, 0)
                };
                let ld = dag.add_node(SelOp::LD, vec![tex, u, v], ValueType::V4F32);
                nodes.push(tex);
                nodes.push(u);
                nodes.push(v);
                nodes.push(ld);
            }
            Opcode::RayTrace => {
                let origin = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::V4F32);
                let dir = dag.add_node(SelOp::COPY, vec![inst.operands[1]], ValueType::V4F32);
                let mac = dag.add_node(SelOp::MAC, vec![origin, dir], ValueType::I32);
                nodes.push(origin);
                nodes.push(dir);
                nodes.push(mac);
            }
            Opcode::BlendOp => {
                let src = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::V4F32);
                let dst = dag.add_node(SelOp::COPY, vec![inst.operands[1]], ValueType::V4F32);
                let mac = dag.add_node(SelOp::MAC, vec![src, dst], ValueType::V4F32);
                nodes.push(src);
                nodes.push(dst);
                nodes.push(mac);
            }
            Opcode::BitBlt => {
                let dst = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::Ptr);
                let src = dag.add_node(SelOp::COPY, vec![inst.operands[1]], ValueType::Ptr);
                let size = if inst.operands.len() > 2 {
                    dag.add_node_with_imm(SelOp::COPY, vec![], ValueType::I32, inst.operands[2] as i64)
                } else {
                    dag.add_node_with_imm(SelOp::COPY, vec![], ValueType::I32, 0)
                };
                let st = dag.add_node(SelOp::ST, vec![dst, src, size], ValueType::I32);
                nodes.push(dst);
                nodes.push(src);
                nodes.push(size);
                nodes.push(st);
            }
            Opcode::BarrierOp => {
                let barrier = dag.add_node(SelOp::BARRIER, vec![], ValueType::Any);
                nodes.push(barrier);
            }
            Opcode::ThreadDispatch => {
                let nop = dag.add_node(SelOp::NOP, vec![], ValueType::Any);
                nodes.push(nop);
            }
            Opcode::MMA => {
                let a = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::V16F32);
                let b = dag.add_node(SelOp::COPY, vec![inst.operands[1]], ValueType::V16F32);
                let mma = dag.add_node(SelOp::MMA, vec![a, b], ValueType::V16F32);
                nodes.push(a);
                nodes.push(b);
                nodes.push(mma);
            }
            Opcode::Load => {
                let ptr = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::Ptr);
                let load = dag.add_node(SelOp::LD, vec![ptr], ValueType::Any);
                nodes.push(ptr);
                nodes.push(load);
            }
            Opcode::Store => {
                let val = dag.add_node(SelOp::COPY, vec![inst.operands[0]], ValueType::Any);
                let ptr = dag.add_node(SelOp::COPY, vec![inst.operands[1]], ValueType::Ptr);
                let store = dag.add_node(SelOp::ST, vec![val, ptr], ValueType::Any);
                nodes.push(val);
                nodes.push(ptr);
                nodes.push(store);
            }
            Opcode::Ret => {
                if let Some(val) = inst.operands.first() {
                    let v = dag.add_node(SelOp::COPY, vec![*val], ValueType::Any);
                    nodes.push(v);
                }
            }
            _ => {
                let n = dag.add_node(SelOp::NOP, vec![], ValueType::Any);
                nodes.push(n);
            }
        }

        Ok(nodes)
    }
}
