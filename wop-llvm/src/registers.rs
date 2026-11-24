use std::collections::HashMap;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum RegClass {
    GPR,
    WaveReg,
    PredReg,
    CtrlReg,
    AddrReg,
}

#[derive(Debug, Clone)]
pub struct Register {
    pub id: u8,
    pub name: &'static str,
    pub class: RegClass,
    pub sub_regs: Vec<u8>,
    pub alias_of: Option<u8>,
}

#[derive(Debug, Clone)]
pub struct WopRegInfo {
    pub regs: Vec<Register>,
    name_map: HashMap<&'static str, u8>,
}

impl WopRegInfo {
    pub fn new() -> Self {
        let mut regs = Vec::new();
        let mut name_map = HashMap::new();

        for i in 0..16 {
            let name = match i {
                0 => "w0",
                1 => "w1",
                2 => "w2",
                3 => "w3",
                4 => "w4",
                5 => "w5",
                6 => "w6",
                7 => "w7",
                8 => "w8",
                9 => "w9",
                10 => "w10",
                11 => "w11",
                12 => "w12",
                13 => "w13",
                14 => "w14",
                15 => "w15",
                _ => unreachable!(),
            };
            let alias = match i {
                0 => Some(0),
                12 => Some(12),
                13 => Some(13),
                14 => Some(14),
                _ => None,
            };
            let reg = Register {
                id: i,
                name,
                class: RegClass::GPR,
                sub_regs: Vec::new(),
                alias_of: alias,
            };
            name_map.insert(name, i);
            regs.push(reg);
        }

        name_map.insert("zero", 0);
        name_map.insert("fp", 12);
        name_map.insert("sp", 13);
        name_map.insert("ra", 14);

        for i in 0..8 {
            let id = 16 + i;
            let name = match i {
                0 => "wr0",
                1 => "wr1",
                2 => "wr2",
                3 => "wr3",
                4 => "wr4",
                5 => "wr5",
                6 => "wr6",
                7 => "wr7",
                _ => unreachable!(),
            };
            let reg = Register {
                id,
                name,
                class: RegClass::WaveReg,
                sub_regs: Vec::new(),
                alias_of: None,
            };
            name_map.insert(name, id);
            regs.push(reg);
        }

        for i in 0..4 {
            let id = 24 + i;
            let name = match i {
                0 => "p0",
                1 => "p1",
                2 => "p2",
                3 => "p3",
                _ => unreachable!(),
            };
            let reg = Register {
                id,
                name,
                class: RegClass::PredReg,
                sub_regs: Vec::new(),
                alias_of: None,
            };
            name_map.insert(name, id);
            regs.push(reg);
        }

        for i in 0..4 {
            let id = 28 + i;
            let name = match i {
                0 => "c0",
                1 => "c1",
                2 => "c2",
                3 => "c3",
                _ => unreachable!(),
            };
            let reg = Register {
                id,
                name,
                class: RegClass::CtrlReg,
                sub_regs: Vec::new(),
                alias_of: None,
            };
            name_map.insert(name, id);
            regs.push(reg);
        }

        for i in 0..4 {
            let id = 32 + i;
            let name = match i {
                0 => "a0",
                1 => "a1",
                2 => "a2",
                3 => "a3",
                _ => unreachable!(),
            };
            let reg = Register {
                id,
                name,
                class: RegClass::AddrReg,
                sub_regs: Vec::new(),
                alias_of: None,
            };
            name_map.insert(name, id);
            regs.push(reg);
        }

        Self { regs, name_map }
    }

    pub fn get_reg(&self, id: u8) -> &Register {
        &self.regs[id as usize]
    }

    pub fn get_reg_by_name(&self, name: &str) -> Option<&Register> {
        self.name_map.get(name).map(|&id| &self.regs[id as usize])
    }

    pub fn get_class_regs(&self, class: RegClass) -> Vec<u8> {
        self.regs
            .iter()
            .filter(|r| r.class == class)
            .map(|r| r.id)
            .collect()
    }

    pub fn get_allocatable(&self, class: RegClass) -> Vec<u8> {
        match class {
            RegClass::GPR => (1u8..12).chain(15u8..16).collect(),
            RegClass::WaveReg => (16u8..24).collect(),
            RegClass::PredReg => (24u8..28).collect(),
            RegClass::CtrlReg => Vec::new(),
            RegClass::AddrReg => (32u8..36).collect(),
        }
    }
}

impl Default for WopRegInfo {
    fn default() -> Self {
        Self::new()
    }
}
