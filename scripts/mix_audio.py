#!/usr/bin/env python3
"""自动配乐 + 10 种踩点触觉拟音混音脚本（ai-koubo-clip 能力 3）。

特性：
- 内置 3 首 BGM（01 轻快LoFi / 03 现代智感 / 05 轻快愉悦）与 10 种触觉拟音（01~10），开箱即用；
- 自动测量人声与 BGM 实际响度，将 BGM 精准压在人声下方 -20~-24 dB 并在 2.2kHz 中频挖槽让人声更透；
- 支持金句/关键观点段自动 Music Drop（背景乐顺滑骤降），突出人声张力；
- 最终经真峰值限幅器与响度检查输出 48kHz 192k AAC (.m4a)。
"""
from __future__ import annotations
import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path
import numpy as np

SKILL_DIR = Path(__file__).resolve().parents[1]
AUDIO_ROOT = SKILL_DIR / "assets/audio"

SFX_GAIN_ADJUST = {
    "05": 8.0,  # 铅笔圈画原电平偏轻，自动补足
}


def require_bin(name: str) -> str:
    p = shutil.which(name)
    if not p:
        raise RuntimeError(f"未找到 {name}，请先安装 FFmpeg")
    return p


def resolve_bgm(bgm_spec: str) -> Path | None:
    if not bgm_spec or bgm_spec.lower() == "none":
        return None
    p = Path(bgm_spec)
    if p.exists():
        return p
    matches = sorted((AUDIO_ROOT / "BGM").glob(f"{bgm_spec}*"))
    if matches:
        return matches[0]
    raise FileNotFoundError(f"未找到匹配 BGM: {bgm_spec}")


def resolve_sfx(sfx_spec: str) -> tuple[Path, str]:
    p = Path(sfx_spec)
    if p.exists():
        return p, p.stem[:2]
    key = str(sfx_spec).zfill(2) if str(sfx_spec).isdigit() else str(sfx_spec)
    matches = sorted((AUDIO_ROOT / "SFX").glob(f"{key}*"))
    if matches:
        return matches[0], key
    raise FileNotFoundError(f"未找到匹配拟音: {sfx_spec}")


def read_stereo(ffmpeg: str, path: Path, sr: int = 48000, af: str = "anull") -> np.ndarray:
    raw = subprocess.check_output(
        [
            ffmpeg, "-nostdin", "-v", "error", "-i", str(path),
            "-vn", "-af", af, "-ar", str(sr), "-ac", "2", "-f", "f32le", "-",
        ]
    )
    arr = np.frombuffer(raw, dtype="<f4").copy()
    return arr.reshape(-1, 2)


def measure_lufs_array(ffmpeg: str, arr: np.ndarray, sr: int = 48000) -> float:
    p = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-nostats",
            "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-",
            "-af", "ebur128=framelog=quiet", "-f", "null", "-",
        ],
        input=arr.astype("<f4").tobytes(),
        stderr=subprocess.PIPE,
    )
    vals = re.findall(r"I:\s*(-?\d+\.\d+)\s*LUFS", p.stderr.decode("utf-8", errors="ignore"))
    return float(vals[-1]) if vals else -24.0


