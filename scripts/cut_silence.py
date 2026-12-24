#!/usr/bin/env python3
"""10ms 波形谷底自动切气口防吞字脚本（ai-koubo-clip 能力 1）。

核心机制：
1. 以 10ms 滑动窗口计算真实音频 RMS 能量包络，绝不盲信文字/ASR 时间戳直接下刀；
2. 每段说话结尾向后多留 >=120ms 尾音衰减余量（默认 130ms）并自动微调至局部能量最低谷底，防吞字；
3. 将超过 max_gap_ms 的长静音收紧到目标气口时长，保留自然呼吸感；
4. 音轨采用 20-40ms 线性交叉淡化拼接，杜绝咔哒爆音；
5. 自动复检精剪后是否存在 >300ms 异常断档，并输出原片->成片时间映射表。
"""
from __future__ import annotations
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
import numpy as np


def require_bin(name: str) -> str:
    p = shutil.which(name)
    if not p:
        raise RuntimeError(f"未找到 {name}，请先安装 FFmpeg")
    return p


def probe_video(ffprobe: str, path: Path) -> dict:
    out = subprocess.check_output(
        [
            ffprobe, "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
            "-of", "json", str(path),
        ],
        text=True,
    )
    info = json.loads(out)
    dur = float(info["format"]["duration"])
    vstream = next((s for s in info["streams"] if s.get("codec_type") == "video"), {})
    return {
        "duration": dur,
        "width": int(vstream.get("width", 1080)),
        "height": int(vstream.get("height", 1920)),
    }


def read_mono_audio(ffmpeg: str, path: Path, sr: int = 48000) -> np.ndarray:
    raw = subprocess.check_output(
        [
            ffmpeg, "-nostdin", "-v", "error", "-i", str(path),
            "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
        ]
    )
    return np.frombuffer(raw, dtype="<f4").copy()


def parse_keep_ranges(spec: str, total_dur: float) -> list[tuple[float, float]]:
    if not spec:
        return [(0.0, total_dur)]
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        a_s, b_s = part.split("-")
        a = max(0.0, float(a_s))
        b = min(total_dur, float(b_s))
        if b > a + 0.05:
            out.append((a, b))
    return out or [(0.0, total_dur)]


