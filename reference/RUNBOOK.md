# 参考解 RUNBOOK（斜面摩擦物理沙盘 · 从 18/47 到 47/47）

> 适用对象：`workspace/app`（原型 v0.3）。参考解 = `reference/solution.patch`（固定步长数值积分）；
> 替代解 = `reference/alt_solution.patch`（分段闭式解，算法完全不同，同样 47/47）。

## 0. 定位：先看基线，再逐项对缺口

```
cd workspace && bash app/run.sh                          # 静态服务器（默认 4173）
cd .. && python3 checks/verify.py --start --workspace workspace
SUMMARY 18/47 passed   (rc=1，29 项 FAIL)
```

29 个 FAIL 按组看：S-03 / S-09 / V-04…V-08 / V-10 / F-02、F-04、F-05、F-08…F-13 / Q-01…Q-08、Q-10…Q-13。
每一组对应一处缺口，下面按「现象 → 证据 → 根因 → 改法 → 复跑判据」逐条写。

## 1. 缺口清单与改法

### G1 物理核心做错了一半（`src/physics.js` 的 `simulate`）

| 现象（基线检查） | 根因 | 改法 |
|---|---|---|
| Q-01 / Q-08 FAIL：θ25/μs0.55（tan25=0.466≤0.55）居然在下滑；θ45/μs1.00 也下滑 | 没有静摩擦判定：v=0 时一律按下滑处理 | `regimeOf(thetaDeg, muS, muK, v)`：v=0 且 tanθ≤μs（含等号）→ `static, a=0` |
| Q-02 FAIL：N=19.62 N（应为 17.78 N） | 法向力写成 `m*G`，漏了 `cosθ` | `normal = m*G*cosθ`，`fMax = μs*normal`，滑动摩擦 `f = μk*normal` |
| Q-05 FAIL：θ40/μs0.50/v0=2.5 冲上坡后停在坡上，没有回转 | 过零时 `v=0` 后就永远粘住 | 过零后**重新判定**：tanθ≤μs 才粘住（记 `tStop/xStop`）；否则按下滑继续走完本步剩余时间 |
| Q-03 / Q-06 / Q-07 FAIL：加速度、速度全偏 | 摩擦项方向用 `Math.sign(v)` 但静摩擦/动摩擦没分开 | 滑动段：`a = −g·sinθ − sign(v)·μk·g·cosθ`；静止起滑：`a = −g·(sinθ − μk·cosθ)` |
| Q-09 FAIL：质量不同轨迹不同 | 加速度里混入了质量（摩擦/重力都乘了 m 又没约掉） | 加速度与质量无关；质量只进 `f / fMax / N / KE / PE / eFric` |
| Q-10 FAIL：能量账不闭合 | `eFric` 用 `μk·m·G·|dx|`（漏 cosθ） | `Δe_fric = μk·m·G·cosθ·|dx|`；每步累加，`KE+PE+eFric ≡ E0` |
| S-09 / F-13 FAIL：两次加载结果不同 | `v = v0 + (Math.random()-0.5)*0.05` | 删掉抖动；确定性靠「固定步长 + 固定算法」 |

**过零处理（参考解写法）**：本步 `v·(v+a·dt) ≤ 0` 时，`t_c = −v/a` 是过零时刻，先把 `x`、`eFric` 推进到 `t_c`，令 `v=0`，再用 `regimeOf(0)` 判定；粘住则记录 `tStop=(i+dt 计数)`、`xStop=x`，这一步剩余时间不再动；回转则用新的 `a` 把剩余 `dt−t_c` 走完（从静止起算 `½a·rem²`）。
（实测：不做子步精化、直接把 `v` 截断为 0 的朴素写法，对解析解最大误差约 2e-4 m，也在验收容差内；精化只是把误差压到 1e-6 量级，属加分项。）

**复跑判据**：Q-01…Q-10 全 PASS；`Q-10 max_residual` < 1e-9。

### G2 解析解与批量场景生成是占位（`src/physics.js`）

- `analyticAt(params, t)` 返回全 0；`generateScenarios(seed, count)` 返回 `[]`。
- 改法：按 §2 的四段闭式解实现 `analyticAt`；按 `assets/力学模型.md` §批量 的 mulberry32 契约实现生成器（6 次取数/场景、half-up 取整）。
- 复跑判据：Q-11 / Q-12 / Q-13 PASS。