def main():
    ap = argparse.ArgumentParser(description="自动配乐 + 10 种踩点触觉拟音混音")
    ap.add_argument("--voice", required=True, help="精修后的人声 WAV")
    ap.add_argument("--plan", required=True, help="视觉与音频配置 plan.json")
    ap.add_argument("--output", required=True, help="输出混音 .m4a 路径")
    args = ap.parse_args()

    ffmpeg = require_bin("ffmpeg")
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    audio_cfg = plan.get("audio", {})
    sr = 48000

    voice = read_stereo(ffmpeg, Path(args.voice).resolve(), sr=sr)
    n_samples = len(voice)
    total_dur = n_samples / sr
    voice_lufs = measure_lufs_array(ffmpeg, voice, sr=sr)

    mix = voice.copy()

    # 1) BGM 自动循环、中频挖槽、动态压低 + 金句 Music Drop
    bgm_path = resolve_bgm(audio_cfg.get("bgm", "01"))
    if bgm_path:
        bgm_raw = read_stereo(
            ffmpeg,
            bgm_path,
            sr=sr,
            af="highpass=f=110,equalizer=f=260:t=q:w=1.0:g=-2.0,equalizer=f=2200:t=q:w=0.9:g=-3.5",
        )
        # 循环补足长度
        reps = int(np.ceil(n_samples / max(1, len(bgm_raw))))
        bgm = np.tile(bgm_raw, (reps, 1))[:n_samples].copy()
        bgm_lufs = measure_lufs_array(ffmpeg, bgm, sr=sr)
        duck_db = float(audio_cfg.get("bgm_duck_db", -21.0))  # 相对人声压低 21 dB
        target_bgm_lufs = voice_lufs + duck_db
        gain = 10.0 ** ((target_bgm_lufs - bgm_lufs) / 20.0)
        bgm *= gain

        # 淡入淡出包络
        env = np.ones(n_samples, dtype=np.float32)
        fi = min(n_samples, int(0.55 * sr))
        fo = min(n_samples, int(1.30 * sr))
        if fi > 0:
            env[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
        if fo > 0:
            env[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)

        # 金句 Music Drop 区间平滑压低
        for drop in audio_cfg.get("music_drops", []):
            ds = max(0.0, float(drop["start"]))
            de = min(total_dur, float(drop["end"]))
            drop_ratio = 10.0 ** (float(drop.get("drop_db", -12.0)) / 20.0)
            ramp_s = 0.25
            i0 = int(ds * sr)
            i1 = min(n_samples, int((ds + ramp_s) * sr))
            i2 = max(i1, int((de - ramp_s) * sr))
            i3 = min(n_samples, int(de * sr))
            if i1 > i0:
                env[i0:i1] = np.minimum(env[i0:i1], np.linspace(1.0, drop_ratio, i1 - i0, dtype=np.float32))
            if i2 > i1:
                env[i1:i2] = np.minimum(env[i1:i2], drop_ratio)
            if i3 > i2:
                env[i2:i3] = np.minimum(env[i2:i3], np.linspace(drop_ratio, 1.0, i3 - i2, dtype=np.float32))

        mix += bgm * env[:, None]

    # 2) 10 种踩点触觉拟音叠加
    sfx_count = 0
    for cue in audio_cfg.get("sfx_cues", []):
        t = float(cue["t"])
        if t < 0 or t >= total_dur:
            continue
        sfx_path, key = resolve_sfx(str(cue["sfx"]))
        sfx = read_stereo(ffmpeg, sfx_path, sr=sr)
        max_dur = float(cue.get("max_dur", 0.75))
        sfx = sfx[: int(max_dur * sr)].copy()
        # 尾部微淡出防截断爆音
        tail = min(len(sfx), int(0.12 * sr))
        if tail > 0:
            sfx[-tail:] *= np.linspace(1.0, 0.0, tail, dtype=np.float32)[:, None]
        db = float(cue.get("db", -16.0)) + SFX_GAIN_ADJUST.get(key, 0.0)
        peak = float(np.max(np.abs(sfx))) + 1e-9
        target_amp = 10.0 ** (db / 20.0)
        sfx *= target_amp / peak
        idx = int(round(t * sr))
        end_idx = min(n_samples, idx + len(sfx))
        mix[idx:end_idx] += sfx[: end_idx - idx]
        sfx_count += 1

    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-",
            "-af", "alimiter=limit=0.89:attack=5:release=50",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(sr), str(out_path),
        ],
        input=mix.astype("<f4").tobytes(),
        check=True,
    )

    final_lufs = measure_lufs_array(ffmpeg, read_stereo(ffmpeg, out_path, sr=sr), sr=sr)
    print(
        f"[OK] 自动混音完成 | BGM: {bgm_path.name if bgm_path else '无'} | 拟音: {sfx_count} 处 | "
        f"人声 {voice_lufs:.1f} -> 成片 {final_lufs:.1f} LUFS"
    )
    print(f"     输出: {out_path}")


if __name__ == "__main__":
    main()
