use super::inst_sel::{OperandPattern, PatternCond, SelOp, SelPattern};
use super::llir::Opcode;

pub fn populate_wop_patterns() -> Vec<SelPattern> {
    vec![
        SelPattern {
            ir_opcode: Opcode::FAdd,
            condition: PatternCond::Always,
            wop_op: SelOp::MAC,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1)],
        },
        SelPattern {
            ir_opcode: Opcode::FMul,
            condition: PatternCond::Always,
            wop_op: SelOp::MAC,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1)],
        },
        SelPattern {
            ir_opcode: Opcode::Add,
            condition: PatternCond::Always,
            wop_op: SelOp::MAC,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1)],
        },
        SelPattern {
            ir_opcode: Opcode::Mul,
            condition: PatternCond::Always,
            wop_op: SelOp::MAC,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1)],
        },
        SelPattern {
            ir_opcode: Opcode::MMA,
            condition: PatternCond::IsVector,
            wop_op: SelOp::MMA,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1)],
        },
        SelPattern {
            ir_opcode: Opcode::Conv2d,
            condition: PatternCond::IsWave,
            wop_op: SelOp::WCONV,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1), OperandPattern::InputImm(2)],
        },
        SelPattern {
            ir_opcode: Opcode::WaveAttn,
            condition: PatternCond::IsWave,
            wop_op: SelOp::WATT,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1), OperandPattern::InputReg(2), OperandPattern::InputImm(3)],
        },
        SelPattern {
            ir_opcode: Opcode::WavePool,
            condition: PatternCond::IsWave,
            wop_op: SelOp::WPOOL,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0)],
        },
        SelPattern {
            ir_opcode: Opcode::WaveNorm,
            condition: PatternCond::IsWave,
            wop_op: SelOp::WNORM,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0)],
        },
        SelPattern {
            ir_opcode: Opcode::TextureSample,
            condition: PatternCond::Always,
            wop_op: SelOp::LD,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1), OperandPattern::InputReg(2)],
        },
        SelPattern {
            ir_opcode: Opcode::RayTrace,
            condition: PatternCond::HasFeature("+wop-rt".to_string()),
            wop_op: SelOp::MAC,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1)],
        },
        SelPattern {
            ir_opcode: Opcode::BlendOp,
            condition: PatternCond::Always,
            wop_op: SelOp::MAC,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1)],
        },
        SelPattern {
            ir_opcode: Opcode::ThreadDispatch,
            condition: PatternCond::Always,
            wop_op: SelOp::NOP,
            operands_pattern: vec![],
        },
        SelPattern {
            ir_opcode: Opcode::BitBlt,
            condition: PatternCond::Always,
            wop_op: SelOp::ST,
            operands_pattern: vec![OperandPattern::TempReg, OperandPattern::InputReg(0), OperandPattern::InputReg(1), OperandPattern::InputImm(2)],
        },
        SelPattern {
            ir_opcode: Opcode::BarrierOp,
            condition: PatternCond::Always,
            wop_op: SelOp::BARRIER,
            operands_pattern: vec![],
        },
    ]
}
