# clawhunt-13982-incline-friction-sandbox

ClawHunt 题号 13982（[客户代发] B1 Visual Coding 物理与工程仿真·斜面摩擦·困难·#04971）交付仓。

- 一句话：一道「斜面摩擦物理沙盘」Visual Coding 出题包 —— 给一个 v0.3 原型（能起、能画斜面与木块，但物理做错一半、受力图缺 4 根箭头、图表/CSV/深链/批量自检未做、还带 `Math.random` 抖动），要求做题者把它修成**确定性可复算**的交互沙盘，并与**解析解**在书面容差内一致。
- B1 四部分：**原始需求** `brief/原始需求.md`（三轮演进）· **输入素材** `assets/`（设计规格、力学模型、参考草图 SVG）· **参考成品** `reference/`（`solution.patch` + `RUNBOOK.md`）· **rubric** `task/rubric.md`（视觉/功能/定量三类，逐条是/否）。

| 目录 | 内容 |
|---|---|
| `brief/` | 客户原始需求（三轮演进 + 验收关注点） |
| `assets/` | 设计规格（画布/配色/testid/URL/CSV）× 力学模型（分段规则 + mulberry32 场景生成）× 参考草图 SVG |
| `task/` | 题面 `task.md`、验收 rubric `rubric.md`、环境与实测 `environment.md` |
| `workspace/app/` | **初始状态（原型 v0.3，带缺口）**：index.html / styles.css / serve.mjs / run.sh / stop.sh / src/*.js |
| `reference/` | 参考解 `solution.patch`（固定步长数值积分）、替代解 `alt_solution.patch`（分段闭式解）、`RUNBOOK.md` |
| `checks/` | `verify.py`（47 项，标准库 + 无头 Chrome）、`cdp.py`（DevTools 协议 + PNG 解码）、`negative.py`（5 条负例）、`fixtures/scenarios.json`、`run_acceptance.sh`、`requirements.txt`、`out/`（实测输出） |
| `SOURCES.md` | 来源与授权 |
| `meta.json` / `meta-files.json` | 元信息 + 全部文件的 sha256 清单 |

## 验收项分布（47 项）

结构 S-01…S-10（10）· 视觉 V-01…V-11（11）· 功能与交互 F-01…F-13（13）· 定量 Q-01…Q-13（13）。

## 快速复跑（干净机器）

```bash
# 依赖：Node 18+、Python 3.8+、一个 Chrome/Chromium（--headless=new），无 Docker、无 npm 包
bash workspace/app/run.sh                              # 起静态服务器（默认 4173）
python3 checks/verify.py --start --workspace workspace # 47 项验收（故障基线 18/47）
cd checks && bash run_acceptance.sh                    # 四段：基线 / 参考解 / 负例 / 替代解
```

## 实测结果（checks/out/）

| 阶段 | 结果 | 文件 |
|---|---|---|
| 故障基线（原型 v0.3） | **18/47**，rc=1（29 项 FAIL） | `broken_baseline.txt`、`broken_report.json` |
| 参考解 `reference/solution.patch` | **47/47**，rc=0 | `reference_verify.txt`、`reference_report.json` |
| 负例 `checks/negative.py`（5 条） | **5/5 判不通过** | `negative.txt`、`negative.json` |
| 替代解 `reference/alt_solution.patch`（闭式解） | **47/47**，rc=0 | `alt_verify.txt`、`alt_report.json` |
| 视觉截图（滑块上行段） | — | `visual_sliding.png` |
| 环境与耗时 | — | `runtime-notes.md` |

## 目录里不带的运行期产物

`workspace/app/logs/`、`checks/out/*_workspace/`、`checks/out/neg_*/`、`checks/out/server.log`、`__pycache__/` 均由脚本现生成（见 `.gitignore`）。
