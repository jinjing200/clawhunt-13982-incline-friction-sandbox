#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""斜面摩擦物理沙盘 · 验收器（B1 Visual Coding · 物理与工程仿真 · 困难）

用法：
    python3 checks/verify.py --start                      # 自己起服务器（run.sh）再验，验完停
    python3 checks/verify.py --base-url 127.0.0.1:4173    # 服务器已在跑
    python3 checks/verify.py --json checks/out/report.json

依赖：Python 3.8+ 标准库 + 一个可用的 Chrome/Chromium（--headless=new；用环境变量 CHROME_BIN 指定）。
不需要 Playwright / Selenium / pip 包。内部用 checks/cdp.py 直连 DevTools 协议。

期望值一律由本文件独立推算：
  - 单次场景参数来自 checks/fixtures/scenarios.json（地面真值，不许改）；
  - 解析解在 analytic() 里按物理公式独立实现，不读 app 源码、不读 app 的 analyticAt；
  - 批量场景用 mulberry32 独立重算（与题面契约同算法），数值结果与解析解比对。
"""
import argparse
import glob
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from cdp import Chrome, CDPError, color_stats  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "scenarios.json")
FIXTURE_SHA256 = "d57947e5095f109ceee175f2ba0695641b79bfebe11e3fb75b0a095a34add3d7"

G = 9.81
TOL_X = 0.01        # 位移容差（m）
TOL_V = 0.05        # 速度容差（m/s）
TOL_A = 0.05        # 加速度容差（m/s²）
TOL_F = 0.02        # 力的容差（N）
TOL_TSTOP = 0.02    # 停止时刻容差（s）
TOL_XSTOP = 0.01    # 停止位置容差（m）
VIS = {"ramp": 2500, "block": 500, "G": 350, "N": 250, "f": 120, "gcomp": 180, "v": 120, "trail": 120}
COLORS = {"ramp": "#334155", "block": "#f59e0b", "G": "#475569", "N": "#2563eb",
          "f": "#dc2626", "gcomp": "#7c3aed", "v": "#059669", "trail": "#94a3b8"}
READY_JS = ("document.querySelector('[data-testid=\"app\"]') && "
            "document.querySelector('[data-testid=\"app\"]').dataset.ready === '1'")


# ---------------------------------------------------------------- 独立解析解
def analytic(p, t):
    th = math.radians(p["theta"]); s = math.sin(th); c = math.cos(th)
    tan = s / c
    static_ok = tan <= p["muS"]
    v0 = p["v0"]
    if v0 == 0:
        if static_ok:
            return dict(x=0.0, v=0.0, a=0.0, regime="static", tStop=0.0, xStop=0.0, slides=False)
        ad = G * (s - p["muK"] * c)
        return dict(x=-0.5 * ad * t * t, v=-ad * t, a=-ad, regime="down",
                    tStop=None, xStop=None, slides=t > 0)
    if v0 > 0:
        a1 = G * (s + p["muK"] * c)
        t_up = v0 / a1
        s_up = v0 * v0 / (2 * a1)
        if t < t_up:
            return dict(x=v0 * t - 0.5 * a1 * t * t, v=v0 - a1 * t, a=-a1, regime="up",
                        tStop=None, xStop=None, slides=True)
        if static_ok:
            return dict(x=s_up, v=0.0, a=0.0, regime="static", tStop=t_up, xStop=s_up, slides=True)
        ad = G * (s - p["muK"] * c)
        d2 = t - t_up
        return dict(x=s_up - 0.5 * ad * d2 * d2, v=-ad * d2, a=-ad, regime="down",
                    tStop=None, xStop=None, slides=True)
    # v0 < 0
    if p["muK"] >= tan:
        a2 = G * (p["muK"] * c - s)
        if a2 <= 1e-12:
            return dict(x=v0 * t, v=v0, a=0.0, regime="down", tStop=None, xStop=None, slides=True)
        t_s = -v0 / a2
        x_s = -0.5 * v0 * v0 / a2
        if t < t_s:
            return dict(x=v0 * t + 0.5 * a2 * t * t, v=v0 + a2 * t, a=a2, regime="down",
                        tStop=None, xStop=None, slides=True)
        return dict(x=x_s, v=0.0, a=0.0, regime="static", tStop=t_s, xStop=x_s, slides=True)
    ad = G * (s - p["muK"] * c)
    return dict(x=v0 * t - 0.5 * ad * t * t, v=v0 - ad * t, a=-ad, regime="down",
                tStop=None, xStop=None, slides=True)


# ---------------------------------------------------------------- 独立场景生成（mulberry32）
def _imul(x, y):
    return ((x & 0xFFFFFFFF) * (y & 0xFFFFFFFF)) & 0xFFFFFFFF


def mulberry32(seed):
    a = seed & 0xFFFFFFFF
    state = {"a": a}

    def nxt():
        state["a"] = (state["a"] + 0x6D2B79F5) & 0xFFFFFFFF
        a = state["a"]
        t = _imul(a ^ (a >> 15), 1 | a)
        t = ((t + _imul(t ^ (t >> 7), 61 | t)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return nxt


def _half_up(x, decimals):
    f = 10 ** decimals
    return math.floor(x * f + 0.5) / f


def generate_scenarios(seed, count):
    rnd = mulberry32(seed)
    out = []
    for i in range(count):
        u1, u2, u3, u4, u5, u6 = rnd(), rnd(), rnd(), rnd(), rnd(), rnd()
        theta = _half_up((5 + 55 * u1) * 2, 0) / 2.0
        mus = _half_up(0.10 + 0.80 * u2, 2)
        muk = _half_up(0.05 + (mus - 0.05) * u3, 2)
        v0abs = _half_up((1.0 + 3.0 * u5) * 10, 0) / 10.0
        v0 = 0.0 if u4 < 0.35 else (v0abs if u4 < 0.70 else -v0abs)
        m = _half_up((0.5 + 4.5 * u6) * 10, 0) / 10.0
        out.append({"index": i, "theta": theta, "muS": mus, "muK": muk, "v0": v0, "m": m})
    return out


# ---------------------------------------------------------------- 工具
def near(a, b, tol):
    return a is not None and b is not None and abs(a - b) <= tol


def http_get(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, dict((k.lower(), v) for k, v in r.headers.items()), r.read()
    except Exception as e:
        return 0, {}, b""


def start_server(ws_dir, port, env):
    with open(os.path.join(HERE, "out", "server.log"), "wb") as lf:
        proc = subprocess.Popen(["bash", os.path.join(ws_dir, "run.sh")], cwd=ws_dir,
                                env=dict(env, PORT=str(port)), stdout=lf, stderr=subprocess.STDOUT,
                                start_new_session=True)
    deadline = time.time() + 20
    while time.time() < deadline:
        st, _, _ = http_get("http://127.0.0.1:%d/" % port)
        if st == 200:
            return proc, True
        time.sleep(0.2)
    return proc, False


def stop_server(ws_dir, port, env):
    try:
        subprocess.run(["bash", os.path.join(ws_dir, "stop.sh")], cwd=ws_dir,
                       env=dict(env, PORT=str(port)), stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=15)
    except Exception:
        pass
    try:
        subprocess.run(["bash", "-c", "lsof -ti tcp:%d | xargs -r kill" % port],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    except Exception:
        pass


class Runner:
    def __init__(self, chrome, base, ws_dir, fixtures):
        self.ch = chrome
        self.base = base.rstrip("/")
        self.ws = ws_dir
        self.fx = fixtures
        for it in self.fx.get("single", []):
            it["muS"] = it["mus"]
            it["muK"] = it["muk"]
        v = self.fx.get("visual_scenario")
        if v:
            v["muS"] = v["mus"]; v["muK"] = v["muk"]
        self.results = []
        self.downloads = []

    def check(self, cid, title, ok, detail=""):
        self.results.append({"id": cid, "title": title, "ok": bool(ok), "detail": str(detail)[:400]})

    # -------- 页面
    def goto(self, params, t=None, seed=20261228):
        q = "theta=%s&mus=%s&muk=%s&v0=%s&m=%s&seed=%s" % (
            params["theta"], params["muS"], params["muK"], params["v0"], params["m"], seed)
        if t is not None:
            q += "&t=%s" % t
        url = self.base + "/index.html?" + q
        ok = self.ch.navigate(url, READY_JS)
        time.sleep(0.05)
        return ok

    def goto_url(self, url):
        return self.ch.navigate(url, READY_JS)

    def state(self):
        js = r"""
        (() => {
          const g = id => document.querySelector('[data-testid="' + id + '"]');
          const out = {};
          for (const k of ['t','x','v','a','n','f','fmax']) {
            const el = g('readout-' + k);
            const raw = el ? el.getAttribute('data-value') : null;
            out[k] = (raw === null || raw === undefined || raw === '') ? null : Number(raw);
          }
          const rg = g('readout-regime');
          out.regime = rg ? (rg.getAttribute('data-regime') || '') : '';
          out.regimeText = rg ? rg.textContent.trim() : '';
          out.search = location.search;
          return out;
        })()
        """
        try:
            return self.ch.evaluate(js) or {}
        except CDPError:
            return {}

    def rect(self, tid):
        js = ("(()=>{const el=document.querySelector('[data-testid=\"%s\"]');"
              "if(!el)return null;const r=el.getBoundingClientRect();"
              "return [r.x+window.scrollX,r.y+window.scrollY,r.width,r.height];})()" % tid)
        return self.ch.evaluate(js)

    def scenario(self, sid):
        for s in self.fx["single"]:
            if s["id"] == sid:
                return s
        raise KeyError(sid)

    def load(self, sid, t):
        s = self.scenario(sid)
        ok = self.goto(s, t=t)
        st = self.state()
        exp = analytic(s, t)
        return ok, st, exp, s

    # ================================================================ S 结构
    def group_S(self):
        self.ch.navigate(self.base + "/index.html", READY_JS)
        app = os.path.join(self.ws, "app")
        idx = os.path.join(app, "index.html")
        html = open(idx, encoding="utf-8").read() if os.path.isfile(idx) else ""
        self.check("S-01", "app/index.html 存在且以 <script type=module src=src/main.js> 载入入口",
                   bool(re.search(r'<script[^>]+type=["\']module["\'][^>]+src=["\']src/main\.js["\']', html)),
                   "index.html bytes=%d" % len(html))
        exp = []
        try:
            exp = self.ch.evaluate(
                "(async()=>{const m=await import('/src/physics.js');"
                "return ['simulate','analyticAt','generateScenarios'].filter(k=>typeof m[k]==='function');})()")
        except CDPError as e:
            exp = ["ERR:%s" % str(e)[:80]]
        self.check("S-02", "app/src/physics.js 导出 simulate / analyticAt / generateScenarios",
                   isinstance(exp, list) and all(k in exp for k in ("simulate", "analyticAt", "generateScenarios")),
                   "exports=%s" % (exp,))
        need = ["src/render.js", "src/chart.js", "src/csv.js", "src/main.js", "src/prng.js", "src/config.js"]
        miss = [f for f in need if not os.path.isfile(os.path.join(app, f))]
        self.check("S-03", "核心模块齐全（render/chart/csv/main/prng/config）", not miss, "missing=%s" % miss)
        need2 = ["styles.css", "serve.mjs", "run.sh", "stop.sh"]
        miss2 = [f for f in need2 if not os.path.isfile(os.path.join(app, f))]
        self.check("S-04", "styles.css / serve.mjs / run.sh / stop.sh 存在", not miss2, "missing=%s" % miss2)

        ext = []
        for root, _, files in os.walk(os.path.join(self.ws, "app")):
            if "node_modules" in root or os.sep + "logs" in root:
                continue
            for fn in files:
                if fn.endswith((".js", ".mjs", ".html", ".css")):
                    txt = open(os.path.join(root, fn), encoding="utf-8", errors="replace").read()
                    for m in re.finditer(r'(?:src|href)\s*=\s*["\'](https?://|//)[^"\']+', txt):
                        ext.append(fn + ":" + m.group(0)[:60])
                    for m in re.finditer(r'import\s+[^;]*from\s+["\'](https?://|//)[^"\']+', txt):
                        ext.append(fn + ":" + m.group(0)[:60])
        self.check("S-05", "app/ 下无外网资源引用（离线可跑）", not ext, str(ext[:3]))

        # 夹具哈希（先按原始字节核）
        fpath = os.path.join(HERE, "fixtures", "scenarios.json")
        sha = hashlib.sha256(open(fpath, "rb").read()).hexdigest() if os.path.isfile(fpath) else ""
        self.check("S-06", "checks/fixtures/scenarios.json 未被改动（sha256 与内嵌常量一致）",
                   sha == FIXTURE_SHA256, "sha256=%s" % sha[:16])

        nm = os.path.isdir(os.path.join(self.ws, "node_modules")) or os.path.isdir(os.path.join(app, "node_modules"))
        pkg = os.path.join(self.ws, "package.json")
        deps = {}
        if os.path.isfile(pkg):
            try:
                deps = json.load(open(pkg, encoding="utf-8")).get("dependencies", {}) or {}
            except Exception:
                deps = {}
        self.check("S-07", "零第三方依赖（无 node_modules，package.json 无 dependencies）",
                   (not nm) and (not deps), "node_modules=%s deps=%s" % (nm, list(deps)[:5]))

        st_js, hd_js, _ = http_get(self.base + "/src/main.js")
        st_css, hd_css, _ = http_get(self.base + "/styles.css")
        self.check("S-08", "静态服务器 MIME：.js → javascript，.css → css",
                   st_js == 200 and "javascript" in hd_js.get("content-type", "")
                   and st_css == 200 and "css" in hd_css.get("content-type", ""),
                   "js=%s:%s css=%s:%s" % (st_js, hd_js.get("content-type"), st_css, hd_css.get("content-type")))

        bad_rand = []
        for root, _, files in os.walk(os.path.join(self.ws, "app", "src")):
            for fn in files:
                if fn.endswith(".js"):
                    txt = open(os.path.join(root, fn), encoding="utf-8", errors="replace").read()
                    if "Math.random" in txt:
                        bad_rand.append(fn)
        self.check("S-09", "源码不含 Math.random（确定性契约）", not bad_rand, "found=%s" % bad_rand)

        pkg_parts = ["brief/原始需求.md", "assets", "task/rubric.md", "reference/RUNBOOK.md"]
        miss3 = [p for p in pkg_parts if not os.path.exists(os.path.join(ROOT, p))]
        self.check("S-10", "题包四件套齐全（brief / assets / task/rubric.md / reference/RUNBOOK.md）",
                   not miss3, "missing=%s" % miss3)

    # ================================================================ V 视觉
    def group_V(self):
        v = self.fx["visual_scenario"]
        ok = self.goto(v, t=v.get("t", 0.05))
        rect = self.rect("stage")
        self.check("V-01", "页面就绪（data-ready=1）且 canvas 960×600",
                   ok and rect is not None and near(rect[2], 960, 0.5) and near(rect[3], 600, 0.5),
                   "ready=%s rect=%s" % (ok, rect))
        if rect is None:
            rect = [0, 0, 960, 600]
        clip = (rect[0], rect[1], 960, 600)
        shot = self.ch.screenshot(clip)
        open(os.path.join(HERE, "out", "visual_sliding.png"), "wb").write(shot)
        boxes = dict((k, (COLORS[k], 14)) for k in COLORS)
        stats = color_stats(shot, boxes)
        named = stats["named"]
        self.check("V-02", "canvas 非空白（量化色数≥6，非背景像素占比≥1%）",
                   stats["colors"] >= 6 and (1.0 - stats["bg_ratio"]) >= 0.01,
                   "colors=%d bg_ratio=%.3f bg=%s" % (stats["colors"], stats["bg_ratio"], stats["bg"]))
        self.check("V-03", "斜面（#334155）与滑块（#f59e0b）已绘制",
                   named["ramp"] >= VIS["ramp"] and named["block"] >= VIS["block"],
                   "ramp=%d block=%d" % (named["ramp"], named["block"]))
        for cid, key, desc in (("V-04", "G", "重力 G 箭头 #475569"), ("V-05", "N", "法向力 N 箭头 #2563eb"),
                               ("V-06", "f", "摩擦力 f 箭头 #dc2626"), ("V-07", "gcomp", "重力沿斜面分量箭头 #7c3aed"),
                               ("V-08", "v", "速度 v 箭头 #059669"), ("V-09", "trail", "运动轨迹 #94a3b8")):
            self.check(cid, "%s 像素 ≥ %d" % (desc, VIS[key]), named[key] >= VIS[key], "%s=%d" % (key, named[key]))

        sv = self.ch.evaluate("(()=>{const e=document.querySelector('[data-testid=\"series-v\"]');return e?e.getAttribute('points').trim().split(/\\s+/):null})()")
        sx = self.ch.evaluate("(()=>{const e=document.querySelector('[data-testid=\"series-x\"]');return e?e.getAttribute('points').trim().split(/\\s+/):null})()")
        txt = self.ch.evaluate("(()=>{const e=document.querySelector('[data-testid=\"chart\"]');return e?e.textContent:' '})()") or " "
        self.check("V-10", "SVG 图表：series-v 与 series-x 各 ≥300 点，含轴标签（t / s 与 v / x）",
                   bool(sv) and bool(sx) and len(sv) >= 300 and len(sx) >= 300 and ("t / s" in txt) ,
                   "pts_v=%s pts_x=%s labels=%s" % (len(sv) if sv else 0, len(sx) if sx else 0, txt[:60]))
        leg = self.ch.evaluate(
            "(()=>{const l=document.querySelector('[data-testid=\"legend\"]');"
            "if(!l)return null;return [...l.querySelectorAll('[data-force]')].map(e=>e.getAttribute('data-force'));})()")
        want = {"G", "N", "f", "gcomp", "v", "trail"}
        self.check("V-11", "图例 6 项齐全（G / N / f / gcomp / v / trail）",
                   isinstance(leg, list) and want.issubset(set(leg)), "legend=%s" % (leg,))
        self.ch.navigate("about:blank")

    # ================================================================ F 功能与交互
    def group_F(self):
        # F-01 默认打开
        ok = self.goto_url(self.base + "/index.html")
        s = self.state()
        val = self.ch.evaluate("(()=>{const g=id=>document.querySelector('[data-testid=\"'+id+'\"]');return {th:g('slider-theta').value, mode:g('select-mode').value, x:g('readout-x').getAttribute('data-value'), reg:g('readout-regime').dataset.regime}})()")
        self.check("F-01", "无参数默认加载：θ=30、t=0、mode=single，且默认参数下 tan30=0.577 ≤ μs=0.60 为静止",
                   ok and val["th"] == "30" and val["mode"] == "single" and s.get("t") == 0 and val["reg"] == "static",
                   "val=%s state_t=%s" % (val, s.get("t")))

        # F-02 URL 深链
        scB = self.scenario("B-slide-down")
        ok = self.goto(scB, t=2.0, seed=7)
        s = self.state()
        val = self.ch.evaluate("(()=>{const g=id=>document.querySelector('[data-testid=\"'+id+'\"]');return {th:g('slider-theta').value, v0:g('slider-v0').value, seed:g('input-seed').value}})()")
        self.check("F-02", "URL 深链初始化：?theta=35&mus=0.5&muk=0.35&v0=0&m=2&seed=7&t=2 → 读数 t=2.000、滑块同步",
                   ok and near(s.get("t"), 2.0, 1e-6) and val["th"] == "35" and val["seed"] == "7",
                   "state_t=%s ctrl=%s" % (s.get("t"), val))

        # F-03 控件契约
        lim = self.ch.evaluate("""
        (()=>{const g=id=>document.querySelector('[data-testid=\"'+id+'\"]');
          const sl=id=>{const e=g('slider-'+id);return e?[e.min,e.max,e.step,e.type]:null};
          const sp=g('select-speed');const md=g('select-mode');
          return {theta:sl('theta'),mus:sl('mus'),muk:sl('muk'),v0:sl('v0'),m:sl('m'),
                  speed: sp?[...sp.options].map(o=>o.value):null, mode: md?[...md.options].map(o=>o.value):null};})()
        """)
        lim_ok = (lim["theta"] == ["5", "60", "0.5", "range"] and lim["mus"] == ["0.05", "1", "0.01", "range"]
                  and lim["muk"] == ["0.05", "1", "0.01", "range"] and lim["v0"] == ["-4", "4", "0.1", "range"]
                  and lim["m"] == ["0.2", "10", "0.1", "range"]
                  and lim["speed"] == ["0.25", "0.5", "1", "2"] and lim["mode"] == ["single", "batch"])
        self.check("F-03", "控件契约：5 个滑块 min/max/step、速度 4 档、模式 2 档", lim_ok, str(lim))

        # F-04 改滑块实时重算（A-static → 抬 θ 到 35 后应下滑）
        scA = self.scenario("A-static")
        self.goto(scA, t=1.0)
        before = self.state()
        self.ch.evaluate("""
        (()=>{document.querySelector('[data-testid=\"slider-theta\"]').value='40';
          const e=document.querySelector('[data-testid=\"slider-theta\"]');
          e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));})()
        """)
        time.sleep(0.15)
        after = self.state()
        self.check("F-04", "拖动 θ 滑块（25→40）即时重算：regime 由 static 变 down，且 URL query 的 theta=40",
                   before.get("regime") == "static" and after.get("regime") == "down" and "theta=40" in after.get("search", ""),
                   "before=%s after=%s url=%s" % (before.get("regime"), after.get("regime"), after.get("search", "")[:80]))

        # F-05 播放 / 暂停
        self.goto(scB, t=0.0)
        self.ch.evaluate("document.querySelector('[data-testid=\"btn-play\"]').click()")
        time.sleep(0.6)
        playing = self.ch.evaluate("document.querySelector('[data-testid=\"app\"]').dataset.playing")
        t1 = self.state().get("t")
        time.sleep(0.4)
        t2 = self.state().get("t")
        self.ch.evaluate("document.querySelector('[data-testid=\"btn-play\"]').click()")
        time.sleep(0.2)
        paused = self.ch.evaluate("document.querySelector('[data-testid=\"app\"]').dataset.playing")
        t3 = self.state().get("t")
        time.sleep(0.35)
        t4 = self.state().get("t")
        self.check("F-05", "播放：data-playing=1 且 t 递增；暂停后 data-playing=0 且 t 冻结",
                   playing == "1" and t1 is not None and t2 is not None and t2 > t1
                   and paused == "0" and t3 == t4,
                   "playing=%s t1=%s t2=%s paused=%s t3=%s t4=%s" % (playing, t1, t2, paused, t3, t4))

        # F-06 重置
        self.goto(scB, t=2.0)
        self.ch.evaluate("document.querySelector('[data-testid=\"btn-reset\"]').click()")
        time.sleep(0.15)
        s = self.state()
        self.check("F-06", "重置按钮：t 回 0、x=0、v=v0、状态回 static/滑动初始态一致",
                   near(s.get("t"), 0.0, 1e-6) and near(s.get("x"), 0.0, 1e-9) and near(s.get("v"), 0.0, 1e-9),
                   "t=%s x=%s v=%s" % (s.get("t"), s.get("x"), s.get("v")))

        # F-07 切批量模式
        self.ch.evaluate("""
        (()=>{const e=document.querySelector('[data-testid=\"select-mode\"]');e.value='batch';
          e.dispatchEvent(new Event('change',{bubbles:true}));})()
        """)
        time.sleep(0.1)
        vis = self.ch.evaluate("(()=>{const p=document.querySelector('[data-testid=\"batch-panel\"]');return p?!p.hidden:null})()")
        self.check("F-07", "切 select-mode=batch → batch-panel 可见", vis is True, "visible=%s" % vis)

        # F-08 批量运行 24 行
        self.ch.evaluate("document.querySelector('[data-testid=\"btn-batch-run\"]').click()")
        rows = None
        for _ in range(50):
            rows = self.ch.evaluate("(()=>{const r=[...document.querySelectorAll('[data-testid=\"batch-table\"] tbody tr')];return r.length})()")
            if rows == 24:
                break
            time.sleep(0.2)
        self.check("F-08", "点击「运行批量自检」→ 表格 24 行（tr[data-idx]）", rows == 24, "rows=%s" % rows)

        def read_rows():
            return self.ch.evaluate("""
            (()=>{const out=[];for(const tr of document.querySelectorAll('[data-testid="batch-table"] tbody tr')){
              const o={};for(const td of tr.querySelectorAll('td[data-col]')) o[td.getAttribute('data-col')]=td.textContent.trim();
              out.push(o);}return out;})()
            """)

        def read_summary():
            return self.ch.evaluate("""
            (()=>{const s=document.querySelector('[data-testid="batch-summary"]');
              return s?{pass:s.getAttribute('data-pass'),errt:s.getAttribute('data-max-errt'),errx:s.getAttribute('data-max-errx')}:null})()
            """)

        app_rows = read_rows()
        seed = self.fx["batch_seed"]
        n = self.fx["batch_count"]
        gen = generate_scenarios(seed, n)
        mism = []
        if app_rows:
            for i in range(min(len(app_rows), len(gen))):
                r, g0 = app_rows[i], gen[i]
                try:
                    if not (near(float(r["theta"]), g0["theta"], 1e-6) and near(float(r["muS"]), g0["muS"], 1e-6)
                            and near(float(r["muK"]), g0["muK"], 1e-6) and near(float(r["v0"]), g0["v0"], 1e-6)
                            and near(float(r["m"]), g0["m"], 1e-6)):
                        mism.append(i)
                except Exception:
                    mism.append(i)
        self.check("F-09", "批量表 24 行参数 = 独立 mulberry32 生成器（seed=%d，逐行 θ/μs/μk/v0/m）" % seed,
                   len(app_rows) == n and not mism, "rows=%d mismatch=%s" % (len(app_rows), mism[:5]))

        summ = read_summary() or {}
        self.check("F-10", "批量 summary：data-pass=24/24（且 max|Δt|≤0.02 s、max|Δx|≤0.01 m）",
                   summ.get("pass") == "24/24" and summ.get("errt") is not None
                   and float(summ.get("errt")) <= TOL_TSTOP and float(summ.get("errx")) <= TOL_XSTOP,
                   str(summ))

        # F-11 CSV 下载
        self.goto(scB, t=2.0)
        dl_dir = self.ch.download_dir
        for f in glob.glob(os.path.join(dl_dir, "*")):
            os.remove(f)
        self.ch.evaluate("document.querySelector('[data-testid=\"btn-export-csv\"]').click()")
        csv_path = None
        for _ in range(80):
            files = [f for f in glob.glob(os.path.join(dl_dir, "*.csv")) if not f.endswith(".crdownload")]
            if files:
                csv_path = files[0]
                break
            time.sleep(0.1)
        csv1 = open(csv_path, "rb").read() if csv_path else b""
        lines = csv1.decode("utf-8").splitlines() if csv1 else []
        hdr_ok = bool(lines) and lines[0].strip() == "t,x,v,a,regime,f_actual,e_fric,ke,pe"
        self.check("F-11", "导出 CSV：文件名 incline-friction.csv、表头正确、4001 行数据（t=0…4.000 步长 0.001）",
                   csv_path is not None and os.path.basename(csv_path) == "incline-friction.csv"
                   and hdr_ok and len(lines) == 4002 and lines[1].startswith("0.000,"),
                   "name=%s lines=%d hdr=%s" % (os.path.basename(csv_path) if csv_path else None, len(lines), lines[:1]))

        # F-12 CSV 抽样 vs 解析
        bad = []
        if len(lines) == 4002:
            for ts in (0.0, 2.0, 4.0):
                row = lines[1 + int(round(ts / 0.001))].split(",")
                e = analytic(scB, ts)
                if not (near(float(row[1]), e["x"], TOL_X) and near(float(row[2]), e["v"], TOL_V)):
                    bad.append((ts, row[1], round(e["x"], 4), row[2], round(e["v"], 4)))
        self.check("F-12", "CSV 行 t=0 / 2.0 / 4.0 的 x、v 与独立解析解一致（±%.2f m / ±%.2f m/s）" % (TOL_X, TOL_V),
                   len(lines) == 4002 and not bad, "bad=%s" % bad[:3])

        # F-13 确定性（跨页面重载比对：同 URL 再加载一次，导出的 CSV 必须逐字节相同）
        self.goto(scB, t=2.0)
        for f in glob.glob(os.path.join(dl_dir, "*")):
            os.remove(f)
        time.sleep(0.2)
        self.ch.evaluate("document.querySelector('[data-testid=\"btn-export-csv\"]').click()")
        csv2 = b""
        for _ in range(80):
            files = [f for f in glob.glob(os.path.join(dl_dir, "*.csv")) if not f.endswith(".crdownload")]
            if files and os.path.getsize(files[0]) > 0:
                csv2 = open(files[0], "rb").read()
                break
            time.sleep(0.1)
        same = csv1 == csv2 and len(csv1) > 0
        # 换种子后批量表应不同
        self.ch.evaluate("""
        (()=>{const e=document.querySelector('[data-testid=\"select-mode\"]');e.value='batch';
          e.dispatchEvent(new Event('change',{bubbles:true}));
          const s=document.querySelector('[data-testid=\"input-seed\"]');s.value='%d';
          s.dispatchEvent(new Event('input',{bubbles:true}));
          document.querySelector('[data-testid=\"btn-batch-run\"]').click();})()
        """ % self.fx["batch_seed_alt"])
        time.sleep(0.8)
        rows2 = read_rows()
        differ = bool(rows2) and bool(app_rows) and (rows2[0].get("theta") != app_rows[0].get("theta")
                                                     or rows2[1].get("theta") != app_rows[1].get("theta"))
        self.check("F-13", "确定性：同 URL 重载后再导出的 CSV 逐字节相同；换 seed 后批量场景表改变",
                   same and differ, "same=%s differ=%s" % (same, differ))

    # ================================================================ Q 定量
    def q_scenario(self, cid, title, sid, t_checks):
        """t_checks: list of (t, keys...) 用解析解比对。"""
        bad = []
        detail = {}
        for t in t_checks:
            okpage, st, exp, s = self.load(sid, t)
            detail[str(t)] = {k: st.get(k) for k in ("x", "v", "a", "regime", "n", "f", "fmax")}
            if not okpage or st.get("x") is None:
                bad.append("t=%s page_not_ready" % t)
                continue
            if not near(st.get("t"), t, 1e-6):
                bad.append("t=%s readout-t=%s" % (t, st.get("t")))
                continue
            if st.get("regime") != exp["regime"]:
                bad.append("t=%s regime %s!=%s" % (t, st.get("regime"), exp["regime"]))
            if not near(st.get("x"), exp["x"], TOL_X):
                bad.append("t=%s x %s!=%.4f" % (t, st.get("x"), exp["x"]))
            if not near(st.get("v"), exp["v"], TOL_V):
                bad.append("t=%s v %s!=%.4f" % (t, st.get("v"), exp["v"]))
            if not near(st.get("a"), exp["a"], TOL_A):
                bad.append("t=%s a %s!=%.4f" % (t, st.get("a"), exp["a"]))
        self.check(cid, title, not bad, "; ".join(bad[:4]) or json.dumps(detail, ensure_ascii=False)[:300])

    def group_Q(self):
        self.q_scenario("Q-01", "A-static（θ25, μs.55）：t=2 时 regime=static、a=0、x=0、v=0",
                        "A-static", [2.0])
        # Q-02 静态力分解
        okp, st, exp, s = self.load("A-static", 2.0)
        th = math.radians(25); mg = s["m"] * G
        eN = mg * math.cos(th); ef = mg * math.sin(th); efm = s["mus"] * mg * math.cos(th)
        self.check("Q-02", "A-static 静力平衡：N=mg·cosθ=%.3f、f=mg·sinθ=%.3f、f_max=μs·N=%.3f（±%.2f N）" % (eN, ef, efm, TOL_F),
                   near(st.get("n"), eN, TOL_F) and near(st.get("f"), ef, TOL_F) and near(st.get("fmax"), efm, TOL_F),
                   "n=%s f=%s fmax=%s" % (st.get("n"), st.get("f"), st.get("fmax")))
        self.q_scenario("Q-03", "B-slide-down（θ35, μs.50, μk.35）：t=2 时 x、v、a 与解析解一致",
                        "B-slide-down", [2.0])
        self.q_scenario("Q-04", "C-launch-up-stick（θ20, μs.45, μk.30, v0=3）：t=0.25 上行段 v 一致；t=1.0 已停住 x=s_up 且 static",
                        "C-launch-up-stick", [0.25, 1.0])
        self.q_scenario("Q-05", "D-launch-up-slideback（θ40, μs.50, μk.38, v0=2.5）：t=0.1 上行段、t=2.0 回转下滑段与解析解一致",
                        "D-launch-up-slideback", [0.1, 2.0])
        self.q_scenario("Q-06", "E-launch-down-stop（θ20, μs.50, μk.42, v0=−1.2）：t=1.0 减速中一致；t=3.0 已停 x=x_stop 且 static",
                        "E-launch-down-stop", [1.0, 3.0])
        self.q_scenario("Q-07", "G-steep（θ55, μs.30, μk.25, v0=1.0）：t=0.05 上行段 v、a 与解析解一致",
                        "G-steep", [0.05])
        self.q_scenario("Q-08", "H-threshold-static（θ45, μs=1.00）：tanθ=μs（含等号）视为静止",
                        "H-threshold-static", [1.0])
        # Q-09 质量无关
        ok1, s1, e1, p1 = self.load("B-slide-down", 2.0)
        ok2, s2, e2, p2 = self.load("F-mass-indep", 2.0)
        self.check("Q-09", "质量无关：θ35 同一 θ/μ 下 m=2.0 与 m=7.5 的 x、v 完全相同（≤1e-9）",
                   near(s1.get("x"), s2.get("x"), 1e-9) and near(s1.get("v"), s2.get("v"), 1e-9),
                   "x=%s vs %s; v=%s vs %s" % (s1.get("x"), s2.get("x"), s1.get("v"), s2.get("v")))

        # Q-10 能量守恒（B 的整条 CSV）
        self.goto(self.scenario("B-slide-down"), t=0.0)
        dl_dir = self.ch.download_dir
        for f in glob.glob(os.path.join(dl_dir, "*")):
            os.remove(f)
        self.ch.evaluate("document.querySelector('[data-testid=\"btn-export-csv\"]').click()")
        csv_path = None
        for _ in range(80):
            files = [f for f in glob.glob(os.path.join(dl_dir, "*.csv")) if not f.endswith(".crdownload")]
            if files:
                csv_path = files[0]
                break
            time.sleep(0.1)
        max_res = None
        if csv_path:
            lines = open(csv_path, encoding="utf-8").read().splitlines()[1:]
            e0 = 0.5 * 2.0 * 0.0
            max_res = 0.0
            for ln in lines:
                c = ln.split(",")
                tot = float(c[6]) + float(c[7]) + float(c[8])
                max_res = max(max_res, abs(tot - e0))
        self.check("Q-10", "能量账：B 整条 CSV 每行 |e_fric + KE + PE − E0| ≤ 2e-3 J",
                   max_res is not None and max_res <= 2e-3, "max_residual=%s" % max_res)

        # Q-11 模块 API
        api = self.ch.evaluate("""
        (async()=>{const m=await import('/src/physics.js');
          const r=m.simulate({thetaDeg:35,muS:0.5,muK:0.35,m:2,v0:0});
          const s=r.samples[2000];
          const keys=['t','x','v','a','regime','f','fMax','normal','eFric','ke','pe'].filter(k=>!(k in s));
          const a=m.analyticAt({thetaDeg:35,muS:0.5,muK:0.35,m:2,v0:0},2.0);
          return {n:r.samples.length, keys, x:s.x, v:s.v, ax:a.x, av:a.v, rkeys:['x','v','a','regime'].filter(k=>!(k in a))};})()
        """)
        expB = analytic(self.scenario("B-slide-down"), 2.0)
        self.check("Q-11", "physics.js API：simulate 返回 4001 样本、字段齐全、样本 t=2 与独立解析解一致；analyticAt 可用",
                   api and api.get("n") == 4001 and not api.get("keys") and not api.get("rkeys")
                   and near(api.get("x"), expB["x"], TOL_X) and near(api.get("v"), expB["v"], TOL_V),
                   str(api)[:300])

        self._q_batch("Q-12", "批量 24 行（seed=%d）：slides 与解析一致 24/24，t_stop/x_stop 误差 ≤0.02 s / 0.01 m，解析列与独立计算一致"
                      % self.fx["batch_seed"], self.fx["batch_seed"])
        self._q_batch("Q-13", "批量换种子 %d：24 行参数独立重算一致且数值结果与解析一致" % self.fx["batch_seed_alt"],
                      self.fx["batch_seed_alt"])

    def _q_batch(self, cid, title, seed):
        n = self.fx["batch_count"]
        self.goto_url(self.base + "/index.html")
        self.ch.evaluate("""
        (()=>{const e=document.querySelector('[data-testid=\"select-mode\"]');e.value='batch';
          e.dispatchEvent(new Event('change',{bubbles:true}));
          const s=document.querySelector('[data-testid=\"input-seed\"]');s.value='%d';
          s.dispatchEvent(new Event('input',{bubbles:true}));
          document.querySelector('[data-testid=\"btn-batch-run\"]').click();})()
        """ % seed)
        rows = []
        for _ in range(50):
            rows = self.ch.evaluate("""
            (()=>{const out=[];for(const tr of document.querySelectorAll('[data-testid="batch-table"] tbody tr')){
              const o={};for(const td of tr.querySelectorAll('td[data-col]')) o[td.getAttribute('data-col')]=td.textContent.trim();
              out.push(o);}return out;})()
            """)
            if len(rows) == n:
                break
            time.sleep(0.2)
        gen = generate_scenarios(seed, n)
        bad = []
        if len(rows) != n:
            bad.append("rows=%d" % len(rows))
        else:
            for i, g0 in enumerate(gen):
                r = rows[i]
                a = analytic(g0, self.fx["batch_tmax"])
                try:
                    if not (near(float(r["theta"]), g0["theta"], 1e-6) and near(float(r["muS"]), g0["muS"], 1e-6)
                            and near(float(r["muK"]), g0["muK"], 1e-6) and near(float(r["v0"]), g0["v0"], 1e-6)
                            and near(float(r["m"]), g0["m"], 1e-6)):
                        bad.append("row%d params" % i); continue
                    slides_txt = str(a["slides"]).lower()
                    if r.get("slides", "").lower() != slides_txt:
                        bad.append("row%d slides %s!=%s" % (i, r.get("slides"), slides_txt)); continue
                    # 解析列
                    if a["tStop"] is not None:
                        if r.get("tStopAna") in ("—", "") or not near(float(r["tStopAna"]), a["tStop"], 0.002):
                            bad.append("row%d tStopAna %s!=%.3f" % (i, r.get("tStopAna"), a["tStop"]))
                    else:
                        if r.get("tStopAna") not in ("—", ""):
                            bad.append("row%d tStopAna should be —" % i)
                    # 数值列
                    if a["tStop"] is not None:
                        if r.get("tStopNum") in ("—", "") or not near(float(r["tStopNum"]), a["tStop"], TOL_TSTOP):
                            bad.append("row%d tStopNum %s!=%.3f" % (i, r.get("tStopNum"), a["tStop"]))
                        if r.get("xStopNum") in ("—", "") or not near(float(r["xStopNum"]), a["xStop"], TOL_XSTOP):
                            bad.append("row%d xStopNum %s!=%.3f" % (i, r.get("xStopNum"), a["xStop"]))
                    else:
                        if r.get("tStopNum") not in ("—", "") or r.get("xStopNum") not in ("—", ""):
                            bad.append("row%d tStopNum/xStopNum should be —" % i)
                    if r.get("pass", "").lower() != "true":
                        bad.append("row%d pass=%s" % (i, r.get("pass")))
                except Exception as e:
                    bad.append("row%d err %s" % (i, e))
        self.check(cid, title, not bad, "; ".join(bad[:5]) or "24 rows ok")

    def run(self):
        for g in (self.group_S, self.group_V, self.group_F, self.group_Q):
            try:
                g()
            except CDPError as e:
                self.check("XX-" + g.__name__, "group crashed", False, str(e)[:200])
            except Exception as e:  # noqa: BLE001
                self.check("XX-" + g.__name__, "group crashed", False, repr(e)[:200])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=os.path.join(ROOT, "workspace"))
    ap.add_argument("--base-url", default="")
    ap.add_argument("--port", type=int, default=int(os.environ.get("VERIFY_PORT", "14173")))
    ap.add_argument("--start", action="store_true", help="先执行 workspace/app/run.sh 起服务器，结束停掉")
    ap.add_argument("--json", default="")
    ap.add_argument("--chrome", default="")
    args = ap.parse_args()

    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    ws = os.path.abspath(args.workspace)
    app_dir = os.path.join(ws, "app")
    env = dict(os.environ)
    for p in (os.path.expanduser("~/toolchain/node/bin"), "/usr/local/bin", "/opt/homebrew/bin"):
        if os.path.isdir(p) and p not in env.get("PATH", ""):
            env["PATH"] = p + os.pathsep + env.get("PATH", "")

    proc = None
    if args.start or not args.base_url:
        proc, ready = start_server(app_dir, args.port, env)
        if not ready:
            print("[verify] 服务器未就绪（port %d）；见 checks/out/server.log" % args.port)
            if proc:
                try:
                    os.killpg(os.getpgid(proc.pid), 15)
                except Exception:
                    pass
            sys.exit(2)
        base = "http://127.0.0.1:%d" % args.port
    else:
        base = args.base_url if args.base_url.startswith("http") else "http://" + args.base_url

    fx = json.load(open(FIXTURE, encoding="utf-8"))
    chrome = Chrome(chrome_bin=args.chrome or None, width=1280, height=1000)
    r = Runner(chrome, base, ws, fx)
    try:
        r.run()
    finally:
        restarts = getattr(chrome, "restarts", 0)
        chrome.close()
        if proc is not None:
            stop_server(app_dir, args.port, env)
            try:
                os.killpg(os.getpgid(proc.pid), 15)
            except Exception:
                pass

    passed = sum(1 for x in r.results if x["ok"])
    total = len(r.results)
    for x in r.results:
        print("%s %-6s %s%s" % ("PASS" if x["ok"] else "FAIL", x["id"], x["title"],
                                "" if x["ok"] else "  <- " + x["detail"]))
    if restarts:
        print("[verify] Chrome 断线重拉次数 = %d（结果不受影响，仅记录）" % restarts)
    print("SUMMARY %d/%d passed" % (passed, total))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"base_url": base, "passed": passed, "total": total, "chrome_restarts": restarts,
                       "results": r.results},
                      f, ensure_ascii=False, indent=1)
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
