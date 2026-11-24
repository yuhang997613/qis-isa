//===- QISWave.h - QISWave LLVM Backend Common Definitions -*- C++ -*-===//
//
// 公共枚举、命名空间、SDNode 定义
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVE_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVE_H

#include "llvm/CodeGen/SelectionDAGNodes.h"
#include "llvm/IR/IntrinsicsQISWave.h"  // 自动生成 (来自 .td)
#include "llvm/Target/TargetMachine.h"

namespace llvm {

class QISWaveTargetMachine;
class QISWaveSubtarget;
class QISWaveTargetLowering;
class QISWaveRegisterInfo;
class QISWaveInstrInfo;
class QISWaveFrameLowering;
class QISWaveMachineFunctionInfo;

// ═══════════════════════════════════════════════════════════
// QISWaveISD — 自定义 SDNode 命名空间
// ═══════════════════════════════════════════════════════════
namespace QISWaveISD {

enum {
  FIRST_NUMBER = ISD::BUILTIN_OP_END,

  // 基础
  RET,        // return
  CALL,       // direct call
  CALLR,      // indirect call
  BRCC,       // branch conditional
  BR_JT,      // jump table

  // 算术
  LUI,        // load upper immediate
  ADDI,       // add immediate

  // QIS 屏障
  BARRIER,    // 屏障同步
  FENCE,      // 内存屏障
  HALT,       // 停机

  // 复数 / 波域
  WCONV,      // 复波卷积
  WATT,       // 复波注意力
  WPOOL,      // 复波池化
  WMIX,       // 复波 MoE

  // 量子
  QWT,        // 量子波变换
  QQT,        // 量子态分块
  QFT,        // 量子傅里叶
  QRD,        // 量子态读取

  // 矩阵 / MoE
  MRT,        // 矩阵转置
  MQA,        // 矩阵量化
  MMV,        // 矩阵向量乘
  MCL,        // 矩阵清零
  MCONV2D,    // 2D 卷积
  MPOOL2D,    // 2D 池化
  MNORM2D,    // 2D 归一化
  MCPY,       // 矩阵复制

  // 时间触发
  TTC,        // 时间触发控制
  TMR,        // 计时器
  TQC,        // 时间量子化
  SYS,        // 系统调用

  LAST_QISWAVE_ISD
};

} // namespace QISWaveISD

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVE_H
