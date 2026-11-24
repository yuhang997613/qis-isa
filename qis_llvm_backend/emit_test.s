# emit_test.s - QISWave 汇编发射测试
# ===========================================
#
# 覆盖: 18+ 指令的所有家族, 包括 R/I/S/B/U/J 6 种格式
# 验证: encode → decode round-trip
#
# Author: WeaveSummer / MiniMax
# Date:   2026-06-22

# ── 寄存器定义 ──
# r0-r31: GPR
# p0-p15: PSI (复数)
# acc:    ACC (64-bit 累加器)

# ═══════════════════════════════════════════════════════════
# 测试 1: 基础 R 型 (寄存器-寄存器)
# ═══════════════════════════════════════════════════════════
test_r_type:
    add   r1, r2, r3          # R-type RR, F3=0, F7=0
    sub   r4, r5, r6          # R-type RR, F3=0, F7=1 (ALT)
    and   r7, r8, r9          # R-type RR
    or    r10, r11, r12       # R-type RR
    xor   r13, r14, r15       # R-type RR
    sll   r16, r17, r18       # R-type RR
    srl   r19, r20, r21       # R-type RR
    sra   r22, r23, r24       # R-type RR, F7=1 (ALT)

# ═══════════════════════════════════════════════════════════
# 测试 2: I 型 (寄存器-立即数)
# ═══════════════════════════════════════════════════════════
test_i_type:
    addi  r1, r2, 0x42        # I-type, imm=0x42
    addi  r3, r4, -1          # I-type, 负立即数
    addi  r5, r6, 0x7FF       # I-type, 边界
    addi  r7, r8, -2048       # I-type, 边界
    andi  r9, r10, 0x0F       # I-type
    ori   r11, r12, 0xF0      # I-type
    xori  r13, r14, 0xFF      # I-type

# ═══════════════════════════════════════════════════════════
# 测试 3: 内存加载/存储 (I/S 型)
# ═══════════════════════════════════════════════════════════
test_memory:
    lw    r1, 0(r2)           # Load Word, I-type
    sw    r3, 4(r4)           # Store Word, S-type
    lh    r5, 8(r6)           # Load Halfword
    sh    r7, 12(r8)          # Store Halfword
    lb    r9, 16(r10)         # Load Byte
    sb    r11, 20(r12)        # Store Byte
    lw    r13, -4(r14)        # 负偏移
    sw    r15, 0x7FC(r16)     # 边界

# ═══════════════════════════════════════════════════════════
# 测试 4: 跳转和分支 (B/J 型)
# ═══════════════════════════════════════════════════════════
test_branches:
    beq   r1, r2, label1      # Branch if equal
    bne   r3, r4, label2      # Branch if not equal
    blt   r5, r6, label3      # Branch if less than
    bge   r7, r8, label4      # Branch if greater equal
    jal   r1, function1       # Jump and link
    jal   r0, function2       # Jump (no link)

label1:
    nop
label2:
    nop
label3:
    nop
label4:
    ret                       # Return

# ═══════════════════════════════════════════════════════════
# 测试 5: 长立即数 (U 型)
# ═══════════════════════════════════════════════════════════
test_u_type:
    lui   r1, 0x12345         # Load upper immediate
    auipc r2, 0x10000         # Add upper immediate to PC
    lui   r3, 0x7FFFF         # 边界
    lui   r4, 0x80000         # 边界

# ═══════════════════════════════════════════════════════════
# 测试 6: QIS 量子操作 (QOP 家族)
# ═══════════════════════════════════════════════════════════
test_qis_quantum:
    qwt   r1, r2, r3          # 量子波变换 (Walsh-Hadamard + Gray)
    qqt   r4, r5, r6          # 量子态分块
    qft   r7, r8, r9          # 量子傅里叶变换
    qrd   r10, r11, r12       # 量子态读取

# ═══════════════════════════════════════════════════════════
# 测试 7: WOP 复数波操作
# ═══════════════════════════════════════════════════════════
test_wop:
    wconv p0, p1, p2          # 复波卷积
    wconv p3, p4, p5          # 复波卷积
    watt  p6, p7, p8          # 复波注意力
    wpool p9, p10, p11        # 复波池化
    wmix  p12, p13, p14       # 复波 MoE 混合

# ═══════════════════════════════════════════════════════════
# 测试 8: MOP 矩阵操作
# ═══════════════════════════════════════════════════════════
test_mop:
    mrt   r1, r2, r3          # 矩阵转置
    mqa   r4, r5, r6          # 矩阵量化近似
    mmv   r7, r8, r9          # 矩阵向量乘
    mcl   r10, r11, r12       # 矩阵清零
    mconv2d acc, r1, r2       # 2D 卷积 (使用 ACC)
    mpool2d acc, r3, r4       # 2D 池化
    mnorm2d acc, r5, r6       # 2D 归一化
    mcp   r13, r14, r15       # 矩阵复制

