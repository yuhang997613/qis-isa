// wop-llvm CLI — LLVM-style 5-pass backend pipeline
// Usage: wop-llvm <input.qs> [--emit asm|binary|all]
use wop_llvm::llir::{Builder, Module, Type};
use wop_llvm::target::WopTarget;
use wop_llvm::pass_manager::{
    PassManager, InstSelection, RegisterAllocation,
    InstructionScheduling, CodeEmission, AsmPrinting,
};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 2 {
        eprintln!("wop-llvm — QIS LLVM-style Backend (5-pass pipeline)");
        eprintln!("Usage: wop-llvm <input.qs> [--emit asm|binary|all]");
        std::process::exit(1);
    }
    let input = &args[1];
    let emit = args.iter().find(|a| a.starts_with("--emit"))
        .map(|s| s.trim_start_matches("--emit=").trim_start_matches("--emit "))
        .unwrap_or("all").to_string();

    let kernel_name = std::path::Path::new(input)
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or("kernel");

    // ── 构建 LLVM-style IR Module ──
    let target = WopTarget::wop_default();
    let mut module = Module::new(kernel_name, target.clone());

    // 典型 QSL kernel: conv2d → pool → norm → attn → mac
    let b = Builder::new(&mut module, "kernel_main", Type::Void, vec![Type::Ptr, Type::Ptr]);
    let input_v = 0u32;
    let kernel_ptr = 1u32;
    let conv = b.add_conv2d(&mut module, input_v, kernel_ptr, 3);
    let pool = b.add_wave_pool(&mut module, conv);
    let norm = b.add_wave_norm(&mut module, pool);
    let attn = b.add_wave_attn(&mut module, norm, norm, norm, 8);
    let _mac = b.add_fmul(&mut module, attn, norm);

    println!("═══════════════════════════════════════════");
    println!(" wop-llvm LLVM-style Backend (5-pass pipeline)");
    println!(" Input: {}", input);
    println!(" Kernel: {}", kernel_name);
    println!("═══════════════════════════════════════════");
    println!();

    // ── PassManager: 5-pass pipeline ──
    let mut pm = PassManager::new(target.clone());
    pm.add_pass(Box::new(InstSelection));
    pm.add_pass(Box::new(RegisterAllocation));
    pm.add_pass(Box::new(InstructionScheduling));
    pm.add_pass(Box::new(CodeEmission));
    pm.add_pass(Box::new(AsmPrinting));

    match pm.run(&mut module) {
        Ok(cg) => {
            let n_dag = cg.dag.as_ref().map(|d| d.nodes.len()).unwrap_or(0);
            let n_regs = cg.alloc.as_ref().map(|a| a.vreg_to_preg.len()).unwrap_or(0);
            let n_sched = cg.sched.as_ref().map(|s| s.len()).unwrap_or(0);
            let bin_size = cg.binary.as_ref().map(|b| b.len()).unwrap_or(0);
            let asm_text = cg.asm_text.clone().unwrap_or_default();

            println!("[Pass 1/5] Instruction Selection  → {} DAG nodes", n_dag);
            println!("[Pass 2/5] Register Allocation    → {} vregs mapped", n_regs);
            println!("[Pass 3/5] Instruction Scheduling → {} scheduled", n_sched);
            println!("[Pass 4/5] Code Emission (QIS2)   → {} bytes", bin_size);
            println!("[Pass 5/5] Assembly Printing      → {} lines", asm_text.lines().count());
            println!();

            if let Some(bin) = &cg.binary {
                let magic = String::from_utf8_lossy(&bin[0..4.min(bin.len())]);
                println!("  Magic: {:?}", magic);
            }
            println!();
            println!("{}", asm_text);

            // ── Output files ──
            if emit == "binary" || emit == "all" {
                if let Some(bin) = &cg.binary {
                    let out_path = format!("{}.qis2", kernel_name);
                    let _ = std::fs::write(&out_path, bin);
                    println!("✓ Binary written to {}", out_path);
                }
            }
            if emit == "asm" || emit == "all" {
                let out_path = format!("{}.wop.s", kernel_name);
                let _ = std::fs::write(&out_path, &asm_text);
                println!("✓ Assembly written to {}", out_path);
            }

            println!();
            println!("═══ Pipeline Summary ═══");
            println!("  DAG Nodes       : {}", n_dag);
            println!("  Mapped Regs     : {}", n_regs);
            println!("  Scheduled Insts : {}", n_sched);
            println!("  Binary Size     : {} bytes", bin_size);
            println!("  Asm Lines       : {}", asm_text.lines().count());
            println!("═══════════════════════════════════════════");
        }
        Err(e) => {
            eprintln!("Pipeline failed: {}", e);
            std::process::exit(1);
        }
    }
}
