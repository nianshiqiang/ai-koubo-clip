#!/usr/bin/env node
/**
 * 零 npm 依赖的 Chrome+GSAP 逐帧渲染器（ai-koubo-clip 能力 5-7）。
 * 依托 Node >= 22 原生 fetch 与 WebSocket 直连本机 Chrome CDP，无需安装 puppeteer。
 * 支持多 Chrome 并行分段渲染 + FFmpeg 无损拼接。
 */
const fs = require("fs");
const http = require("http");
const path = require("path");
const { spawn } = require("child_process");
const os = require("os");

const SKILL_DIR = path.resolve(__dirname, "..");
const TEMPLATE_DIR = path.join(SKILL_DIR, "templates");

function parseArgs(argv) {
  const args = { plan: "", output: "", workers: 2, fps: 30, duration: 0 };
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k === "--plan") args.plan = argv[++i];
    else if (k === "--output") args.output = argv[++i];
    else if (k === "--workers") args.workers = Math.max(1, parseInt(argv[++i], 10) || 2);
    else if (k === "--fps") args.fps = parseInt(argv[++i], 10) || 30;
    else if (k === "--duration") args.duration = parseFloat(argv[++i]) || 0;
  }
  if (!args.plan || !args.output) {
    console.error("用法: node render_canvas.cjs --plan plan.json --output bg_canvas.mp4 [--workers 2] [--fps 30]");
    process.exit(1);
  }
  return args;
}

function findChrome() {
  const candidates = [
    process.env.CHROME_PATH || "",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  ];
  for (const c of candidates) {
    if (c && fs.existsSync(c)) return c;
  }
  throw new Error("未找到 Google Chrome，请安装 Chrome 或设置环境变量 CHROME_PATH");
}

function findFfmpeg() {
  if (process.env.FFMPEG_PATH && fs.existsSync(process.env.FFMPEG_PATH)) return process.env.FFMPEG_PATH;
  return "ffmpeg";
}

function startStaticServer(planDir) {
  const mime = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
  };
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      const urlPath = decodeURIComponent((req.url || "/").split("?")[0]);
      let filePath = "";
      if (urlPath.startsWith("/assets/")) {
        filePath = path.join(planDir, urlPath.slice("/assets/".length));
      } else {
        filePath = path.join(TEMPLATE_DIR, urlPath === "/" ? "stage.html" : urlPath);
      }
      if (fs.existsSync(filePath) && fs.statSync(filePath).isFile()) {
        const ext = path.extname(filePath).toLowerCase();
        res.writeHead(200, { "Content-Type": mime[ext] || "application/octet-stream" });
        fs.createReadStream(filePath).pipe(res);
      } else {
        res.writeHead(404);
        res.end("Not found");
      }
    });
    srv.listen(0, "127.0.0.1", () => {
      resolve({ server: srv, port: srv.address().port });
    });
  });
}

class SimpleCDP {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 0;
    this.pending = new Map();
    this.ready = new Promise((resolve, reject) => {
      this.ws.addEventListener("open", () => resolve());
      this.ws.addEventListener("error", (e) => reject(new Error("CDP WebSocket error: " + e.message)));
    });
    this.ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(JSON.stringify(msg.error)));
        else resolve(msg.result);
      }
    });
  }
  async send(method, params = {}) {
    await this.ready;
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    try { this.ws.close(); } catch (_) {}
  }
}

async function launchChrome(chromePath, debugPort) {
  const userDir = fs.mkdtempSync(path.join(os.tmpdir(), "koubo-chrome-"));
  const proc = spawn(
    chromePath,
    [
      "--headless=new",
      `--remote-debugging-port=${debugPort}`,
      `--user-data-dir=${userDir}`,
      "--window-size=1080,1920",
      "--hide-scrollbars",
      "--no-first-run",
      "--disable-gpu",
      "--disable-dev-shm-usage",
      "--disable-background-timer-throttling",
      "--disable-renderer-backgrounding",
      "about:blank",
    ],
    { stdio: "ignore" }
  );

  let target = null;
  for (let i = 0; i < 60; i++) {
    try {
      const resp = await fetch(`http://127.0.0.1:${debugPort}/json/list`);
      const list = await resp.json();
      target = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
      if (target) break;
    } catch (_) {}
    await new Promise((r) => setTimeout(r, 150));
  }
  if (!target) {
    proc.kill("SIGKILL");
    throw new Error(`Chrome 调试端口 ${debugPort} 启动超时`);
  }
  return {
    proc,
    wsUrl: target.webSocketDebuggerUrl,
    cleanup: () => {
      try { proc.kill("SIGKILL"); } catch (_) {}
      try { fs.rmSync(userDir, { recursive: true, force: true }); } catch (_) {}
    },
  };
}

