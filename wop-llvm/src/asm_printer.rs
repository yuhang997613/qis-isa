pub struct AsmPrinter {
    output: String,
}

impl AsmPrinter {
    pub fn new() -> Self {
        Self {
            output: String::new(),
        }
    }

    pub fn emit_directive(&mut self, name: &str) {
        self.output.push_str(&format!(".{}\n", name));
    }

    pub fn emit_label(&mut self, label: &str) {
        self.output.push_str(&format!("{}:\n", label));
    }

    pub fn emit_instruction(&mut self, op: &str, rd: u8, rs1: u8, rs2: u8, imm: u16) {
        let indent = "  ";
        match imm {
            0 if rs1 == 0 && rs2 == 0 => {
                self.output.push_str(&format!("{}{}\n", indent, op));
            }
            _ if rs2 == 0 && imm == 0 => {
                self.output.push_str(&format!("{}{}  {}\n", indent, op, self.reg_name(rd)));
            }
            _ if imm != 0 && rs2 == 0 => {
                self.output.push_str(&format!("{}{}  {}, {}, {}\n", indent, op, self.reg_name(rd), self.reg_name(rs1), imm));
            }
            _ => {
                self.output.push_str(&format!("{}{}  {}, {}, {}\n", indent, op, self.reg_name(rd), self.reg_name(rs1), self.reg_name(rs2)));
            }
        }
    }

    pub fn emit_comment(&mut self, comment: &str) {
        self.output.push_str(&format!("; {}\n", comment));
    }

    pub fn get_output(&self) -> &str {
        &self.output
    }

    fn reg_name(&self, reg: u8) -> String {
        match reg {
            0..=15 => format!("w{}", reg),
            16..=23 => format!("wr{}", reg - 16),
            24..=27 => format!("p{}", reg - 24),
            28..=31 => format!("c{}", reg - 28),
            32..=35 => format!("a{}", reg - 32),
            _ => format!("r{}", reg),
        }
    }
}

impl Default for AsmPrinter {
    fn default() -> Self {
        Self::new()
    }
}
