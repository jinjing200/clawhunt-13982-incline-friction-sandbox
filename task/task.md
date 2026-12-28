# 题目 #04971 · 斜面摩擦物理沙盘（Visual Coding · 物理与工程仿真 · 困难）

## 0. 一句话

客户（物理课程组）要一个**可交互、可复算**的「斜面摩擦」网页沙盘：可调 θ / μs / μk / m / v0，能演示**静止→下滑、上行→停住、上行→回转下滑、下坡减速→停住**四种情形，带受力矢量图、轨迹、v–t / x–t 曲线、CSV 导出和**批量自检**（24 组随机场景 vs 解析解）。
仓库里是前一位外包留下的 **v0.3 原型**：能起、能画斜面和一个木块、能拖滑块改标签，但**物理做错了一半（无静摩擦、法向力漏 cosθ、上行到顶直接粘住）、受力图缺 4 根箭头、图表/CSV/深链/批量自检都没做、仿真里还留着 `Math.random()` 抖动**。

## 1. 你拿到什么

```
brief/原始需求.md            客户三轮需求原文（决定「做什么」）
assets/设计规格.md           画布/配色/控件/URL/CSV 契约（决定「长什么样、怎么交互」）
assets/力学模型.md           物理模型、分段规则、批量场景生成算法（决定「算得对不对」）
assets/参考草图.svg          布局线框
task/rubric.md               验收 rubric（每条可判是/否）
workspace/app/               ★ 你要改的工程（初始态 = v0.3 原型，带缺口）
  index.html  styles.css  serve.mjs  run.sh  stop.sh
  src/config.js   src/physics.js  src/render.js  src/chart.js  src/csv.js  src/main.js
checks/verify.py             ★ 验收器（只读，不许改）
checks/cdp.py                verify 用的无头 Chrome/DevTools 客户端（只读）
checks/fixtures/scenarios.json  8 个单次场景的地面真值（只读，不许改）
checks/negative.py           负例脚本（只读）
checks/run_acceptance.sh     四段验收流水线：基线 / 参考解 / 负例 / 替代解
```

## 2. 必须达成（验收口径）

1. `bash workspace/app/run.sh` 起静态服务器（默认端口 4173），**零 npm 依赖、离线可跑**（`node serve.mjs` 即可，不联网、不引 CDN）。
2. `python3 checks/verify.py --start --workspace workspace` 跑出 **47/47 PASSED**：
   结构 S 10 · 视觉 V 11 · 功能与交互 F 13 · 定量 Q 13。
3. 8 个地面真值场景（`checks/fixtures/scenarios.json`）在给定时刻与**解析解**一致：位移 ±0.01 m、速度 ±0.05 m/s、加速度 ±0.05 m/s²、力 ±0.02 N。
4. 批量自检：`seed=20261228` 生成 24 组场景（算法见 `assets/力学模型.md`），逐组 10 s 仿真，表格 24 行、绝对值误差在阈值内、`data-pass="24/24"`；换 `seed=777` 结果同样与独立重算一致。
5. 确定性：同一 URL 重新加载后再导出，CSV **逐字节相同**；源码不得出现 `Math.random`。
6. 详见 `task/rubric.md`（视觉 / 功能 / 定量三类判据，逐条是/否）。

## 3. 物理模型（详见 assets/力学模型.md）

- g = 9.81；x 沿斜面向上为正；N = m g cosθ；滑动 f = μk N；静摩擦上限 μs N。
- v = 0 时：tanθ ≤ μs（含等号）→ 静止；否则从静止下滑。
- 滑动中 v 过零**必须**重新判定：tanθ ≤ μs → 粘住；否则回转。
- 固定步长 0.001 s，4 s → 4001 个样本；过零那一刻必须**按 tanθ 与 μs 重新判定粘住还是回转**（不是简单把 v 截断为 0）。
- 能量账：`e_fric + ½mv² + mgx·sinθ = ½mv₀²`。

> 参考解与替代解分别用「固定步长数值积分 + 过零子步精化」和「分段闭式解」两种完全不同的算法，都能 47/47 —— 契约约束的是**结果与行为**，不是某一种实现。

