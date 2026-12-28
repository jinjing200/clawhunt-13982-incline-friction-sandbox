# 环境与复现说明（task/environment.md）

## 1. 运行环境（实测版本）

| 组件 | 版本（实测） | 用途 | 备注 |
|---|---|---|---|
| Node.js | 22.11.0 | 跑 `workspace/app/serve.mjs` 静态服务器 | 18+ 即可；**只用内置模块 `http/fs/path/url`，零 npm 依赖、不装包** |
| Python | 3.9.6 | 跑 `checks/verify.py`、`checks/negative.py` | 只用标准库（3.8+ 即可），见 `checks/requirements.txt` |
| 浏览器 | Google Chrome 159.0.8154.113 | verify 的截图 + 交互断言（`--headless=new`，走 DevTools 协议） | 任意带 `--headless=new` 的 Chrome/Chromium；`CHROME_BIN` 可指定路径。**不装 Playwright / Selenium** |
| Docker | **不需要** | — | — |
| 包管理器 | **不需要** | 无 `npm install`、无 `pip install` | `package.json` 不允许出现 dependencies |

系统：macOS 26.6 (darwin-arm64) 实测；Linux x86_64 同样适用（脚本只用 bash / python3 / 一个 Chrome）。

## 2. 安装（干净机器，无需 sudo）

```bash
# Node 22（或任意 18+）：官方 tar 包解压到私有目录即可
#   https://nodejs.org/dist/v22.11.0/
export PATH=<node>/bin:$PATH
node -v          # v22.11.0
python3 -V       # Python 3.9.6
# Chrome/Chromium：系统已装则无需动作；否则装任意 Chromium 后
export CHROME_BIN=<chromium 可执行文件路径>
```

`checks/cdp.py` 的 `find_chrome()` 查找顺序：`$CHROME_BIN` → 常见 macOS / Linux / Windows 路径 → `PATH` 里的 `chrome` / `chromium` / `google-chrome`。

**全程离线**：页面不引外网资源（无 CDN、无字体、无图标），`serve.mjs` 只监听本机回环地址；verify 只访问本地端口 + 本地 Chrome 的调试端口。

## 3. 启动与验收

```bash
cd workspace
bash app/run.sh                 # 起静态服务器（默认 4173，幂等；日志在 app/logs/server.log）
                                # PORT=4173 可覆盖；bash app/stop.sh 停

python3 ../checks/verify.py --start --workspace ../workspace      # 自动起停服务器，47 项检查
python3 ../checks/verify.py --start --workspace . --json out.json # 同一份结果落 JSON
python3 ../checks/verify.py --base-url 127.0.0.1:4173             # 服务器已在跑时直接验（--base-url 后面是不带 scheme 的 host:port）
```

一键全流程（四段：故障基线 / 参考解 / 负例 / 替代解）：

```bash
cd checks && bash run_acceptance.sh     # 产出全部写进 checks/out/
```

## 4. 端口与可覆盖参数

| 变量 / 参数 | 缺省 | 说明 |
|---|---|---|
| `PORT` | 4173 | `run.sh` / `serve.mjs` 的监听端口 |
| `--port` | 14173 | `verify.py` 自己起服务器时用的端口（与 4173 分开，避免和手起的服务器撞） |
| `--base-url` | 空 | 已有服务器时直接指过去（不带 scheme 的 `host:port`） |
| `--workspace` | `<repo>/workspace` | 要验的工程目录（含 `app/`） |
| `--json` | 空 | 把 47 项结果写成 JSON |
| `CHROME_BIN` | 自动查找 | Chrome/Chromium 可执行文件 |
| `PYTHON` | `python3` | `run_acceptance.sh` 用 |

## 5. 干净机器上的预期读数

| 阶段 | 命令 | 预期 |
|---|---|---|
| 故障基线（初始 workspace） | `python3 checks/verify.py --start --workspace workspace` | `SUMMARY 18/47 passed`，退出码 1（29 项 FAIL） |
| 参考解 | 打 `reference/solution.patch` 后同一条命令 | `SUMMARY 47/47 passed`，退出码 0 |
| 负例 | `python3 checks/negative.py --ref-dir checks/out/ref_workspace` | `NEGATIVE SUMMARY OK (5/5 负例被判不通过)`，退出码 0 |
| 替代解 | 打 `reference/alt_solution.patch` 后同一条命令 | `SUMMARY 47/47 passed`，退出码 0 |

耗时（同机实测，见 `checks/out/runtime-notes.md`）：`run_acceptance.sh` 全程约 2 分钟。

## 6. 常见坑

- **没设 `CHROME_BIN` 且系统多处装了浏览器**：`find_chrome()` 按固定顺序找，找不到会报 `找不到 Chrome/Chromium；请设环境变量 CHROME_BIN`，不会静默跳过视觉项。
- **端口被占**：`verify.py --start` 用 `--port` 起服务器，并在结束时按 pid 停掉；手起的 `run.sh` 用 `PORT`。两者分开就是为了不互相抢。
- **patch 打不上**：`run_acceptance.sh` 用 `patch -p1`，必须在 workspace 根目录打（`reference/solution.patch` 的路径是 `app/src/...`）。
- **`checks/out/` 里的中间产物**（`ref_workspace/`、`neg_*/`、`server.log`）由脚本现生成，已在 `.gitignore` 里，不入库。
- **无头 Chrome 偶发断线**：`checks/cdp.py` 在连接断开时自动重拉一次浏览器（stderr 会打印 `[cdp] Chrome 连接断开…重拉浏览器`），结果不受影响；本次实测重拉 0 次。
