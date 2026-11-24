use crate::target::WopTarget;
use std::collections::HashMap;

#[derive(Debug, Clone, PartialEq)]
pub enum Type {
    Void,
    Int(u8),
    Float(u8),
    Ptr,
    Vector(u8, Box<Type>),
    Struct(Vec<Type>),
    Array(u32, Box<Type>),
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum ICmpCond {
    Eq,
    Ne,
    Ugt,
    Uge,
    Ult,
    Ule,
    Sgt,
    Sge,
    Slt,
    Sle,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum FCmpCond {
    Oeq,
    One,
    Ogt,
    Oge,
    Olt,
    Ole,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Opcode {
    Ret,
    Br,
    CondBr,
    Switch,
    Add,
    Sub,
    Mul,
    FAdd,
    FSub,
    FMul,
    FDiv,
    FNeg,
    Load,
    Store,
    GetElementPtr,
    Alloca,
    Call,
    Phi,
    Select,
    ExtractValue,
    InsertValue,
    ShuffleVector,
    ICmp(ICmpCond),
    FCmp(FCmpCond),
    Bitcast,
    SExt,
    ZExt,
    FPToSI,
    FPToUI,
    SIToFP,
    UIToFP,
    FPTrunc,
    FPExt,
    IntToPtr,
    PtrToInt,
    Conv2d,
    WaveAttn,
    WavePool,
    WaveNorm,
    MatMul,
    MMA,
    TextureSample,
    RayTrace,
    BlendOp,
    ThreadDispatch,
    BitBlt,
    BarrierOp,
}

#[derive(Debug, Clone)]
pub struct Value {
    pub id: u32,
    pub typ: Type,
    pub name: String,
}

#[derive(Debug, Clone, Default)]
pub struct InstrMetadata {
    pub fast_math: bool,
    pub readonly: bool,
    pub nounwind: bool,
}

#[derive(Debug, Clone)]
pub struct Instruction {
    pub opcode: Opcode,
    pub operands: Vec<u32>,
    pub result: Option<u32>,
    pub metadata: InstrMetadata,
}

#[derive(Debug, Clone)]
pub enum Terminator {
    Ret(Option<u32>),
    Br(String),
    CondBr(u32, String, String),
    Switch(u32, String, Vec<(u32, String)>),
}

#[derive(Debug, Clone)]
pub struct BasicBlock {
    pub name: String,
    pub insts: Vec<Instruction>,
    pub terminator: Option<Terminator>,
}

impl BasicBlock {
    pub fn new(name: &str) -> Self {
        Self {
            name: name.to_string(),
            insts: Vec::new(),
            terminator: None,
        }
    }
}

#[derive(Debug, Clone)]
pub struct Function {
    pub name: String,
    pub params: Vec<Value>,
    pub ret_type: Type,
    pub blocks: Vec<BasicBlock>,
    pub is_vararg: bool,
    next_value: u32,
    value_map: HashMap<u32, Value>,
}

impl Function {
    pub fn new(name: &str, ret_type: Type, params: Vec<Value>) -> Self {
        let mut value_map = HashMap::new();
        let mut next_value = 0;
        for p in &params {
            value_map.insert(p.id, p.clone());
            if p.id >= next_value {
                next_value = p.id + 1;
            }
        }
        Self {
            name: name.to_string(),
            params,
            ret_type,
            blocks: vec![BasicBlock::new("entry")],
            is_vararg: false,
            next_value,
            value_map,
        }
    }

    pub fn add_instruction(&mut self, block_idx: usize, op: Opcode, operands: Vec<u32>) -> u32 {
        let result = self.next_value;
        self.next_value += 1;
        let inst = Instruction {
            opcode: op,
            operands,
            result: Some(result),
            metadata: InstrMetadata::default(),
        };
        self.blocks[block_idx].insts.push(inst);
        result
    }

    pub fn add_instruction_void(&mut self, block_idx: usize, op: Opcode, operands: Vec<u32>) {
        let inst = Instruction {
            opcode: op,
            operands,
            result: None,
            metadata: InstrMetadata::default(),
        };
        self.blocks[block_idx].insts.push(inst);
    }

    pub fn get_value(&self, id: u32) -> Option<&Value> {
        self.value_map.get(&id)
    }

    pub fn create_value(&mut self, typ: Type, name: &str) -> u32 {
        let id = self.next_value;
        self.next_value += 1;
        self.value_map.insert(
            id,
            Value {
                id,
                typ,
                name: name.to_string(),
            },
        );
        id
    }
}

#[derive(Debug, Clone)]
pub struct Module {
    pub name: String,
    pub functions: Vec<Function>,
    pub globals: Vec<(String, Type)>,
    pub target: WopTarget,
}

impl Module {
    pub fn new(name: &str, target: WopTarget) -> Self {
        Self {
            name: name.to_string(),
            functions: Vec::new(),
            globals: Vec::new(),
            target,
        }
    }

    pub fn add_function(&mut self, func: Function) {
        self.functions.push(func);
    }
}

pub struct Builder {
    func_idx: usize,
    block_idx: usize,
}

impl Builder {
    pub fn new(module: &mut Module, name: &str, ret_type: Type, param_types: Vec<Type>) -> Self {
        let mut params = Vec::new();
        for (i, ty) in param_types.iter().enumerate() {
            params.push(Value {
                id: i as u32,
                typ: ty.clone(),
                name: format!("arg{}", i),
            });
        }
        let func = Function::new(name, ret_type, params);
        module.add_function(func);
        Self {
            func_idx: module.functions.len() - 1,
            block_idx: 0,
        }
    }

    pub fn func<'a>(&self, module: &'a mut Module) -> &'a mut Function {
        &mut module.functions[self.func_idx]
    }

    pub fn add_alloca(&self, module: &mut Module, _ty: Type) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.create_value(Type::Ptr, "alloca")
    }