# ═══════════════════════════════════════════════════════════
# 测试 9: TOP 时间触发
# ═══════════════════════════════════════════════════════════
test_top:
    ttc   r1, 0x10            # 时间触发控制
    tmr   r2, r3              # 计时器读取
    tqc   r4, 0x20            # 时间量子化
    sys   r5, 0x42            # 系统调用

# ═══════════════════════════════════════════════════════════
# 测试 10: 屏障同步
# ═══════════════════════════════════════════════════════════
test_barrier:
    barrier 0x04               # 4 个 PCU 同步
    barrier 0x08               # 8 个 PCU 同步
    barrier 0x10               # 16 个 PCU 同步
    fence                      # 内存屏障

# ═══════════════════════════════════════════════════════════
# 测试 11: ACC 累加器使用
# ═══════════════════════════════════════════════════════════
test_acc:
    macc  acc, r1, r2         # ACC += r1 * r2
    macc  acc, r3, r4         # ACC += r3 * r4
    # 读 ACC 到 GPR
    mrd   r5, acc             # r5 = acc (lo 32-bit)
    mrdh  r6, acc             # r6 = acc (hi 32-bit)

# ═══════════════════════════════════════════════════════════
# 测试 12: PSI 寄存器 (复数) 操作
# ═══════════════════════════════════════════════════════════
test_psi:
    # PSI 寄存器对
    wconv p0, p1, p2          # p0 = wconv(p1, p2)
    wconv p1, p2, p3          # p1 = wconv(p2, p3)
    watt  p4, p5, p6          # p4 = watt(p5, p6)
    # PSI → GPR (cast)
    cvtps2i r1, p0            # r1 = (int)p0.real
    cvtps2i r2, p1            # r2 = (int)p1.real
    # GPR → PSI
    cvti2ps p0, r3            # p0 = (float)r3
    cvti2ps p1, r4            # p1 = (float)r4

# ═══════════════════════════════════════════════════════════
# 测试 13: 函数调用 (CALL/RET)
# ═══════════════════════════════════════════════════════════
function1:
    addi  r1, r0, 1
    addi  r2, r0, 2
    add   r3, r1, r2
    ret

function2:
    lw    r1, 0(r2)
    addi  r1, r1, 1
    sw    r1, 0(r2)
    ret

# ═══════════════════════════════════════════════════════════
# 测试 14: 48-bit eMRAM 寻址
# ═══════════════════════════════════════════════════════════
test_emram:
    # 48-bit 地址: [47:40] dev | [39:32] ch | [31:0] offset
    lui   r1, 0x12345         # 高位 20-bit
    addi  r1, r1, 0x678       # 低位 12-bit
    lw    r2, 0(r1)           # 加载 (使用 48-bit 完整地址)
    sw    r3, 4(r1)
    lw    r4, 0x100(r1)       # 偏移 0x100
    sw    r5, 0x200(r1)       # 偏移 0x200

# ═══════════════════════════════════════════════════════════
# 测试 15: 复杂指令序列 (编码覆盖率)
# ═══════════════════════════════════════════════════════════
test_complex:
    addi  r1, r0, 0           # r1 = 0
    addi  r2, r0, 10          # r2 = 10
loop:
    addi  r1, r1, 1           # r1++
    bne   r1, r2, loop        # if r1 != r2 goto loop
    sw    r1, 0(r3)           # store
    lw    r4, 0(r3)           # load
    add   r5, r1, r4          # r5 = r1 + r4
    ret

# ═══════════════════════════════════════════════════════════
# 测试 16: 立即数边界
# ═══════════════════════════════════════════════════════════
test_imm_boundary:
    addi  r1, r0, 0           # 最小
    addi  r1, r0, 2047        # 最大正
    addi  r1, r0, -1          # 最小负
    addi  r1, r0, -2048       # 最大负
    lui   r1, 0xFFFFF         # U-type 边界
    addi  r1, r1, -1          # 组合 -1

# ═══════════════════════════════════════════════════════════
# 测试 17: HLT (停机)
# ═══════════════════════════════════════════════════════════
test_halt:
    nop
    hlt                       # 停机

# ═══════════════════════════════════════════════════════════
# 测试 18: 链接器 fixup (符号引用)
# ═══════════════════════════════════════════════════════════
test_linker:
    .global external_func
    call  external_func        # PC 相对调用, fixup_qiswave_call
    .global external_var
    lui   r1, %hi(external_var)
    addi  r1, r1, %lo(external_var)
    lw    r2, 0(r1)
    ret

# 验证: 18+ 指令家族全部就位
# QOP: qwt/qqt/qft/qrd
# WOP: wconv/watt/wpool/wmix
# MOP: mrt/mqa/mmv/mcl/mconv2d/mpool2d/mnorm2d/mcp
# TOP: ttc/tmr/tqc/sys
# SYNC: barrier/fence
# CTRL: ret/call/jal/beq/bne/blt/bge
# MEM: lw/sw/lh/sh/lb/sb
# LONG: lui/auipc
# 基础: add/sub/and/or/xor/sll/srl/sra
# 立即: addi/andi/ori/xori
# ACC: macc/mrd
# HLT: hlt/nop