async function renderPart({ chromePath, ffmpeg, httpPort, plan, lo, hi, fps, outPart, debugPort }) {
  const chrome = await launchChrome(chromePath, debugPort);
  const cdp = new SimpleCDP(chrome.wsUrl);
  try {
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1080,
      height: 1920,
      deviceScaleFactor: 1,
      mobile: false,
    });

    await cdp.send("Page.navigate", { url: `http://127.0.0.1:${httpPort}/stage.html` });
    // 等待页面和 GSAP 就绪
    for (let k = 0; k < 50; k++) {
      const r = await cdp.send("Runtime.evaluate", {
        expression: "typeof window.__initPlan === 'function' && typeof gsap !== 'undefined'",
        returnByValue: true,
      });
      if (r.result && r.result.value === true) break;
      await new Promise((res) => setTimeout(res, 100));
    }

    await cdp.send("Runtime.evaluate", {
      expression: `(async () => { window.__initPlan(${JSON.stringify(plan)}); await document.fonts.ready; await Promise.all(Array.from(document.images).map(i => i.complete ? Promise.resolve() : i.decode().catch(() => {}))); return true; })()`,
      awaitPromise: true,
      returnByValue: true,
    });

    const enc = spawn(
      ffmpeg,
      [
        "-y", "-loglevel", "error",
        "-f", "image2pipe", "-framerate", String(fps), "-vcodec", "mjpeg", "-i", "-",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
        outPart,
      ],
      { stdio: ["pipe", "inherit", "inherit"] }
    );

    for (let f = lo; f < hi; f++) {
      await cdp.send("Runtime.evaluate", { expression: `window.__setTime(${(f / fps).toFixed(5)})` });
      const shot = await cdp.send("Page.captureScreenshot", {
        format: "jpeg",
        quality: 95,
        optimizeForSpeed: true,
      });
      const buf = Buffer.from(shot.data, "base64");
      if (!enc.stdin.write(buf)) {
        await new Promise((res) => enc.stdin.once("drain", res));
      }
      if ((f - lo) % 150 === 0) {
        console.log(`[canvas ${lo}-${hi}] frame ${f - lo}/${hi - lo} (t=${(f / fps).toFixed(1)}s)`);
      }
    }
    enc.stdin.end();
    await new Promise((res, rej) => enc.on("exit", (code) => (code === 0 ? res() : rej(new Error("ffmpeg exit " + code)))));
  } finally {
    cdp.close();
    chrome.cleanup();
  }
}

(async () => {
  const args = parseArgs(process.argv);
  if (typeof WebSocket !== "function") {
    throw new Error("当前 Node 版本不支持原生 WebSocket，请升级至 Node.js >= 22");
  }
  const planPath = path.resolve(args.plan);
  const outPath = path.resolve(args.output);
  fs.mkdirSync(path.dirname(outPath), { recursive: true });

  const plan = JSON.parse(fs.readFileSync(planPath, "utf-8"));
  const fps = args.fps || plan.fps || 30;
  const duration = args.duration > 0 ? args.duration : Number(plan.duration || 15);
  plan.duration = duration;
  const totalFrames = Math.max(1, Math.round(duration * fps));
  const workers = Math.min(args.workers, totalFrames > 60 ? args.workers : 1);

  const chromePath = findChrome();
  const ffmpeg = findFfmpeg();
  const { server, port: httpPort } = await startStaticServer(path.dirname(planPath));

  try {
    const baseDebugPort = 19222 + Math.floor(Math.random() * 500);
    const partFiles = [];
    const jobs = [];
    const chunk = Math.ceil(totalFrames / workers);

    console.log(`[INFO] 启动 ${workers} 个并行 Chrome 渲染 ${totalFrames} 帧 (${duration.toFixed(2)}s @ ${fps}fps)...`);
    for (let w = 0; w < workers; w++) {
      const lo = w * chunk;
      const hi = Math.min(totalFrames, (w + 1) * chunk);
      if (lo >= hi) continue;
      const partOut = workers === 1 ? outPath : outPath.replace(/\.mp4$/i, `.part${w}.mp4`);
      partFiles.push(partOut);
      jobs.push(renderPart({ chromePath, ffmpeg, httpPort, plan, lo, hi, fps, outPart: partOut, debugPort: baseDebugPort + w }));
    }

    await Promise.all(jobs);

    if (partFiles.length > 1) {
      const listPath = outPath.replace(/\.mp4$/i, ".concat.txt");
      fs.writeFileSync(listPath, partFiles.map((p) => `file '${p.replace(/'/g, "'\\''")}'`).join("\n") + "\n", "utf-8");
      await new Promise((res, rej) => {
        const cat = spawn(ffmpeg, ["-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listPath, "-c", "copy", outPath], { stdio: "inherit" });
        cat.on("exit", (code) => (code === 0 ? res() : rej(new Error("concat failed: " + code))));
      });
      fs.unlinkSync(listPath);
      partFiles.forEach((p) => fs.existsSync(p) && fs.unlinkSync(p));
    }
    console.log(`[OK] Chrome+GSAP 动效底片渲染完成: ${outPath}`);
  } finally {
    server.close();
  }
})().catch((err) => {
  console.error("[ERR]", err);
  process.exit(1);
});
