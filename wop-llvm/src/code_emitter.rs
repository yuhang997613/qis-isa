const QIS2_MAGIC: &[u8; 4] = b"QIS2";

pub struct CodeEmitter {
    buffer: Vec<u8>,
    text_size: u32,
}

impl CodeEmitter {
    pub fn new() -> Self {
        let mut buffer = Vec::new();
        buffer.extend_from_slice(QIS2_MAGIC);
        buffer.extend_from_slice(&0x0200u16.to_le_bytes());
        let placeholder_count: u32 = 0;
        buffer.extend_from_slice(&placeholder_count.to_le_bytes());
        Self {
            buffer,
            text_size: 0,
        }
    }

    pub fn emit_inst(&mut self, op: u8, rd: u8, rs1: u8, rs2: u8, imm: u16) {
        let word = Self::encode_inst(op, rd, rs1, rs2, imm);
        self.buffer.extend_from_slice(&word);
        self.text_size += 1;
    }

    fn encode_inst(op: u8, rd: u8, rs1: u8, rs2: u8, imm: u16) -> [u8; 4] {
        let word = (op as u32 & 0xFF)
            | ((rd as u32 & 0xF) << 8)
            | ((rs1 as u32 & 0xF) << 12)
            | ((rs2 as u32 & 0xF) << 16)
            | ((imm as u32 & 0xFFF) << 20);
        word.to_le_bytes()
    }

    pub fn emit_label_target(&mut self) {
    }

    pub fn pad_to_alignment(&mut self, bytes: u32) {
        let current = self.buffer.len() as u32;
        let remainder = current % bytes;
        if remainder != 0 {
            let pad = bytes - remainder;
            for _ in 0..pad {
                self.buffer.push(0x00);
            }
        }
    }

    pub fn get_binary(&self) -> &[u8] {
        &self.buffer
    }

    pub fn finalize(mut self) -> Vec<u8> {
        let count_bytes = self.text_size.to_le_bytes();
        self.buffer[6] = count_bytes[0];
        self.buffer[7] = count_bytes[1];
        self.buffer[8] = count_bytes[2];
        self.buffer[9] = count_bytes[3];

        let nop_word = Self::encode_inst(0xF1, 0, 0, 0, 0);
        self.buffer.extend_from_slice(&nop_word);

        let payload_len = self.buffer.len();
        let checksum: u32 = self.buffer[..payload_len].iter().map(|&b| b as u32).sum();
        self.buffer.extend_from_slice(&checksum.to_le_bytes());

        self.buffer
    }
}

impl Default for CodeEmitter {
    fn default() -> Self {
        Self::new()
    }
}
