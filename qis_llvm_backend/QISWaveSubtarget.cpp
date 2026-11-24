//===- QISWaveSubtarget.cpp - QISWave Subtarget Implementation -*- C++ -*-===//
//
// 实现 -mattr 解析、处理器型号推断
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveSubtarget.h"
#include "QISWaveTargetMachine.h"
#include "llvm/Support/TargetParser.h"

using namespace llvm;

#define GET_SUBTARGETINFO_TARGET_DESC
#define GET_SUBTARGETINFO_CTOR
#include "QISWaveGenSubtargetInfo.inc"

void QISWaveSubtarget::ParseSubtargetFeatures(StringRef CPU, StringRef FS) {
  // ── 默认全开 (qis-pcu-v2 缺省配置) ──
  HasQIS = true;
  HasWave = true;
  HasMOE = true;
  HasBarrier = true;
  HasEMRAM = true;
  HasFastQWT = true;
  HasWOPTile = true;
  HasMOPConv2D = true;
  HasMOPNorm2D = true;
  HasTTCExt = true;
  ProcModel = QIS_PCU_V2;
  NumPCUs = 4;
  EMRAMSize = 65536;
  MaxInterleave = 4;

  // ── 解析 CPU 字符串 ──
  if (CPU.empty() || CPU == "generic") {
    // 默认 v2
  } else if (CPU == "qis-pcu-v1") {
    ProcModel = QIS_PCU_V1;
    NumPCUs = 1;
    EMRAMSize = 16384;
    MaxInterleave = 1;
    // v1 不支持部分扩展
    HasMOPConv2D = false;
    HasMOPNorm2D = false;
    HasWOPTile = false;
  } else if (CPU == "qis-pcu-v2") {
    // 默认
  } else {
    // 未知型号: 警告 + 降级到 v1
    errs() << "[QISWave] 未知 CPU '" << CPU << "', 降级到 qis-pcu-v1\n";
    ProcModel = QIS_PCU_V1;
    NumPCUs = 1;
    EMRAMSize = 16384;
    MaxInterleave = 1;
  }

  // ── 解析 -mattr 字符串 (格式: +ext1,-ext2,+ext3) ──
  if (FS.empty())
    return;

  while (!FS.empty()) {
    StringRef Feature;
    std::tie(Feature, FS) = FS.split(',');

    // 去掉前导 +
    bool IsOn = true;
    if (Feature.startswith("+")) {
      Feature = Feature.drop_front();
      IsOn = true;
    } else if (Feature.startswith("-")) {
      Feature = Feature.drop_front();
      IsOn = false;
    }

    // 特性开关
    if (Feature == "qis")          HasQIS = IsOn;
    else if (Feature == "wave")    HasWave = IsOn;
    else if (Feature == "moe")     HasMOE = IsOn;
    else if (Feature == "barrier") HasBarrier = IsOn;
    else if (Feature == "emram")   HasEMRAM = IsOn;
    else if (Feature == "fast-qwt")HasFastQWT = IsOn;
    else if (Feature == "wop-tile")HasWOPTile = IsOn;
    else if (Feature == "mop-conv2d") HasMOPConv2D = IsOn;
    else if (Feature == "mop-norm2d") HasMOPNorm2D = IsOn;
    else if (Feature == "ttc-ext") HasTTCExt = IsOn;
    else if (!Feature.empty()) {
      errs() << "[QISWave] 未知特性 '" << Feature << "', 忽略\n";
    }
  }
}

QISWaveSubtarget::QISWaveSubtarget(const Triple &TT, StringRef CPU, StringRef FS,
                                    const QISWaveTargetMachine &TM)
    : QISWaveGenSubtargetInfo(TT, CPU, FS),
      FrameLowering(TT),
      InstrInfo(*this),
      RegInfo(*this) {
  ParseSubtargetFeatures(CPU, FS);
  InstrItins = getInstrItineraryForCPU(CPU);
}
