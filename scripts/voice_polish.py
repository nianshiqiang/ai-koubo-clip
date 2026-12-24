#!/usr/bin/env python3
"""3 档广播级人声精修与去尖音变声脚本（ai-koubo-clip 能力 2）。

模式说明：
- clean     : 通用广播级降噪 + 温润均衡 + -16 LUFS（对外默认，男女声通用，零额外依赖）
- warm_male : 男声去尖音温厚磁性变声（基频 × 0.926 保留共振峰 + 胸腔润色 + -16 LUFS）
- custom    : 自定义基频倍率（--pitch-rate，如 0.95 / 1.04，保留共振峰不失真）

若启用 warm_male / custom 且当前 Python 未安装 parselmouth，脚本会自动调用 `uv run --with praat-parselmouth` 执行，绝不悄悄回退到未变声原声。
"""
from __future__ import annotations
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def require_bin(name: str) -> str:
    p = shutil.which(name)
    if not p:
        raise RuntimeError(f"未找到 {name}，请先安装 FFmpeg")
    return p


def measure_lufs(ffmpeg: str, wav_path: Path) -> tuple[float, float]:
    p = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", str(wav_path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        stderr=subprocess.PIPE,
        text=True,
    )
    i_vals = re.findall(r"I:\s*(-?\d+\.\d+)\s*LUFS", p.stderr)
    tp_vals = re.findall(r"Peak:\s*(-?\d+\.\d+)\s*dBFS", p.stderr)
    lufs = float(i_vals[-1]) if i_vals else -99.0
    peak = float(tp_vals[-1]) if tp_vals else -99.0
    return lufs, peak


def run_clean_mode(ffmpeg: str, in_path: Path, out_path: Path):
    """通用广播级去噪、温润 EQ 与 -16 LUFS 标准化（男女声通用）。"""
    af = (
        "highpass=f=65,"
        "afftdn=nr=5:nf=-54:gs=6,"
        "equalizer=f=145:t=q:w=1.0:g=1.8,"
        "equalizer=f=340:t=q:w=1.2:g=-1.8,"
        "equalizer=f=3000:t=q:w=1.1:g=1.6,"
        "acompressor=threshold=0.115:ratio=2:attack=16:release=140,"
        "afade=t=in:d=0.02,"
        "loudnorm=I=-16:LRA=8:TP=-1.8"
    )
    subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-i", str(in_path), "-vn", "-af", af, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s24le", str(out_path)],
        check=True,
    )


def run_pitch_mode(ffmpeg: str, in_path: Path, out_path: Path, pitch_rate: float):
    """保留共振峰的 Praat Overlap-Add 降/调基频 + 胸腔温厚润色 + -16 LUFS。"""
    try:
        import numpy as np
        import parselmouth as pm
        from parselmouth.praat import call
        from scipy import signal
    except ImportError:
        if os.environ.get("KOUBO_UV_REEXEC") == "1":
            raise RuntimeError("uv 环境下仍无法导入 parselmouth/scipy/numpy，请检查网络或手动安装 praat-parselmouth")
        uv = shutil.which("uv")
        if not uv:
            raise RuntimeError(
                "当前模式需要 praat-parselmouth + scipy + numpy，且未检测到 uv。\n"
                "严禁静默跳过变声！请安装 uv（https://docs.astral.sh/uv/）或执行：pip install praat-parselmouth scipy numpy"
            )
        print(f"[INFO] 当前 Python 未装 parselmouth，自动通过 uv 拉起变声引擎（pitch_rate={pitch_rate}）...")
        env = os.environ.copy()
        env["KOUBO_UV_REEXEC"] = "1"
        cmd = [
            uv, "run",
            "--with", "praat-parselmouth",
            "--with", "scipy",
            "--with", "numpy",
            "python", str(Path(__file__).resolve()),
            *sys.argv[1:],
        ]
        subprocess.run(cmd, env=env, check=True)
        return

    sr = 44100
    raw_bytes = subprocess.check_output(
        [
            ffmpeg, "-nostdin", "-v", "error", "-i", str(in_path),
            "-vn", "-af", "highpass=f=60,afftdn=nr=5:nf=-54:gs=6",
            "-ar", str(sr), "-ac", "1", "-f", "f32le", "-",
        ]
    )
    y = np.frombuffer(raw_bytes, dtype="<f4").copy()
    if len(y) == 0:
        raise RuntimeError("输入音频为空")

    def filt(arr, lo, hi, order=2):
        sos = signal.butter(order, [lo, hi], fs=sr, btype="bandpass", output="sos")
        return signal.sosfiltfilt(sos, arr).astype(np.float32)

    # 先轻滤波去极低频与刺耳高频，再送 Praat 保持共振峰做基频变换
    y_band = filt(y, 65, 15500)
    snd = pm.Sound(y_band, sampling_frequency=sr)
    man = call(snd, "To Manipulation", 0.01, 76, 300)
    tier = call(man, "Extract pitch tier")
    call(tier, "Multiply frequencies", 0, snd.duration, pitch_rate)
    call([tier, man], "Replace pitch tier")
    v = call(man, "Get resynthesis (overlap-add)").values[0].copy()[: len(y)].astype(np.float32)

    # 胸腔温厚 + 去鼻音浑浊 + 齿音清晰度 + 轻柔模拟饱和
    v = v + 0.56 * filt(v, 90, 205) - 0.18 * filt(v, 300, 480) + 0.19 * filt(v, 2100, 4400)
    v = np.tanh(v * 1.95).astype(np.float32)

    dur = len(v) / sr
    fade_out_st = max(0.0, dur - 0.05)
    af = (
        f"acompressor=threshold=0.115:ratio=2:attack=16:release=140,"
        f"afade=t=in:d=0.02,afade=t=out:st={fade_out_st:.3f}:d=0.05,"
        f"loudnorm=I=-16:LRA=8:TP=-1.8,aresample=48000"
    )
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
            "-af", af, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s24le", str(out_path),
        ],
        input=v.astype("<f4").tobytes(),
        check=True,
    )


def main():
    ap = argparse.ArgumentParser(description="3 档广播级人声精修与去尖音变声")
    ap.add_argument("--input", required=True, help="输入音频或视频")
    ap.add_argument("--output", required=True, help="输出精修 WAV 路径")
    ap.add_argument("--mode", choices=["clean", "warm_male", "custom"], default="clean", help="人声模式（默认 clean）")
    ap.add_argument("--pitch-rate", type=float, default=0.926, help="custom 模式下的基频倍率（warm_male 固定 0.926）")
    args = ap.parse_args()

    ffmpeg = require_bin("ffmpeg")
    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.mode == "clean":
        run_clean_mode(ffmpeg, in_path, out_path)
        tag = "clean（通用广播级降噪润色）"
    elif args.mode == "warm_male":
        run_pitch_mode(ffmpeg, in_path, out_path, 0.926)
        tag = "warm_male（基频×0.926 保留共振峰温厚磁性男声）"
    else:
        run_pitch_mode(ffmpeg, in_path, out_path, args.pitch_rate)
        tag = f"custom（基频×{args.pitch_rate} 保留共振峰）"

    if out_path.exists():
        lufs, peak = measure_lufs(ffmpeg, out_path)
        print(f"[OK] 人声精修完成 | 模式: {tag} | 响度: {lufs:.1f} LUFS | 峰值: {peak:.1f} dBFS")
        print(f"     输出: {out_path}")


if __name__ == "__main__":
    main()
