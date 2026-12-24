#!/usr/bin/env python3
"""ai-koubo-clip 环境一键自检脚本（纯标准库，零第三方依赖）。"""
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]


def find_chrome():
    candidates = [
        os.environ.get("CHROME_PATH", ""),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def find_node():
    # Support standard PATH as well as bundled local node binary if provided via NODE_PATH_BIN
    candidates = [
        os.environ.get("KOUBO_NODE", ""),
        shutil.which("node") or "",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def check_cmd_version(cmd, args):
    try:
        out = subprocess.check_output([cmd, *args], stderr=subprocess.STDOUT, text=True, timeout=5)
        return out.strip().splitlines()[0] if out.strip() else "ok"
    except Exception as e:
        return f"ERR: {e}"


def main():
    print(f"=== ai-koubo-clip 环境自检 ({platform.system()} {platform.machine()}) ===")
    ok_all = True

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg and ffprobe:
        print(f"[OK] FFmpeg : {ffmpeg} ({check_cmd_version(ffmpeg, ['-version'])[:52]})")
    else:
        print("[MISS] FFmpeg / ffprobe 未找到 -> 请安装 ffmpeg（macOS: brew install ffmpeg）")
        ok_all = False

    chrome = find_chrome()
    if chrome:
        print(f"[OK] Chrome : {chrome}")
    else:
        print("[MISS] Google Chrome 未找到 -> 请安装 Chrome 或设置环境变量 CHROME_PATH")
        ok_all = False

    node = find_node()
    if node:
        ver = check_cmd_version(node, ["-v"])
        major = int(ver.lstrip("v").split(".")[0]) if ver.startswith("v") else 0
        ws_ok = subprocess.run([node, "-e", "process.exit(typeof WebSocket === 'function' ? 0 : 1)"]).returncode == 0
        if major >= 22 and ws_ok:
            print(f"[OK] Node.js: {node} ({ver}, 原生 WebSocket 可用，无需 npm install)")
        else:
            print(f"[WARN] Node.js: {node} ({ver}) -> 建议升级至 Node >= 22 以零依赖直连 Chrome")
            ok_all = False
    else:
        print("[MISS] Node.js 未找到 -> 请安装 Node.js >= 22（或设置环境变量 KOUBO_NODE）")
        ok_all = False

    print(f"[OK] Python : {sys.executable} ({sys.version.split()[0]})")
    for mod in ("numpy", "cv2"):
        try:
            __import__(mod)
            print(f"[OK] Py模块 : {mod}")
        except ImportError:
            print(f"[WARN] Py模块缺失: {mod} -> 建议安装 numpy 与 opencv-python（或使用含该模块的虚拟环境）")

    uv = shutil.which("uv")
    if uv:
        print(f"[OK] uv     : {uv}（支持一键运行 warm_male 去尖音变声）")
    else:
        try:
            import parselmouth  # noqa: F401
            print("[OK] parselmouth: 当前 Python 已安装")
        except ImportError:
            print("[INFO] 未检测到 uv 或 parselmouth：默认 clean 模式可正常运行；如需 warm_male 变声请安装 uv 或 praat-parselmouth")

    gsap = SKILL_DIR / "templates/vendor/gsap.min.js"
    bgm_cnt = len(list((SKILL_DIR / "assets/audio/BGM").glob("*.mp3")))
    sfx_cnt = len(list((SKILL_DIR / "assets/audio/SFX").glob("*.mp3")))
    print(f"[{'OK' if gsap.exists() else 'MISS'}] GSAP   : {'已内置' if gsap.exists() else '缺失'}")
    print(f"[{'OK' if bgm_cnt >= 1 and sfx_cnt >= 1 else 'MISS'}] 音频库 : {bgm_cnt} 首 BGM + {sfx_cnt} 种触觉拟音（开箱即用）")

    print("\n结论:", "全部核心依赖就绪，可以直接开始剪辑！" if ok_all else "请先按上方提示补齐标 [MISS]/[WARN] 的项目。")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