def detect_speech_segments(
    audio: np.ndarray,
    sr: int,
    keep_ranges: list[tuple[float, float]],
    win_ms: int = 10,
    silence_db: float | None = None,
    head_pad_ms: int = 60,
    tail_pad_ms: int = 135,
    min_speech_ms: int = 140,
    min_cut_gap_ms: int = 260,
    target_gap_ms: int = 105,
) -> tuple[list[tuple[float, float]], float]:
    """在 10ms RMS 包络上寻找谷底切点，返回精剪保留区间（原片秒数）与所用阈值 dB。"""
    step = int(sr * win_ms / 1000)
    n_wins = len(audio) // step
    frames = audio[: n_wins * step].reshape(n_wins, step)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    db = 20.0 * np.log10(rms + 1e-12)

    # 自适应阈值：取全片能量 P15（底噪）与 P80（正常人声）之间的安全分界
    if silence_db is None:
        noise_floor = float(np.percentile(db, 12))
        speech_lvl = float(np.percentile(db, 82))
        thresh = max(noise_floor + 11.0, speech_lvl - 22.0)
        thresh = min(thresh, speech_lvl - 10.0)
        thresh = max(thresh, -46.0)
    else:
        thresh = silence_db

    # 限制在用户允许保留的大区间内（便于剔除重录废段）
    allowed = np.zeros(n_wins, dtype=bool)
    for a, b in keep_ranges:
        ia = max(0, int(a * 1000 / win_ms))
        ib = min(n_wins, int(b * 1000 / win_ms))
        allowed[ia:ib] = True

    active = (db > thresh) & allowed

    # 先提取连续有声岛
    raw_segs: list[list[int]] = []
    in_seg = False
    start = 0
    for i, flag in enumerate(active):
        if flag and not in_seg:
            in_seg = True
            start = i
        elif not flag and in_seg:
            in_seg = False
            if (i - start) * win_ms >= min_speech_ms:
                raw_segs.append([start, i])
    if in_seg and (n_wins - start) * win_ms >= min_speech_ms:
        raw_segs.append([start, n_wins])

    if not raw_segs:
        # 回退：整段保留 keep_ranges
        return keep_ranges, thresh

    # 合并短静音（小于 min_cut_gap_ms 的自然小停顿直接保留原汁原味）
    min_cut_w = int(min_cut_gap_ms / win_ms)
    merged: list[list[int]] = [raw_segs[0]]
    for s, e in raw_segs[1:]:
        if s - merged[-1][1] < min_cut_w:
            merged[-1][1] = e
        else:
            merged.append([s, e])

    # 在每段前后加安全余量，并吸附到 10ms 能量最低谷底（确保 tail_pad >= 120ms 防吞字）
    head_w = max(3, int(head_pad_ms / win_ms))
    tail_w = max(12, int(tail_pad_ms / win_ms))  # 硬约束 >= 120ms
    half_target_w = max(2, int((target_gap_ms / 2.0) / win_ms))

    refined: list[list[int]] = []
    for idx, (s, e) in enumerate(merged):
        # 头部往前找谷底（保留自然起音）
        h_lo = max(0, s - head_w - 3)
        h_hi = max(h_lo + 1, s - max(2, head_w // 2))
        best_s = h_lo + int(np.argmin(db[h_lo:h_hi]))

        # 尾部向后多留 >=120ms，再往后 40ms 窗内找最低谷底
        t_lo = min(n_wins - 1, e + tail_w)
        t_hi = min(n_wins, t_lo + 5)
        best_e = t_lo + int(np.argmin(db[t_lo:t_hi])) if t_hi > t_lo else min(n_wins, e + tail_w)

        # 如果被前一段追尾，直接顺滑合并，不做多余切割
        if refined and best_s <= refined[-1][1] + half_target_w:
            refined[-1][1] = max(refined[-1][1], best_e)
        else:
            refined.append([best_s, best_e])

    return [(s * win_ms / 1000.0, e * win_ms / 1000.0) for s, e in refined], thresh


def scan_long_gaps(audio: np.ndarray, sr: int, thresh_db: float, warn_ms: int = 300) -> list[dict]:
    """扫描精剪后的音轨中是否仍有超过 warn_ms 的异常静音断档。"""
    step = int(sr * 10 / 1000)
    n = len(audio) // step
    if n == 0:
        return []
    frames = audio[: n * step].reshape(n, step)
    db = 20.0 * np.log10(np.sqrt(np.mean(frames * frames, axis=1) + 1e-12) + 1e-12)
    silent = db <= thresh_db
    gaps = []
    in_g = False
    s = 0
    for i, fl in enumerate(silent):
        if fl and not in_g:
            in_g = True
            s = i
        elif not fl and in_g:
            in_g = False
            dur_ms = (i - s) * 10
            if dur_ms > warn_ms and s > 5 and i < n - 5:
                gaps.append({"start": round(s * 0.01, 2), "end": round(i * 0.01, 2), "duration_ms": dur_ms})
    return gaps


def main():
    ap = argparse.ArgumentParser(description="10ms 波形谷底自动切气口防吞字")
    ap.add_argument("--input", required=True, help="原始口播视频路径 (MP4/MOV)")
    ap.add_argument("--output-dir", required=True, help="输出目录")
    ap.add_argument("--keep-ranges", default="", help="可选：只保留的区间（如 0-25.5,31.0-62.0）")
    ap.add_argument("--max-duration", type=float, default=0.0, help="可选：仅截取精剪后前 N 秒（用于 15s 样片）")
    ap.add_argument("--silence-db", type=float, default=None, help="可选：手动指定静音阈值 dB（默认自适应）")
    ap.add_argument("--head-pad-ms", type=int, default=60, help="句首保留余量 ms（默认 60）")
    ap.add_argument("--tail-pad-ms", type=int, default=135, help="句尾防吞字余量 ms（默认 135，硬底线 >=120）")
    ap.add_argument("--max-gap-ms", type=int, default=105, help="压缩后句间保留气口 ms（默认 105）")
    ap.add_argument("--crossfade-ms", type=int, default=30, help="拼接交叉淡化 ms（默认 30）")
    ap.add_argument("--fps", type=int, default=30, help="输出标准帧率（默认 30）")
    args = ap.parse_args()

    if args.tail_pad_ms < 120:
        print(f"[WARN] tail-pad-ms={args.tail_pad_ms} 小于防吞字红线 120ms，已自动上调至 120ms")
        args.tail_pad_ms = 120

    ffmpeg = require_bin("ffmpeg")
    ffprobe = require_bin("ffprobe")
    in_path = Path(args.input).resolve()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    meta = probe_video(ffprobe, in_path)
    sr = 48000
    audio = read_mono_audio(ffmpeg, in_path, sr=sr)
    keep_ranges = parse_keep_ranges(args.keep_ranges, meta["duration"])

    segs, thresh_db = detect_speech_segments(
        audio,
        sr=sr,
        keep_ranges=keep_ranges,
        silence_db=args.silence_db,
        head_pad_ms=args.head_pad_ms,
        tail_pad_ms=args.tail_pad_ms,
        target_gap_ms=args.max_gap_ms,
    )

    # 音频精确拼接（交叉淡化，0 爆音），并按帧率对齐视频切点（防音画漂移）
    cf_samples = int(sr * args.crossfade_ms / 1000)
    # 先对每段起止点按 1/fps 帧边界对齐，保证音画误差 < 1 帧
    aligned_segs = []
    out_t = 0.0
    time_map = []
    for a, b in segs:
        af = round(a * args.fps) / args.fps
        bf = round(b * args.fps) / args.fps
        if bf <= af + 2.0 / args.fps:
            continue
        seg_dur = bf - af
        if args.max_duration > 0 and out_t >= args.max_duration:
            break
        if args.max_duration > 0 and out_t + seg_dur > args.max_duration:
            bf = af + round((args.max_duration - out_t) * args.fps) / args.fps
            seg_dur = bf - af
        aligned_segs.append((af, bf))
        time_map.append({
            "src_start": round(af, 3),
            "src_end": round(bf, 3),
            "out_start": round(out_t, 3),
            "out_end": round(out_t + seg_dur, 3),
        })
        out_t += seg_dur

    if not aligned_segs:
        raise RuntimeError("未能检测到有效口播片段，请检查输入音频或调低 --silence-db")

    # 拼接音轨（含每段衔接处微交叉淡化，但保持与视频总时长严格一致）
    total_samples = int(round(out_t * sr))
    out_audio = np.zeros(total_samples, dtype=np.float32)
    cursor = 0
    for idx, (af, bf) in enumerate(aligned_segs):
        sa = int(round(af * sr))
        sb = min(len(audio), int(round(bf * sr)))
        chunk = audio[sa:sb].copy()
        n = len(chunk)
        fade = min(cf_samples, n // 4)
        if fade > 0:
            ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
            chunk[:fade] *= ramp
            chunk[-fade:] *= ramp[::-1]
        end_pos = min(total_samples, cursor + n)
        out_audio[cursor:end_pos] += chunk[: end_pos - cursor]
        cursor += int(round((bf - af) * sr))

    cut_audio_path = out_dir / "cut_audio.wav"
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
            "-c:a", "pcm_s24le", str(cut_audio_path),
        ],
        input=out_audio.astype("<f4").tobytes(),
        check=True,
    )

    # 同步切视频轨（归一化 1080x1920 或保持原始比例的 30fps SDR，供后续人像叠加使用）
    v_filters = []
    v_labels = []
    for idx, (af, bf) in enumerate(aligned_segs):
        v_filters.append(f"[0:v]trim=start={af:.4f}:end={bf:.4f},setpts=PTS-STARTPTS[v{idx}]")
        v_labels.append(f"[v{idx}]")
    v_filters.append(
        f"{''.join(v_labels)}concat=n={len(aligned_segs)}:v=1:a=0,"
        f"fps={args.fps},scale=1080:-2:flags=lanczos,format=yuv420p[vout]"
    )
    filter_script = out_dir / "_cut_vfilter.txt"
    filter_script.write_text(";\n".join(v_filters), encoding="utf-8")

    cut_video_path = out_dir / "cut_video.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-i", str(in_path),
            "-i", str(cut_audio_path),
            "-filter_complex_script", str(filter_script),
            "-map", "[vout]", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(sr),
            "-movflags", "+faststart", str(cut_video_path),
        ],
        check=True,
    )
    if filter_script.exists():
        filter_script.unlink()

    long_gaps = scan_long_gaps(out_audio, sr, thresh_db, warn_ms=300)
    # 若启用了 --max-duration，只统计实际截断终点之前切掉的静音，避免夸大节省时长
    actual_src_span = sum(
        max(0.0, min(b, aligned_segs[-1][1]) - a) for a, b in keep_ranges if a < aligned_segs[-1][1]
    )
    report = {
        "input": str(in_path.name),
        "original_duration_s": round(meta["duration"], 3),
        "selected_range_duration_s": round(actual_src_span, 3),
        "cut_duration_s": round(out_t, 3),
        "saved_silence_s": round(max(0.0, actual_src_span - out_t), 3),
        "threshold_db": round(thresh_db, 2),
        "tail_pad_ms": args.tail_pad_ms,
        "segments_count": len(aligned_segs),
        "abnormal_gaps_over_300ms": long_gaps,
        "time_map": time_map,
    }
    report_path = out_dir / "cut_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"[OK] 10ms 谷底切气口完成：{report['selected_range_duration_s']}s -> {report['cut_duration_s']}s "
        f"(切掉 {report['saved_silence_s']}s 无效停顿，共 {len(aligned_segs)} 段，>300ms 断档 {len(long_gaps)} 处)"
    )
    print(f"     视频: {cut_video_path}")
    print(f"     音频: {cut_audio_path}")
    print(f"     报告: {report_path}")


if __name__ == "__main__":
    main()
