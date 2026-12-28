# 来源与授权说明（SOURCES.md）

1. **题目与全部场景数据为自建合成内容**：8 个单次地面真值场景（`checks/fixtures/scenarios.json`）、24 组批量场景（由 `mulberry32` 种子生成）、`assets/参考草图.svg` 的布局线框，均由本仓库作者编写/绘制，**不含任何真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容**。委托方「青岚物理课程组」为虚构机构，需求原文为本仓库作者撰写。
2. **代码**：`workspace/app/`（零依赖原生 ES Module + Canvas 2D + SVG 的网页作品，含初始原型与参考解 patch）、`checks/verify.py`、`checks/cdp.py`（纯标准库 DevTools 协议客户端）、`checks/negative.py`、`checks/run_acceptance.sh` 均为本仓库原创，随仓库以 MIT 许可发布，**授权覆盖 AI 模型训练与评测，允许改写与再分发加工**。
3. **运行依赖（均为开源或系统自带，未修改、未内嵌源码）**：
   | 依赖 | 版本（实测） | 许可证 | 用途 |
   |---|---|---|---|
   | Node.js | 22.11.0（18+ 即可） | MIT | `serve.mjs` 静态服务器（只用内置模块 `http/fs/path/url`） |
   | Python | 3.9.6（3.8+ 即可） | PSF | 跑 `checks/verify.py` / `checks/negative.py`（只用标准库） |
   | Google Chrome / Chromium | 159（任意带 `--headless=new` 的版本） | 闭源/BSD 系 | verify 截图与交互（经 DevTools 协议，不装 Playwright/Selenium） |
4. **素材来源**：无第三方图片、字体、音视频、数据集；页面全部视觉元素由 Canvas 2D / SVG 代码现场绘制，不引外部字体与图标。
5. **物理模型来源**：斜面上滑块的库仑摩擦模型是通用教科书内容（质点模型、N=mg·cosθ、f≤μs·N、f_k=μk·N、tanθ≤μs 自锁条件），公式在 `assets/力学模型.md` 中逐条写明，实现为本仓库原创。
6. **可追溯性**：全部文件在 `meta.json` / `meta-files.json` 中带字节数与 sha256；参考解与替代解各以 patch 形式留档。
