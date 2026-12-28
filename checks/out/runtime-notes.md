# 实测记录（checks/out/runtime-notes.md）

## 1. 机器与环境

| 项 | 值 |
|---|---|
| 系统 | macOS 26.6（darwin-arm64） |
| Node | v22.11.0 |
| Python | 3.9.6 |
| 浏览器 | Google Chrome 159.0.8154.113（`--headless=new`，走 DevTools 协议） |
| 网络 | 不需要（全程离线，只访问本机回环端口） |

## 2. 一轮完整 `checks/run_acceptance.sh`（2026-12-28 20:40:35 → 20:42:37 CST，共 122 s）

| 段 | 命令 | 耗时 | 结果 | 产物 |
|---|---|---|---|---|
| [1/4] 故障基线 | `verify.py --start --workspace out/broken_workspace` | 64 s | **18/47 passed，rc=1**（29 项 FAIL） | `broken_baseline.txt`、`broken_report.json` |
| [2/4] 参考解 | `verify.py --start --workspace out/ref_workspace`（`solution.patch`） | 8 s | **47/47 passed，rc=0** | `reference_verify.txt`、`reference_report.json` |
| [3/4] 负例 | `negative.py --ref-dir out/ref_workspace`（5 条） | 41 s | **5/5 判不通过，rc=0** | `negative.txt`、`negative.json`、`neg_N_0*.{txt,json}` |
| [4/4] 替代解 | `verify.py --start --workspace out/alt_workspace`（`alt_solution.patch`） | 9 s | **47/47 passed，rc=0** | `alt_verify.txt`、`alt_report.json` |

- 无头 Chrome 断线重拉：**0 次**（四个阶段 `chrome_restarts` 均为 0）。
- N-04（Math.random 抖动）的通过数随抽样浮动：本地跑 38/47、干净 clone 跑 37/47；两条必抓项 **S-09、F-13 两次都 FAIL**，`negative.py` 的判定稳定为 PASS。
- 基线 64 s 比参考解 8 s 慢的原因：基线里有些页面断言要等到超时（`navigate` 等 `data-ready=1`，原型没设，走满 25 s 超时）；参考解页面一就绪就返回。

## 3. 负例逐条（`negative.py`，各在与参考解仅差一处源码的 workspace 上跑同一套 47 项）

| 负例 | 注入的缺陷 | 通过数 | 被判 FAIL 的项 | 必抓项是否全中 |
|---|---|---|---|---|
| N-01 | 漏静摩擦判定（v=0 一律按 μk 下滑） | 37/47 | F-01 F-04 F-10 Q-01 Q-02 Q-04 Q-06 Q-08 Q-12 Q-13 | ✓（Q-01 Q-02 Q-08） |
| N-02 | 法向力漏 cosθ（N 与摩擦都用 m·g） | 35/47 | V-09 F-10 F-12 Q-02 Q-03 Q-04 Q-05 Q-06 Q-07 Q-11 Q-12 Q-13 | ✓（Q-02 Q-03 Q-05） |
| N-03 | 批量生成器不按 mulberry32（写死同一组参数） | 43/47 | F-09 F-13 Q-12 Q-13 | ✓（F-09 Q-12 Q-13） |
| N-04 | 初速度加 `Math.random` 抖动（同 URL 重载结果不同） | 37–38/47 | S-09 F-13（必挂）+ F-01 F-04 F-06 F-10 Q-08 Q-09 Q-12 Q-13 中随机若干 | ✓（S-09 F-13 两次都挂） |
| N-05 | 摩擦力 / 重力沿斜面分量箭头没画 | 45/47 | V-06 V-07 | ✓（V-06 V-07） |

## 4. 故障基线 29 项 FAIL 明细（= 做题者的缺口清单）

`S-03 S-09 V-04 V-05 V-06 V-07 V-08 V-10 F-02 F-04 F-05 F-08 F-09 F-10 F-11 F-12 F-13 Q-01 Q-02 Q-03 Q-04 Q-05 Q-06 Q-07 Q-08 Q-10 Q-11 Q-12 Q-13`

基线通过的 18 项：`S-01 S-02 S-04 S-05 S-06 S-07 S-08 S-10 V-01 V-02 V-03 V-09 V-11 F-01 F-03 F-06 F-07 Q-09`。

## 5. 干净 clone 复跑

## 5. 干净 clone 复跑

```bash
git clone https://github.com/jinjing200/clawhunt-13982-incline-friction-sandbox.git /tmp/clone13982
cd /tmp/clone13982 && bash checks/run_acceptance.sh
```

| 项 | 值 |
|---|---|
| commit | `7053f8c4b5da5db29b41fc162a2c350391a9208a8`（main，42 文件：meta.json 清单 40 + meta.json + meta-files.json） |
| 起止 | 2026-12-28 20:47:04 → 20:49:03 CST，**119 s** |
| [1/4] 基线 | `SUMMARY 18/47 passed`，rc=1（63 s） |
| [2/4] 参考解 | `SUMMARY 47/47 passed`，rc=0（8 s） |
| [3/4] 负例 | `NEGATIVE SUMMARY OK (5/5 负例被判不通过)`，rc=0（40 s） |
| [4/4] 替代解 | `SUMMARY 47/47 passed`，rc=0（8 s） |
| Chrome 断线重拉 | 0 次（全部 txt 无 `[cdp]` 行） |
| 与本地跑的差异 | 只差在耗时（本地 122 s / clone 119 s）；各项通过数、FAIL 清单、负例通过数完全一致 |

## 6. 备注

- `visual_sliding.png` 是最后一段（替代解）在 V 组截的图：滑块上行段，`V-04…V-09` 的逐色像素计数就是在这张图上算的。
- `checks/out/ref_workspace/`、`alt_workspace/`、`broken_workspace/`、`neg_N_0*/` 是脚本现生成的临时目录，不入库。
