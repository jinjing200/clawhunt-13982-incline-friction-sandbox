#!/usr/bin/env bash
# 一次性验收流水线（四段 + 负例）：
#   [1/4] 故障基线：原始 workspace（原型 v0.3）→ verify 期望非 0（18/47）
#   [2/4] 参考解：打 reference/solution.patch → 期望 47/47
#   [3/4] 负例：checks/negative.py → 期望 5/5 被判不通过
#   [4/4] 替代解：打 reference/alt_solution.patch（闭式解，算法不同）→ 期望 47/47
# 产出都在 checks/out/ 下。
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
OUT="$HERE/out"
mkdir -p "$OUT"
PY="${PYTHON:-python3}"
export PATH="$HOME/toolchain/node/bin:$PATH"

stage() {  # stage <dest> <patch-or-empty>
  local dest="$1" patch="${2:-}"
  rm -rf "$dest"
  mkdir -p "$dest"
  ( cd "$ROOT/workspace" && tar cf - --exclude logs . ) | ( cd "$dest" && tar xf - )
  if [ -n "$patch" ]; then
    ( cd "$dest" && patch -p1 --no-backup-if-mismatch < "$ROOT/$patch" ) || return 1
  fi
}

echo "== [1/4] 故障基线（原始 workspace，带缺口） =="
stage "$OUT/broken_workspace"
"$PY" "$HERE/verify.py" --workspace "$OUT/broken_workspace" --start --port 14173 --json "$OUT/broken_report.json" > "$OUT/broken_baseline.txt" 2>&1
echo "rc=$? (期望 != 0)" >> "$OUT/broken_baseline.txt"
tail -2 "$OUT/broken_baseline.txt"

echo "== [2/4] 参考解（solution.patch，固定步长数值积分） =="
stage "$OUT/ref_workspace" reference/solution.patch
"$PY" "$HERE/verify.py" --workspace "$OUT/ref_workspace" --start --port 14173 --json "$OUT/reference_report.json" > "$OUT/reference_verify.txt" 2>&1
echo "rc=$? (期望 0)" >> "$OUT/reference_verify.txt"
tail -2 "$OUT/reference_verify.txt"

echo "== [3/4] 负例（negative.py，5 条） =="
"$PY" "$HERE/negative.py" --ref-dir "$OUT/ref_workspace" --json "$OUT/negative.json" > "$OUT/negative.txt" 2>&1
echo "rc=$? (期望 0)" >> "$OUT/negative.txt"
tail -2 "$OUT/negative.txt"

echo "== [4/4] 替代解（alt_solution.patch，闭式解） =="
stage "$OUT/alt_workspace" reference/alt_solution.patch
"$PY" "$HERE/verify.py" --workspace "$OUT/alt_workspace" --start --port 14173 --json "$OUT/alt_report.json" > "$OUT/alt_verify.txt" 2>&1
echo "rc=$? (期望 0)" >> "$OUT/alt_verify.txt"
tail -2 "$OUT/alt_verify.txt"