### G3 常量不全（`src/config.js`）

- 缺 `BATCH_TMAX=10`、`BATCH_COUNT=24`、`REGIME_TEXT`、`LIMITS`、以及 6 个颜色常量（`normal/friction/gcomp/velocity/trail/blockEdge`）和箭头比例。
- 复跑判据：V-04…V-09 的颜色对得上。

### G4 受力图缺件（`src/render.js`）

| 现象 | 根因 | 改法 |
|---|---|---|
| V-04 FAIL（重力像素 0）：`#475569` 没出现 | 原型用 `#94a3b8` 画重力 | 用 `COLORS.gravity #475569`，从滑块中心竖直向下，长度 `min(12·mg, 180)` |
| V-05 FAIL | 法向力根本没画 | 从接触点 `P = C − n·(blockH/2)` 沿外法向 `n=(−sinθ,−cosθ)`，长度 `min(12·N,180)`，`#2563eb` |
| V-06 FAIL | 摩擦力没画 | 从 P 沿坡面：滑动时与 v 反向，静止时沿坡面向上；`#dc2626` |
| V-07 FAIL | 重力沿斜面分量没画 | 从中心偏 `−n·10px` 沿坡面向下，`#7c3aed` |
| V-08 FAIL | 速度矢量没画 | 从中心偏 `+n·10px`，`|v|>0.02` 才画，比例 40px/(m/s)，`#059669` |
| V-09 FAIL | 轨迹没画 | 每若干样本连一次滑块中心（≤400 点），`#94a3b8` |
| V-03 过 | 斜面/滑块已有 | 保持 |

**避坑**：同一方向的两根箭头（上行时 f 与 gcomp 都朝坡下）要分不同起点（P 与 C−n·10），否则后画的会把先画的盖掉、逐色计数不达标。

### G5 图表是空壳（`src/chart.js`）

- 现象：V-10 FAIL（`series-v` / `series-x` 不存在，`chart` 无文本）。
- 改法：每 10 ms 取样 → 401 点 → `<polyline data-testid="series-v">`（`#059669`）与 `series-x`（`#2563eb`），加 `t / s` 轴标与「v / (m·s⁻¹) 与 x / m」文本。
- 复跑判据：V-10 PASS（两条 ≥300 点 + 含 `t / s`）。

### G6 CSV 只有表头（`src/csv.js`）

- 现象：F-11 FAIL（1 行）；F-12 FAIL。
- 改法：每行 `t.toFixed(3), x/v/a.toFixed(6), regime, f.toFixed(4), eFric/ke/pe.toFixed(6)`，4001 行；文件名 `incline-friction.csv`。
- 复跑判据：F-11 PASS（4002 行含表头）、F-12 PASS（t=0/2/4 与解析解一致）。

### G7 入口没接线（`src/main.js`）

| 现象 | 改法 |
|---|---|
| F-02 FAIL：URL 参数不生效 | 启动时 `new URLSearchParams(location.search)` 读 `theta/mus/muk/v0/m/seed/t`，同步到控件并定位游标 |
| F-04 FAIL：拖滑块不重算 | 每个滑块 `input` → 写回 `P[key]` → `simulate` → 重绘 + 重写 URL（`history.replaceState`） |
| F-05 / F-06 FAIL：播放、重置没反应 | `requestAnimationFrame` 按 `dReal×speed` 推进游标；`data-playing` 置 1/0；重置回 0 并暂停 |
| F-08…F-10、Q-12、Q-13 FAIL：批量没实现 | `runBatch()`：生成 24 组建 24 行 `tr[data-idx]`（14 个 `td[data-col]`），算 `errT/errX/pass`，写 `batch-summary` 的 `data-pass/data-max-errt/data-max-errx`；未定义写 `—` |
| F-11 / F-13 FAIL：导出没绑定 | `btn-export-csv` → `Blob` + `<a download="incline-friction.csv">` |
| F-07 PASS（基线已过） | 模式切换只切 `hidden` 即可 |
| V-01 依赖 `data-ready` | 首帧渲染完再置 `data-ready="1"` |