## 4. 契约摘要（权威版本在 assets/设计规格.md）

- **页面结构**：`[data-testid=app]`（`data-ready="1"` / `data-playing` / `data-mode`）、`canvas[data-testid=stage]` 960×600、
  5 个滑块（`slider-theta/mus/muk/v0/m`，范围见规格）、`input-seed`、`select-mode`（single/batch）、`select-speed`（0.25/0.5/1/2）、
  4 个按钮（`btn-play` / `btn-reset` / `btn-export-csv` / `btn-batch-run`）。
- **读数**：`readout-t/x/v/a/n/f/fmax` 带 `data-value`（纯数字）；`readout-regime` 带 `data-regime` ∈ static/up/down。
- **受力图颜色**（逐色计数）：G `#475569`、N `#2563eb`、f `#dc2626`、重力沿斜面分量 `#7c3aed`、速度 `#059669`、轨迹 `#94a3b8`、斜面 `#334155`、滑块 `#f59e0b`。
- **URL 深链**：`?theta=&mus=&muk=&v0=&m=&seed=&t=`；`t` 是暂停游标；控件变化后 `history.replaceState` 回写。
- **图表**：`svg[data-testid=chart]` 内 `polyline[data-testid=series-v]`、`series-x`，每 10 ms 一点（401 点）。
- **CSV**：`incline-friction.csv`，表头 `t,x,v,a,regime,f_actual,e_fric,ke,pe`，4001 行数据。
- **批量表**：`tr[data-idx]` × 24，列 `idx theta muS muK v0 m slides tStopAna tStopNum xStopAna xStopNum errT errX pass`；
  `[data-testid=batch-summary]` 带 `data-pass` / `data-max-errt` / `data-max-errx`；未定义值（不会停）写 `—`。
- **模块 API**（`app/src/physics.js` 必须导出，供 verify 直接 import）：
  - `simulate(params, tMax=4.0)` → `{samples[4001], tStop, xStop, slides}`，样本字段 `t x v a regime f fMax normal eFric ke pe`；
  - `analyticAt(params, t)` → `{x, v, a, regime, tStop, xStop, slides}`；
  - `generateScenarios(seed, count)` → `[{index, thetaDeg, muS, muK, v0, m}]`。

## 5. 约束

- 只改 `workspace/app/` 下的文件；**不许改** `checks/verify.py`、`checks/cdp.py`、`checks/fixtures/scenarios.json`。
- 不许硬编码期望结果：verify 会用 fixtures 之外的自算场景（含 seed 777 批量）复算。
- 零第三方依赖：不装 npm 包、不引外网资源；`package.json` 不允许出现 dependencies。
- 不许用 `Math.random` / 时间 / 进程相关的随机源；确定性是硬要求。
- 不改物理语义（见 §3），不自选 g 值。

## 6. 交付物

1. 修好/补全后的 `workspace/app/`：`bash run.sh` 起得来，`python3 checks/verify.py --start --workspace workspace` → 47/47。
2. `RUNBOOK.md`：每一处缺口写「现象 → 证据 → 根因 → 改法 → 复跑判据」，并附静止/上行/回转/下坡四种情形的解析推导。
3. 改动 patch（`git diff` / `diff -ruN` 输出）。
4. 复跑记录：verify.py 完整输出 + 环境版本（`node -v`、`python3 -V`、Chrome 版本）。

## 7. 环境与提示

- 只需要 Node 18+（跑静态服务器）与 Python 3.8+（跑 verify）+ 一个 Chrome/Chromium（verify 用它截图做视觉检查，`CHROME_BIN` 可指定）。
- 先跑一遍 `python3 checks/verify.py --start --workspace workspace` 看基线：**18/47**（29 项 FAIL），失败项就是你缺口的清单。
- 按 S → V → F → Q 的顺序做：先把结构/模块契约补齐，再画箭头与图表，再接通交互，最后修物理与批量自检。
- 数值上最容易翻车的是**过零**：上行减速到 0 的那一刻，是粘住还是回转，取决于 tanθ 与 μs，而不是「方向变了就粘住」。
