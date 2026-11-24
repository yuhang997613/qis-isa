//===- QISWaveSubtarget.h - QISWave Subtarget Information ------*- C++ -*-===//
//
// Subtarget 抽象: 描述一个具体的 QISWave 处理器型号 (qis-pcu-v1/v2)
// 控制指令集可用性、流水线特性、调度策略
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVESUBTARGET_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVESUBTARGET_H

#include "QISWaveFrameLowering.h"
#include "QISWaveInstrInfo.h"
#include "QISWaveRegisterInfo.h"
#include "llvm/CodeGen/SelectionDAGTargetInfo.h"
#include "llvm/CodeGen/TargetSubtargetInfo.h"
#include <string>

namespace llvm {

class QISWaveTargetMachine;

// ── SubtargetFeatures 序列化串 ──
//
// 运行时根据 -march=rv64ixqiswave 等开关生成
// 格式: +ext1,-ext2,+ext3
//
// 例如: +qis,+wave,+moe,+barrier,+emram

class QISWaveSubtarget : public TargetSubtargetInfo {
public:
  // ── 家族可用性 (从 -mattr 读入) ──
  bool HasQIS = false;       // QOP 家族
  bool HasWave = false;      // WOP 家族
  bool HasMOE = false;       // MOP 家族 (含 MoE 路由)
  bool HasBarrier = false;   // 屏障同步
  bool HasEMRAM = false;     // 48-bit eMRAM 寻址
  bool HasFastQWT = false;   // 硬件 QWT 加速
  bool HasWOPTile = false;   // 2D WOP tile 加速
  bool HasMOPConv2D = false; // MOP_MCONV2D 指令
  bool HasMOPNorm2D = false; // MOP_MNORM2D 指令
  bool HasTTCExt = false;    // TOP 周期触发扩展

  // ── 派生属性 ──
  unsigned HasStdExtQISWave() const { return HasQIS && HasWave; }
  bool hasQIS() const { return HasQIS; }
  bool hasWave() const { return HasWave; }
  bool hasMOE() const { return HasMOE; }
  bool hasBarrier() const { return HasBarrier; }
  bool hasEMRAM() const { return HasEMRAM; }

  // ── 处理器型号 ──
  enum ProcessorModels {
    QIS_PCU_V1,  // 基础型: 1 PCU, 16KB eMRAM
    QIS_PCU_V2,  // 增强型: 4 PCU, 64KB eMRAM, 全 QOP/WOP/MOP
  };
  ProcessorModels ProcModel = QIS_PCU_V1;

  // ── 几何参数 ──
  unsigned NumPCUs = 1;        // PCU 数量
  unsigned EM RAMSize = 16384;  // eMRAM 容量 (bytes)
  unsigned MaxInterleave = 4;  // 流水线交错度

  // ── 类成员 (LLVMTargetMachine 提供) ──
  QISWaveFrameLowering FrameLowering;
  QISWaveInstrInfo InstrInfo;
  QISWaveRegisterInfo RegInfo;

  // ── 调度模型 (在 .td 中定义) ──
  InstrItinData *InstrItins = nullptr;

public:
  QISWaveSubtarget(const Triple &TT, StringRef CPU, StringRef FS,
                   const QISWaveTargetMachine &TM);

  /// 解析 -mattr 字符串, 打开对应特性
  void ParseSubtargetFeatures(StringRef CPU, StringRef FS);

  // ── 必选接口 (TargetSubtargetInfo 抽象) ──
  const TargetFrameLowering *getFrameLowering() const override {
    return &FrameLowering;
  }
  const TargetInstrInfo *getInstrInfo() const override { return &InstrInfo; }
  const TargetRegisterInfo *getRegisterInfo() const override { return &RegInfo; }
  const SelectionDAGTargetInfo *getSelectionDAGInfo() const override {
    return nullptr;
  }
  const CallLowering *getCallLowering() const override { return nullptr; }

  /// 调度模型: 用于列表调度器
  const InstrItinerary *getInstrItinerary() const {
    return InstrItins ? &InstrItins->Itinerary : nullptr;
  }

  /// 自动推断 PCU 数量
  unsigned getNumPCUs() const {
    return ProcModel == QIS_PCU_V2 ? 4 : 1;
  }

  /// 是否需要 barriers 同步 (多 PCU 才有)
  bool needsBarrier() const {
    return getNumPCUs() > 1 || HasBarrier;
  }
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVESUBTARGET_H