    pub fn add_load(&self, module: &mut Module, ptr: u32, _ty: Type) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::Load, vec![ptr])
    }

    pub fn add_store(&self, module: &mut Module, val: u32, ptr: u32) {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction_void(self.block_idx, Opcode::Store, vec![val, ptr]);
    }

    pub fn add_fadd(&self, module: &mut Module, a: u32, b: u32) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::FAdd, vec![a, b])
    }

    pub fn add_fmul(&self, module: &mut Module, a: u32, b: u32) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::FMul, vec![a, b])
    }

    pub fn add_conv2d(&self, module: &mut Module, input: u32, kernel: u32, size: u32) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::Conv2d, vec![input, kernel, size])
    }

    pub fn add_wave_attn(&self, module: &mut Module, q: u32, k: u32, v: u32, heads: u32) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::WaveAttn, vec![q, k, v, heads])
    }

    pub fn add_wave_pool(&self, module: &mut Module, input: u32) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::WavePool, vec![input])
    }

    pub fn add_wave_norm(&self, module: &mut Module, input: u32) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::WaveNorm, vec![input])
    }

    pub fn add_tex_sample(&self, module: &mut Module, tex: u32, u: u32, v: u32) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::TextureSample, vec![tex, u, v])
    }

    pub fn add_blend(&self, module: &mut Module, src: u32, dst: u32) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::BlendOp, vec![src, dst])
    }

    pub fn add_ray_trace(&self, module: &mut Module, origin: u32, dir: u32) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::RayTrace, vec![origin, dir])
    }

    pub fn add_barrier(&self, module: &mut Module) {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction_void(self.block_idx, Opcode::BarrierOp, vec![]);
    }

    pub fn add_bitblt(&self, module: &mut Module, dst: u32, src: u32, size: u32) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::BitBlt, vec![dst, src, size])
    }

    pub fn add_call(&self, module: &mut Module, _callee: &str, args: Vec<u32>) -> u32 {
        let func = &mut module.functions[self.func_idx];
        func.add_instruction(self.block_idx, Opcode::Call, args)
    }

    pub fn add_br(&self, module: &mut Module, block: &str) {
        let func = &mut module.functions[self.func_idx];
        func.blocks[self.block_idx].terminator = Some(Terminator::Br(block.to_string()));
    }

    pub fn add_cond_br(&self, module: &mut Module, cond: u32, then_bb: &str, else_bb: &str) {
        let func = &mut module.functions[self.func_idx];
        func.blocks[self.block_idx].terminator = Some(Terminator::CondBr(
            cond,
            then_bb.to_string(),
            else_bb.to_string(),
        ));
    }

    pub fn add_ret(&self, module: &mut Module, val: Option<u32>) {
        let func = &mut module.functions[self.func_idx];
        func.blocks[self.block_idx].terminator = Some(Terminator::Ret(val));
    }
}
