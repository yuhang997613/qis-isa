//===-- RISCVXqiswave.cpp - Clang frontend integration ------*- C++ -*-===//
//
// 注入位置: clang/lib/Basic/Targets/RISCV.cpp
//===----------------------------------------------------------------------===//

#include "clang/Basic/TargetBuiltins.h"
#include "clang/Basic/TargetInfo.h"

namespace clang {

// 在 RISCVTargetInfo::initFeatureMap 中追加:
static void handleXqiswave(const Driver &D, const Arg *A,
                           ArgStringList &CmdArgs) {
  CmdArgs.push_back("-march=rv64ixqiswave");
}

// __riscv_xqiswave 宏定义 (使 <qis.h> 可用)
void RISCVTargetInfo::getTargetDefines(const LangOptions &Opts,
                                       MacroBuilder &Builder) const {
  // ... 原有 RV64 定义
  if (HasXqiswave) {
    Builder.defineMacro("__riscv_xqiswave", "1");
    Builder.defineMacro("__QIS_INSTR_SET", "QIS-1.0");
    Builder.defineMacro("__QIS_GPR_COUNT", "16");
    Builder.defineMacro("__QIS_PSI_COUNT", "16");
  }
}

} // namespace clang
