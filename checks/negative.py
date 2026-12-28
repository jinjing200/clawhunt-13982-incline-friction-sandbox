#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""负例（negative cases）：证明「不完整实现 / 规避测试 / 视觉缺件 / 口径错误」过不了 verify.py。

做法：把参考解 workspace（checks/out/ref_workspace）复制一份，只改一处源码，再跑同一套 verify.py，
断言指定检查项必须 FAIL。

用法：python3 checks/negative.py [--ref-dir checks/out/ref_workspace] [--json checks/out/negative.json]
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

CASES = [
    {
        "id": "N-01",
        "title": "漏静摩擦判定：v=0 一律按 μk 下滑（tanθ ≤ μs 也不站住）",
        "file": "app/src/physics.js",
        "replacements": [("if (s / c <= muS) return { regime: 'static', a: 0 };",
                          "if (false) return { regime: 'static', a: 0 };")],
        "expect_fail": ["Q-01", "Q-02", "Q-08"],
    },
    {
        "id": "N-02",
        "title": "法向力漏 cosθ：N 与摩擦都用 m·g（力读数、摩擦、加速度、能量账全偏）",
        "file": "app/src/physics.js",
        "replacements": [
            ("  const th = thetaDeg * DEG;\n  const s = Math.sin(th), c = Math.cos(th);\n  const dt = DT;",
             "  const th = thetaDeg * DEG;\n  const s = Math.sin(th), c = 1;\n  const dt = DT;"),
            ("  const th = thetaDeg * DEG;\n  const s = Math.sin(th), c = Math.cos(th);\n  if (v === 0) {",
             "  const th = thetaDeg * DEG;\n  const s = Math.sin(th), c = 1;\n  if (v === 0) {")],
        "expect_fail": ["Q-02", "Q-03", "Q-05"],
    },
    {
        "id": "N-03",
        "title": "规避契约：批量场景生成器不按 mulberry32，写死同一组参数",
        "file": "app/src/physics.js",
        "replacements": [("const rnd = mulberry32(seed);", "const rnd = () => 0.42;")],
        "expect_fail": ["F-09", "Q-12", "Q-13"],
    },
    {
        "id": "N-04",
        "title": "非确定性：初始速度加 Math.random 抖动（同 URL 重载结果不同）",
        "file": "app/src/physics.js",
        "replacements": [("  let x = 0, v = v0, eFric = 0;",
                          "  let x = 0, v = v0 + (Math.random() - 0.5) * 0.02, eFric = 0;")],
        "expect_fail": ["S-09", "F-13"],
    },
    {
        "id": "N-05",
        "title": "视觉缺件：摩擦力与重力沿斜面分量箭头没画",
        "file": "app/src/render.js",
        "replacements": [
            ("  arrow(ctx, P.x, P.y, fdx, fdy, clampLen(fNow * LAYOUT.arrowPxPerN), COLORS.friction, 4);",
             "  /* friction arrow removed */"),
            ("  arrow(ctx, c.x - g.n.x * 10, c.y - g.n.y * 10, -g.d.x, -g.d.y,\n        clampLen(Gcomp * LAYOUT.arrowPxPerN), COLORS.gcomp, 4);",
             "  /* gcomp arrow removed */"),
        ],
        "expect_fail": ["V-06", "V-07"],
    },
]


def stage(ref_dir, dst):
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(ref_dir, dst, ignore=shutil.ignore_patterns("logs", "data", "*.log", "__pycache__"))


def run_case(case, ref_dir, idx):
    out_dir = os.path.join(HERE, "out")
    dst = os.path.join(out_dir, "neg_" + case["id"].replace("-", "_"))
    stage(ref_dir, dst)
    p = os.path.join(dst, case["file"])
    src = open(p, encoding="utf-8").read()
    for old, new in case["replacements"]:
        if old not in src:
            raise SystemExit("负例 %s：找不到要替换的源码片段：%r" % (case["id"], old[:80]))
        src = src.replace(old, new, 1)
    open(p, "w", encoding="utf-8").write(src)
    port = 14180 + idx
    json_path = os.path.join(out_dir, "neg_%s.json" % case["id"].replace("-", "_"))
    txt_path = os.path.join(out_dir, "neg_%s.txt" % case["id"].replace("-", "_"))
    with open(txt_path, "w", encoding="utf-8") as f:
        subprocess.run([sys.executable, os.path.join(HERE, "verify.py"), "--workspace", dst,
                        "--start", "--port", str(port), "--json", json_path],
                       stdout=f, stderr=subprocess.STDOUT)
    try:
        rep = json.load(open(json_path, encoding="utf-8"))
    except Exception:
        return {"id": case["id"], "title": case["title"], "verdict": "FAIL", "failed": [],
                "expected_fail": case["expect_fail"], "missing": case["expect_fail"], "passed": 0, "total": 0,
                "error": "verify.py 未产出 JSON（见 %s）" % txt_path}
    fails = {x["id"] for x in rep["results"] if not x["ok"]}
    missing = [c for c in case["expect_fail"] if c not in fails]
    return {
        "id": case["id"], "title": case["title"],
        "verdict": "PASS" if not missing else "FAIL",
        "failed": sorted(fails), "expected_fail": case["expect_fail"], "missing": missing,
        "passed": rep["passed"], "total": rep["total"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref-dir", default=os.path.join(HERE, "out", "ref_workspace"))
    ap.add_argument("--json", default=os.path.join(HERE, "out", "negative.json"))
    args = ap.parse_args()
    ref = os.path.abspath(args.ref_dir)
    if not os.path.isdir(ref):
        print("缺少参考解 workspace：%s（请先跑 checks/run_acceptance.sh）" % ref)
        sys.exit(2)
    out = []
    for i, c in enumerate(CASES):
        res = run_case(c, ref, i)
        out.append(res)
        print("%s %s %s  失败项=%s 缺=%s (%d/%d 通过)" % (
            res["verdict"], res["id"], res["title"], ",".join(res["failed"]) or "-",
            ",".join(res["missing"]) or "-", res["passed"], res["total"]))
    ok = all(x["verdict"] == "PASS" for x in out)
    with open(args.json, "w", encoding="utf-8") as f:
        json.dump({"all_ok": ok, "cases": out}, f, ensure_ascii=False, indent=1)
    print("NEGATIVE SUMMARY %s (%d/%d 负例被判不通过)" % (
        "OK" if ok else "BROKEN", sum(1 for x in out if x["verdict"] == "PASS"), len(out)))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
