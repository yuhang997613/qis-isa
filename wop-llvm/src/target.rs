use std::fmt;

#[derive(Debug, Clone, PartialEq)]
pub enum Endian {
    Little,
    Big,
}

#[derive(Debug, Clone)]
pub struct TargetTriple {
    pub arch: String,
    pub vendor: String,
    pub os: String,
    pub env: String,
}

impl TargetTriple {
    pub fn wop_default() -> Self {
        Self {
            arch: "wop".to_string(),
            vendor: "weave".to_string(),
            os: "wdk".to_string(),
            env: String::new(),
        }
    }
}

impl fmt::Display for TargetTriple {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}-{}-{}-{}", self.arch, self.vendor, self.os, self.env)
    }
}

#[derive(Debug, Clone)]
pub struct TargetFeature {
    pub name: String,
    pub description: String,
    pub enabled_by_default: bool,
}

#[derive(Debug, Clone)]
pub struct DataLayout {
    pub pointer_size: u8,
    pub endianness: Endian,
    pub preferred_alignment: u8,
    pub num_regs: u8,
}

impl Default for DataLayout {
    fn default() -> Self {
        Self {
            pointer_size: 32,
            endianness: Endian::Little,
            preferred_alignment: 64,
            num_regs: 16,
        }
    }
}

#[derive(Debug, Clone)]
pub struct WopTarget {
    pub name: String,
    pub triple: TargetTriple,
    pub features: Vec<TargetFeature>,
    pub data_layout: DataLayout,
}

impl WopTarget {
    pub fn wop_default() -> Self {
        let features = vec![
            TargetFeature {
                name: "+waveops".to_string(),
                description: "Wave operation support".to_string(),
                enabled_by_default: true,
            },
            TargetFeature {
                name: "+wop-gfx".to_string(),
                description: "Graphics pipeline support".to_string(),
                enabled_by_default: true,
            },
            TargetFeature {
                name: "+wop-rt".to_string(),
                description: "Ray tracing support".to_string(),
                enabled_by_default: true,
            },
            TargetFeature {
                name: "+wop-neural".to_string(),
                description: "Neural network acceleration".to_string(),
                enabled_by_default: true,
            },
            TargetFeature {
                name: "+64bit".to_string(),
                description: "64-bit addressing".to_string(),
                enabled_by_default: false,
            },
            TargetFeature {
                name: "+emram-tbr".to_string(),
                description: "eMRAM tile-based rendering".to_string(),
                enabled_by_default: true,
            },
        ];
        Self {
            name: "zeus".to_string(),
            triple: TargetTriple::wop_default(),
            features,
            data_layout: DataLayout::default(),
        }
    }

    pub fn wop_handheld() -> Self {
        let mut target = Self::wop_default();
        target.name = "handheld".to_string();
        target
    }

    pub fn wop_console() -> Self {
        let mut target = Self::wop_default();
        target.name = "console".to_string();
        target
    }

    pub fn has_feature(&self, name: &str) -> bool {
        self.features.iter().any(|f| f.name == name && f.enabled_by_default)
    }
}

#[derive(Debug, Clone)]
pub struct TargetSubtarget {
    pub has_rt: bool,
    pub has_neural: bool,
    pub pcu_count: u32,
    pub freq_mhz: u32,
    pub emram_mb: u32,
}

impl Default for TargetSubtarget {
    fn default() -> Self {
        Self {
            has_rt: true,
            has_neural: true,
            pcu_count: 256,
            freq_mhz: 1000,
            emram_mb: 64,
        }
    }
}
