#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""极简 Chrome DevTools Protocol 客户端（只用 Python 标准库）。

用途：checks/verify.py 需要「真的把页面渲染出来」并「真的点控件」——
  - 截图（Page.captureScreenshot + clip）→ 像素级视觉检查
  - 改滑块 / 点按钮 → 交互检查
  - 触发下载并读回 CSV 文件

不依赖 Playwright / Selenium / pip 包：自己做一个 WebSocket 客户端（RFC 6455 文本帧），
走 Chrome 的 --headless=new --remote-debugging-port=0。

Chrome 可执行文件查找顺序：
  $CHROME_BIN → 常见 macOS / Linux / Windows 路径 → PATH 里的 chrome / chromium / google-chrome
"""
import base64
import glob
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request


class CDPError(RuntimeError):
    pass


def find_chrome():
    cands = []
    if os.environ.get("CHROME_BIN"):
        cands.append(os.environ["CHROME_BIN"])
    cands += [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary",
    ]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        w = shutil.which(name)
        if w:
            cands.append(w)
    cands += glob.glob(os.path.expanduser("~/.cache/puppeteer/chrome/*/chrome-*/*/chrome"))
    cands += glob.glob("/root/.cache/ms-playwright/chromium-*/chrome-linux/chrome")
    cands += glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium"))
    for c in cands:
        if c and os.path.exists(c) and os.access(c, os.X_OK):
            return c
    return None


# ---------------------------------------------------------------- WebSocket（只做客户端文本帧）
class _WS:
    def __init__(self, host, port, path, timeout=30.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            "GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (path, host, port, key)
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise CDPError("websocket handshake: connection closed")
            buf += chunk
        head, rest = buf.split(b"\r\n\r\n", 1)
        if b"101" not in head.split(b"\r\n")[0]:
            raise CDPError("websocket handshake failed: %r" % head[:200])
        expect = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
        if expect not in head:
            raise CDPError("websocket accept mismatch")
        self.buf = rest

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self.buf)))
            if not chunk:
                raise CDPError("websocket closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send_text(self, text):
        payload = text.encode("utf-8")
        hdr = bytearray([0x81])
        n = len(payload)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack(">Q", n)
        mask = os.urandom(4)
        hdr += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(hdr) + masked)

    def recv_text(self):
        data = b""
        while True:
            b0, b1 = self._read(2)
            fin = b0 & 0x80
            opcode = b0 & 0x0F
            ln = b1 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._read(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._read(8))[0]
            payload = self._read(ln) if ln else b""
            if opcode == 0x9:  # ping
                self._send_pong(payload)
                continue
            if opcode == 0xA:  # pong
                continue
            if opcode == 0x8:  # close
                raise CDPError("websocket closed by peer")
            data += payload
            if fin:
                return data.decode("utf-8", "replace")

    def _send_pong(self, payload):
        hdr = bytearray([0x8A])
        n = len(payload)
        if n < 126:
            hdr.append(0x80 | n)
        else:
            hdr.append(0x80 | 126)
            hdr += struct.pack(">H", n)
        mask = os.urandom(4)
        hdr += mask
        self.sock.sendall(bytes(hdr) + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


class Chrome:
    """一个无头 Chrome 实例 + 一个页面 target 的 CDP 会话。连接断了会自动重拉一次。"""

    def __init__(self, chrome_bin=None, width=1280, height=1000, download_dir=None, extra_args=None):
        self.bin = chrome_bin or find_chrome()
        if not self.bin:
            raise CDPError("找不到 Chrome/Chromium；请设环境变量 CHROME_BIN")
        self.width = width
        self.height = height
        self.extra_args = extra_args or []
        self._fixed_download_dir = download_dir
        self.profile = None
        self.download_dir = None
        self.proc = None
        self.ws = None
        self.port = 0
        self._id = 0
        self.restarts = 0
        self._launch()

    def _launch(self):
        self.profile = tempfile.mkdtemp(prefix="cdp-profile-")
        self.download_dir = self._fixed_download_dir or os.path.join(self.profile, "downloads")
        os.makedirs(self.download_dir, exist_ok=True)
        args = [
            self.bin,
            "--headless=new",
            "--remote-debugging-port=0",
            "--user-data-dir=" + self.profile,
            "--window-size=%d,%d" % (self.width, self.height),
            "--hide-scrollbars",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-gpu",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-sync",
            "--disable-features=Translate,BackForwardCache",
            "--force-device-scale-factor=1",
            "--allow-file-access-from-files",
            "--remote-allow-origins=*",
            "about:blank",
        ]
        if self.extra_args:
            args += list(self.extra_args)
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     start_new_session=True)
        port_file = os.path.join(self.profile, "DevToolsActivePort")
        deadline = time.time() + 30
        while time.time() < deadline:
            if os.path.exists(port_file):
                txt = open(port_file).read().strip().split("\n")
                if len(txt) >= 2:
                    self.port = int(txt[0])
                    break
            time.sleep(0.1)
        else:
            raise CDPError("Chrome 未写出 DevToolsActivePort（启动失败？）")
        # 找到 page target
        ws_url = None
        for _ in range(100):
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % self.port, timeout=3) as r:
                    targets = json.loads(r.read().decode())
                for t in targets:
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        ws_url = t["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
            except Exception:
                pass
            time.sleep(0.1)
        if not ws_url:
            raise CDPError("拿不到 page target 的 webSocketDebuggerUrl")
        path = ws_url.split("://", 1)[1].split("/", 1)[1]
        self.ws = _WS("127.0.0.1", self.port, "/" + path)
        self._id = 0
        self._raw("Page.enable")
        self._raw("Runtime.enable")
        try:
            self._raw("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": self.download_dir})
        except CDPError:
            try:
                self._raw("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": self.download_dir})
            except CDPError:
                pass

    @staticmethod
    def _is_conn_error(e):
        if isinstance(e, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError)):
            return True
        msg = str(e)
        return msg.startswith("websocket closed") or msg.startswith("websocket handshake")

    def relaunch(self, reason=""):
        sys.stderr.write("[cdp] Chrome 连接断开（%s），重拉浏览器（第 %d 次）\n" % (reason, self.restarts + 1))
        sys.stderr.flush()
        old = self.profile
        self.close()
        if old:
            shutil.rmtree(old, ignore_errors=True)
        self.restarts += 1
        self._launch()

    def _raw(self, method, params=None):
        """发一条 CDP 命令，不做重连。"""
        self._id += 1
        mid = self._id
        self.ws.send_text(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv_text())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise CDPError("%s -> %s" % (method, msg["error"]))
                return msg.get("result", {})

    def send(self, method, params=None):
        """发一条 CDP 命令；若底层连接已断则重拉浏览器再发一次。"""
        try:
            return self._raw(method, params)
        except Exception as e:  # noqa: BLE001
            if not self._is_conn_error(e):
                raise
            self.relaunch("%s: %s" % (method, str(e)[:60]))
            return self._raw(method, params)

    def evaluate(self, expr, timeout=20):
        r = self.send("Runtime.evaluate", {
            "expression": expr, "returnByValue": True, "awaitPromise": True, "timeout": int(timeout * 1000),
        })
        if "exceptionDetails" in r:
            raise CDPError("JS exception: %s" % json.dumps(r["exceptionDetails"], ensure_ascii=False)[:400])
        return r.get("result", {}).get("value")

    def navigate(self, url, ready_js=None, timeout=25):
        self.send("Page.navigate", {"url": url})
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if self.evaluate("document.readyState") == "complete":
                    if ready_js is None:
                        return True
                    if self.evaluate("(function(){try{return !!(" + ready_js + ")}catch(e){return false}})()"):
                        return True
            except CDPError:
                pass
            time.sleep(0.08)
        return False

    def screenshot(self, clip=None):
        params = {"format": "png"}
        if clip:
            params["clip"] = {"x": clip[0], "y": clip[1], "width": clip[2], "height": clip[3], "scale": 1}
            params["captureBeyondViewport"] = True
        r = self.send("Page.captureScreenshot", params)
        return base64.b64decode(r["data"])

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        if self.profile:
            shutil.rmtree(self.profile, ignore_errors=True)
        shutil.rmtree(self.profile, ignore_errors=True)


# ---------------------------------------------------------------- PNG 解码（只用 zlib，8-bit RGB/RGBA）
def decode_png(data):
    """返回 (width, height, rows)，rows[y] = bytearray(RGBA)*w 的 RGBA 字节串（每像素 4 字节）。"""
    import zlib
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos = 8
    width = height = bpp = None
    idat = bytearray()
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if typ == b"IHDR":
            width, height, bit, color, comp, filt, interlace = struct.unpack(">IIBBBBB", body)
            if bit != 8 or interlace != 0 or color not in (2, 6):
                raise ValueError("unsupported PNG: bit=%s color=%s interlace=%s" % (bit, color, interlace))
            bpp = 3 if color == 2 else 4
        elif typ == b"IDAT":
            idat += body
        elif typ == b"IEND":
            break
    raw = zlib.decompress(bytes(idat))
    stride = width * bpp
    out = []
    prev = bytearray(stride)
    p = 0
    for y in range(height):
        ft = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if ft == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ft == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ft == 3:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ft == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pa = abs(b - c)
                pb = abs(a - c)
                pc = abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        prev = line
        if bpp == 3:
            row = bytearray(width * 4)
            row[0::4] = line[0::3]
            row[1::4] = line[1::3]
            row[2::4] = line[2::3]
            row[3::4] = b"\xff" * width
            out.append(bytes(row))
        else:
            out.append(bytes(line))
    return width, height, out


def color_stats(png_bytes, threshold_boxes=None):
    """对 PNG 做颜色统计：返回 dict。

    - colors: 量化到 8 级/通道后的去重色数
    - bg_ratio: 与四角主色相同的像素占比
    - exact: {hex: 像素数}（容差 ±14/通道，命中即计入该 hex 的最近色）
    """
    w, h, rows = decode_png(png_bytes)
    counts = {}
    exact_named = {k: 0 for k in (threshold_boxes or {})}
    targets = {}
    for name, (hexv, tol) in (threshold_boxes or {}).items():
        hx = hexv.lstrip("#")
        targets[name] = (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), tol)
    # 四角背景色
    corner = rows[0][0:3]
    bg = 0
    total = 0
    for y in range(h):
        row = rows[y]
        for x in range(w):
            i = x * 4
            r, g, b = row[i], row[i + 1], row[i + 2]
            counts[(r >> 4, g >> 4, b >> 4)] = 1
            if abs(r - corner[0]) <= 6 and abs(g - corner[1]) <= 6 and abs(b - corner[2]) <= 6:
                bg += 1
            total += 1
            for name, (tr, tg, tb, tol) in targets.items():
                if abs(r - tr) <= tol and abs(g - tg) <= tol and abs(b - tb) <= tol:
                    exact_named[name] += 1
    return {"width": w, "height": h, "colors": len(counts), "bg_ratio": bg / float(total),
            "bg": "#%02x%02x%02x" % (corner[0], corner[1], corner[2]),
            "named": exact_named}


if __name__ == "__main__":
    # 冒烟测试：起 Chrome、开 data URL、读 DOM、截图、统计颜色
    html = ("data:text/html,<html><body style='margin:0;background:%23f8fafc'>"
            "<canvas id='c' width='200' height='100' style='width:200px;height:100px'></canvas>"
            "<script>var g=document.getElementById('c').getContext('2d');"
            "g.fillStyle='%232563eb';g.fillRect(20,20,100,40);document.title='ok';</script></body></html>")
    ch = Chrome()
    try:
        ok = ch.navigate(html)
        print("navigate:", ok, "title:", ch.evaluate("document.title"))
        shot = ch.screenshot((0, 0, 200, 100))
        st = color_stats(shot, {"blue": ("#2563eb", 14)})
        print("stats:", st)
    finally:
        ch.close()