### G8 结构与契约（`index.html` / `styles.css`）

- 基线 S-03 缺 `src/prng.js`（参考解新增：`mulberry32(seed)`）。
- `canvas` CSS 尺寸必须是 960×600 且**不留 border**（border 会让 1:1 像素映射错位、背景色取到边线色）。
- 复跑判据：S-01…S-10 全 PASS。

## 2. 解析解推导（四段闭式，参考解与 verify.py 各自独立实现同一组公式）

记 s=sinθ, c=cosθ, tanθ=s/c；g=9.81。x 沿斜面向上为正。

1. **v0 = 0，tanθ ≤ μs**：静止。x=0, v=0, a=0, f=mg·s, N=mg·c, t_stop=0。
2. **v0 = 0，tanθ > μs**：下滑，a_d = g(s−μk c)：x(t) = −½a_d t²，v = −a_d t，永不停（t_stop 无）。
3. **v0 > 0（上行）**：a₁ = g(s+μk c)，t_up = v0/a₁，s_up = v0²/(2a₁)。
   - t < t_up：x = v0 t − ½a₁t²，v = v0 − a₁t，state=up。
   - t ≥ t_up：若 tanθ ≤ μs → 停在 s_up（t_stop=t_up）；否则回转，a_d = g(s−μk c)，x = s_up − ½a_d(t−t_up)²，v = −a_d(t−t_up)。
4. **v0 < 0（下坡初速）**：
   - 若 μk ≥ tanθ：a₂ = g(μk c − s) ≥ 0 减速，t_stop = |v0|/a₂，x_stop = −v0²/(2a₂)（从此静止，因 μs≥μk≥tanθ）。
   - 若 μk < tanθ：a_d = g(s−μk c)，x = v0 t − ½a_d t²，一直加速下滑，不停。
5. 边界：tanθ = μs 按「静止」处理（`<=`，含等号）；θ45/μs1.00 即此边界。

**能量恒等式**：e_fric = ½mv0² − (½mv² + mgx·s)，逐步累加 `μk·m·g·c·|Δx|` 与之相等（误差来自浮点）。

## 3. 看起来对、其实不行的改法（实测或用检查项可判）

| 想法 | 为什么不行 | 被谁抓 |
|---|---|---|
| 用 μs 当动摩擦系数 | 下滑加速度偏小、上行减速偏快 | Q-03、Q-05、Q-07 |
| 摩擦方向恒沿坡面向下 | 上行时对、回转后错（应向上） | Q-06、Q-05 |
| 法向力用 m·g | 力读数与摩擦都偏大 | Q-02、Q-03 |
| g 取 10 | 2% 误差，超出 0.05 m/s 容差 | Q-03（v 差 ~0.05） |
| 过零就 `v=0` 不判 μs | 回转场景停住不动 | Q-05 |
| 用 `Math.random()` 抖动或按时间步进 | 同 URL 重载两次结果不同 | S-09、F-13 |
| 批量场景自己编或不按 mulberry32 | 参数与独立生成器对不上 | F-09、Q-12、Q-13 |
| 只画重力一根箭头 | 逐色计数不到 | V-05…V-08 |
| 图表只画一条线 | 缺 `series-x` | V-10 |
| 把结果写死成 fixtures 的 8 组 | seed=777 的批量与 fixtures 外场景照抓 | Q-12、Q-13 |

## 4. 替代解（`alt_solution.patch`）为什么也算对

- 参考解：固定步长 1 ms 数值积分（`v += a·dt`、`x += v·dt + ½a·dt²`），过零子步精化。
- 替代解：**完全不用积分**——直接用 §2 的分段闭式解逐毫秒取样，`e_fric` 由能量恒等式反推（`½mv0² − KE − PE`）。
- 两者都 47/47（基线 18/47），说明验收器约束的是结果与行为，不绑定某一种算法。

## 5. 参考解实测数字

| 阶段 | 结果 |
|---|---|
| 故障基线（原型 v0.3） | **18/47**，rc=1（29 FAIL） |
| 参考解 `solution.patch` | **47/47**，rc=0 |
| 负例 `negative.py` | **5/5 被判不通过**（详见 `checks/out/negative.txt`） |
| 替代解 `alt_solution.patch` | **47/47**，rc=0 |
