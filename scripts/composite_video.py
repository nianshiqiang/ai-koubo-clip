#!/usr/bin/env python3
"""人像 0.38s 丝滑变形合成 + 安全区避让校验 + 动态关键词高亮硬字幕（ai-koubo-clip 能力 4 & 8）。

输入：
- --plan      : plan.json（包含 presenter 段落、subtitles 字幕与 highlights 高亮词）
- --canvas    : Chrome+GSAP 渲染出的 1080×1920 30fps 动效底片
- --presenter : 切气口后的真人口播视频
- --audio     : 混音完成后的成片音轨 (.m4a/.wav)
- --output    : 最终成片 MP4

自动产出：
- 最终成片 MP4（1080×1920 / 30fps / 1.0x 原速 / 全帧解码 0 报错验证）
- 同目录 subtitles.srt 与 subtitles.ass（动态关键词微弹高亮）
- safe_zone_report.json（小圆窗与平台安全区/内容框逐帧 0 相交校验报告）
- contact_sheet_16.jpg（4×4 全片 16 帧验收总览图）
"""
from __future__ import annotations
import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import cv2 as cv
import numpy as np

from check_safe_zone import check_rows

W, H = 1080, 1920

# ASS BGR 颜色映射（&HBBGGRR&）
HL_COLORS = {
    "teal": "&H00E8F255&",   # 清爽亮青
    "gold": "&H0070E2FF&",   # 暖金高亮
    "coral": "&H00586CFF&",  # 珊瑚警示红
}

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,PingFang SC,68,&H00FFFFFF,&H00FFFFFF,&H001D1A18,&H40000000,-1,0,0,0,100,100,0,0,1,5.4,1.8,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def require_bin(name: str) -> str:
    p = shutil.which(name)
    if not p:
        raise RuntimeError(f"未找到 {name}，请先安装 FFmpeg")
    return p


def fmt_ass(sec: float) -> str:
    cs = int(round(max(0.0, sec) * 100))
    return f"{cs // 360000}:{(cs // 6000) % 60:02d}:{(cs // 100) % 60:02d}.{cs % 100:02d}"


def fmt_srt(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    return f"{ms // 3600000:02d}:{(ms // 60000) % 60:02d}:{(ms // 1000) % 60:02d},{ms % 1000:03d}"


def smoothstep(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def polish_face(bgr: np.ndarray) -> np.ndarray:
    f = bgr.astype(np.float32)
    return np.clip((f - 128.0) * 1.04 + 132.0, 0, 255).astype(np.uint8)


def make_rounded_mask(w: int, h: int, r: int) -> np.ndarray:
    mask = np.zeros((h, w), np.uint8)
    r = max(1, min(int(r), w // 2, h // 2))
    cv.rectangle(mask, (r, 0), (w - r, h), 255, -1)
    cv.rectangle(mask, (0, r), (w, h - r), 255, -1)
    for cx, cy in [(r, r), (w - r, r), (r, h - r), (w - r, h - r)]:
        cv.circle(mask, (cx, cy), r, 255, -1)
    return mask


def hex_to_bgr(hex_col: str) -> tuple[int, int, int]:
    h = hex_col.lstrip("#")
    if len(h) != 6:
        return (181, 186, 10)
    return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))


def overlay_presenter(
    bg: np.ndarray,
    pr: np.ndarray,
    tm: float,
    anchor_xy: tuple[int, int] = (730, 215),
    anchor_d: int = 268,
    alpha: float = 1.0,
    accent_bgr: tuple[int, int, int] = (181, 186, 10),
    crop_cfg: dict | None = None,
) -> np.ndarray:
    """tm=0 为小圆窗，tm=1 为居中胸部以上圆角纵深大框，0<tm<1 为 0.38s 丝滑形变。"""
    if alpha <= 0.001 or pr is None:
        return bg
    s = smoothstep(tm)
    ax, ay = anchor_xy
    x = int(round(lerp(ax, 90, s)))
    y = int(round(lerp(ay, 428, s)))
    w = int(round(lerp(anchor_d, 900, s)))
    h = int(round(lerp(anchor_d, 760, s)))

    ph, pw = pr.shape[:2]
    cfg = crop_cfg or {}
    # 按原片比例自适应裁取头顶留白至上胸，杜绝切嘴/切下巴与杂乱背景
    top_ratio = float(cfg.get("top_ratio", 0.23))
    cx_ratio = float(cfg.get("cx_ratio", 0.50))
    width_circle_ratio = float(cfg.get("circle_width_ratio", 0.84))
    width_card_ratio = float(cfg.get("card_width_ratio", 0.96))

    scw = int(round(pw * lerp(width_circle_ratio, width_card_ratio, s)))
    scw = max(120, min(pw, scw))
    sch = int(round(scw * h / w))
    if sch > ph:
        sch = ph
        scw = int(round(sch * w / h))
    scx = int(round(pw * cx_ratio - scw / 2.0))
    scx = max(0, min(pw - scw, scx))
    scy = int(round(ph * top_ratio))
    scy = max(0, min(ph - sch, scy))

    crop = polish_face(pr[scy : scy + sch, scx : scx + scw])
    face = cv.resize(crop, (w, h), interpolation=cv.INTER_AREA if w < scw else cv.INTER_LINEAR)

    rad = int(round(lerp(w / 2.0, 28.0, s)))
    bw = int(round(lerp(5, 11, s)))
    bc = (
        int(round(lerp(accent_bgr[0], 255, s))),
        int(round(lerp(accent_bgr[1], 255, s))),
        int(round(lerp(accent_bgr[2], 255, s))),
    )

    out = bg.copy()
    pad = 64
    off_y = int(round(lerp(12, 24, s)))
    sh_alpha = lerp(0.18, 0.25, s)
    x1, y1 = max(0, x - bw - pad), max(0, y - bw + off_y - pad)
    x2, y2 = min(W, x + w + bw + pad), min(H, y + h + bw + off_y + pad)
    sh = np.zeros((y2 - y1, x2 - x1), np.float32)
    om = make_rounded_mask(w + bw * 2, h + bw * 2, rad + bw)
    ix, iy = (x - bw) - x1, (y - bw + off_y) - y1
    sx0, sy0 = max(0, ix), max(0, iy)
    sx1, sy1 = min(x2 - x1, ix + om.shape[1]), min(y2 - y1, iy + om.shape[0])
    sh[sy0:sy1, sx0:sx1] = om[sy0 - iy : sy1 - iy, sx0 - ix : sx1 - ix] / 255.0
    k = 45 if s < 0.5 else 69
    sh = cv.GaussianBlur(sh, (k, k), k * 0.34) * sh_alpha
    roi_s = out[y1:y2, x1:x2].astype(np.float32)
    for c in range(3):
        roi_s[:, :, c] = roi_s[:, :, c] * (1.0 - sh) + 20.0 * sh
    out[y1:y2, x1:x2] = np.clip(roi_s, 0, 255).astype(np.uint8)

    bx, by = max(0, x - bw), max(0, y - bw)
    roi_b = out[by : by + h + bw * 2, bx : bx + w + bw * 2]
    if roi_b.shape[:2] == om.shape[:2]:
        cv.copyTo(np.full_like(roi_b, bc), om, roi_b)
    im_m = make_rounded_mask(w, h, rad)
    roi_f = out[y : y + h, x : x + w]
    if roi_f.shape[:2] == im_m.shape[:2]:
        cv.copyTo(face, im_m, roi_f)

    if alpha < 0.999:
        return cv.addWeighted(out, alpha, bg, 1.0 - alpha, 0)
    return out


def overlay_fullscreen_morph(
    bg: np.ndarray,
    pr: np.ndarray,
    u: float,
    target_xy: tuple[int, int] = (80, 1150),
    target_d: int = 258,
    accent_bgr: tuple[int, int, int] = (150, 155, 10),
    crop_cfg: dict | None = None,
) -> np.ndarray:
    """u=0 为全屏 1080×1920 真人直面开场，u=1 为左下/右上小圆窗，0<u<1 为 0.38s 丝滑收缩。"""
    if pr is None:
        return bg
    s = smoothstep(u)
    tx, ty = target_xy
    x = int(round(lerp(0, tx, s)))
    y = int(round(lerp(0, ty, s)))
    w = int(round(lerp(W, target_d, s)))
    h = int(round(lerp(H, target_d, s)))

    ph, pw = pr.shape[:2]
    cfg = crop_cfg or {}
    top_ratio = float(cfg.get("top_ratio", 0.22))
    cx_ratio = float(cfg.get("cx_ratio", 0.50))
    width_circle_ratio = float(cfg.get("circle_width_ratio", 0.82))

    # 全屏时取完整 9:16 原画，缩成圆窗时平滑聚焦头肩
    scw = int(round(pw * lerp(1.0, width_circle_ratio, s)))
    scw = max(120, min(pw, scw))
    sch = int(round(scw * h / max(1, w)))
    if sch > ph:
        sch = ph
        scw = int(round(sch * w / max(1, h)))
    scx = int(round(pw * lerp(0.5, cx_ratio, s) - scw / 2.0))
    scx = max(0, min(pw - scw, scx))
    scy = int(round(ph * lerp(0.0, top_ratio, s)))
    scy = max(0, min(ph - sch, scy))

    crop = polish_face(pr[scy : scy + sch, scx : scx + scw])
    face = cv.resize(crop, (w, h), interpolation=cv.INTER_AREA if w < scw else cv.INTER_LINEAR)

    if s <= 0.001:
        # 全屏开场时，将透明/叠加动效区（顶部钩子卡片）用暗色渐隐保留在真人上方，不挡脸
        out = face.copy()
        # 仅叠加上方 y=0..460 与底部安全区之外的亮色标签（若 bg 非纯底色时可直接由脚本单独控制）
        return out

    rad = int(round(lerp(0.0, target_d / 2.0, s)))
    bw = int(round(lerp(0, 5, s)))
    out = bg.copy()
    if bw > 0:
        om = make_rounded_mask(w + bw * 2, h + bw * 2, rad + bw)
        bx, by = max(0, x - bw), max(0, y - bw)
        roi_b = out[by : by + h + bw * 2, bx : bx + w + bw * 2]
        if roi_b.shape[:2] == om.shape[:2]:
            cv.copyTo(np.full_like(roi_b, accent_bgr), om, roi_b)
    im_m = make_rounded_mask(w, h, rad)
    roi_f = out[y : y + h, x : x + w]
    if roi_f.shape[:2] == im_m.shape[:2]:
        cv.copyTo(face, im_m, roi_f)
    return out


def build_dynamic_subtitles(subtitles: list[dict], srt_path: Path, ass_path: Path):
    """生成 100% 忠实实录的 SRT 与动态关键词微弹高亮 ASS 字幕。"""
    srt_lines = []
    ass_lines = [ASS_HEADER]
    for idx, item in enumerate(subtitles, 1):
        a = float(item["start"])
        b = float(item["end"])
        txt = str(item["text"]).strip()
        srt_lines.append(f"{idx}\n{fmt_srt(a)} --> {fmt_srt(b)}\n{txt}\n\n")

        # 动态字号（60~72px），确保单行 8~12 字在手机端一眼可读且不碰左右安全区
        fs = min(72, max(60, int(round(940 / max(len(txt), 1)))))
        y_pos = int(item.get("y", 1495))

        styled = txt
        for hl in item.get("highlights", []):
            word = hl["word"] if isinstance(hl, dict) else str(hl)
            color_key = hl.get("color", "gold") if isinstance(hl, dict) else "gold"
            col = HL_COLORS.get(color_key, HL_COLORS["gold"])
            if word and word in styled:
                # 关键词进场 0.18s 微弹放大 + 高亮变色，随后复原白字
                repl = (
                    f"{{\\c{col}\\fscx118\\fscy118\\t(0,180,\\fscx108\\fscy108)}}"
                    f"{word}"
                    f"{{\\c&H00FFFFFF&\\fscx100\\fscy100}}"
                )
                styled = styled.replace(word, repl, 1)

        ass_lines.append(
            f"Dialogue: 0,{fmt_ass(a)},{fmt_ass(b)},Caption,,0,0,0,,"
            f"{{\\pos(540,{y_pos})\\fs{fs}\\fad(60,40)}}{styled}\n"
        )

    srt_path.write_text("".join(srt_lines), encoding="utf-8")
    ass_path.write_text("".join(ass_lines), encoding="utf-8")


def resolve_anchor(mode: str, seg: dict) -> tuple[tuple[int, int], int]:
    d = int(seg.get("diameter", 268))
    if "x" in seg and "y" in seg:
        return (int(seg["x"]), int(seg["y"])), d
    if mode in ("circle_bl", "morph_from_bl"):
        return (86, 1094), d
    return (730, 215), d  # 默认右上小圆窗（完全避开顶部 0..195 与右侧按钮 y:960..1650）


def main():
    ap = argparse.ArgumentParser(description="人像变形合成 + 安全区避让校验 + 动态高亮字幕")
    ap.add_argument("--plan", required=True, help="plan.json 路径")
    ap.add_argument("--canvas", required=True, help="Chrome+GSAP 底片路径")
    ap.add_argument("--presenter", required=True, help="切气口后的真人口播视频")
    ap.add_argument("--audio", required=True, help="混音完成后的成片音轨")
    ap.add_argument("--output", required=True, help="最终成片 MP4 路径")
    args = ap.parse_args()

    ffmpeg = require_bin("ffmpeg")
    ffprobe = require_bin("ffprobe")

    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    fps = int(plan.get("fps", 30))
    accent_bgr = hex_to_bgr(plan.get("theme", {}).get("accent", "#0ABAB5"))
    crop_cfg = plan.get("presenter_crop", {})
    p_segs = plan.get("presenter", [])

    out_mp4 = Path(args.output).resolve()
    out_dir = out_mp4.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    nosub_mp4 = out_dir / "_nosub_tmp.mp4"
    srt_path = out_dir / "subtitles.srt"
    ass_path = out_dir / "subtitles.ass"

    # 1) 生成动态关键词高亮字幕
    build_dynamic_subtitles(plan.get("subtitles", []), srt_path, ass_path)

    # 2) 逐帧合成小圆窗 / 0.38s 丝滑变形大框，并记录每帧圆窗坐标做安全区检查
    bg_cap = cv.VideoCapture(str(Path(args.canvas).resolve()))
    pr_cap = cv.VideoCapture(str(Path(args.presenter).resolve()))
    bg_frames = int(bg_cap.get(cv.CAP_PROP_FRAME_COUNT))
    total_dur = float(plan.get("duration", bg_frames / fps))
    n_frames = min(bg_frames, int(round(total_dur * fps))) if bg_frames > 0 else int(round(total_dur * fps))

    enc_cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-i", str(Path(args.audio).resolve()),
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(nosub_mp4),
    ]
    proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE)
    last_pr = None
    circle_rows = []

    for k in range(n_frames):
        t = k / fps
        ok_b, bg = bg_cap.read()
        if not ok_b:
            break
        ok_p, pr = pr_cap.read()
        if ok_p:
            last_pr = pr
        else:
            pr = last_pr

        active = next((sg for sg in p_segs if float(sg["start"]) <= t < float(sg["end"])), None)
        if not active or active.get("mode") == "hidden":
            frame = bg
        else:
            mode = active.get("mode", "circle_tr")
            s0 = float(active["start"])
            morph_d = float(active.get("morph_dur", 0.38))
            anchor_xy, anchor_d = resolve_anchor(mode, active)

            if mode in ("circle_tr", "circle_bl", "circle"):
                alpha = min(1.0, (t - s0) / 0.22) if active.get("fade_in", True) else 1.0
                frame = overlay_presenter(bg, pr, 0.0, anchor_xy=anchor_xy, anchor_d=anchor_d, alpha=alpha, accent_bgr=accent_bgr, crop_cfg=crop_cfg)
                circle_rows.append((k, anchor_xy[0], anchor_xy[1], anchor_d, json.dumps(active.get("protected", []), ensure_ascii=False)))
            elif mode in ("morph_to_card", "morph_from_bl"):
                tm = min(1.0, (t - s0) / max(0.05, morph_d))
                frame = overlay_presenter(bg, pr, tm, anchor_xy=anchor_xy, anchor_d=anchor_d, alpha=1.0, accent_bgr=accent_bgr, crop_cfg=crop_cfg)
            elif mode == "morph_to_circle":
                tm = 1.0 - min(1.0, (t - s0) / max(0.05, morph_d))
                frame = overlay_presenter(bg, pr, tm, anchor_xy=anchor_xy, anchor_d=anchor_d, alpha=1.0, accent_bgr=accent_bgr, crop_cfg=crop_cfg)
                if tm <= 0.01:
                    circle_rows.append((k, anchor_xy[0], anchor_xy[1], anchor_d, json.dumps(active.get("protected", []), ensure_ascii=False)))
            elif mode == "card":
                alpha = min(1.0, (t - s0) / 0.22) if active.get("fade_in", False) else 1.0
                frame = overlay_presenter(bg, pr, 1.0, anchor_xy=anchor_xy, anchor_d=anchor_d, alpha=alpha, accent_bgr=accent_bgr, crop_cfg=crop_cfg)
            elif mode == "fullscreen":
                # 全屏真人开场 + 顶部清爽渐变钩子横幅（2 秒留存核心，不挡脸）
                frame = overlay_fullscreen_morph(bg, pr, 0.0, anchor_xy, anchor_d, accent_bgr, crop_cfg)
                # 将顶部 y=0..overlay_top_h 的 Chrome 动效钩子层按前景蒙版叠加到全屏真人上方
                if active.get("overlay_top_banner", True):
                    top_h = int(active.get("overlay_top_h", 490))
                    top_bg = bg[:top_h, :, :]
                    # 检测非背景网格像素（偏离暖纸底色 #FAF7F2 超过阈值）作为清晰前景叠到真人顶部
                    diff = np.max(np.abs(top_bg.astype(np.int16) - np.array([242, 247, 250], dtype=np.int16)), axis=2)
                    mask_top = (diff > 28).astype(np.float32)
                    mask_top = cv.GaussianBlur(mask_top, (5, 5), 1.0)[:, :, None]
                    frame[:top_h, :, :] = np.clip(
                        top_bg.astype(np.float32) * mask_top + frame[:top_h, :, :].astype(np.float32) * (1.0 - mask_top),
                        0, 255
                    ).astype(np.uint8)
            elif mode == "fullscreen_to_circle":
                u = min(1.0, (t - s0) / max(0.05, morph_d))
                frame = overlay_fullscreen_morph(bg, pr, u, anchor_xy, anchor_d, accent_bgr, crop_cfg)
                if u >= 0.99:
                    circle_rows.append((k, anchor_xy[0], anchor_xy[1], anchor_d, json.dumps(active.get("protected", []), ensure_ascii=False)))
            else:
                frame = bg

        proc.stdin.write(frame.data)
        if k % 300 == 0:
            print(f"[composite] frame {k}/{n_frames}", flush=True)

    proc.stdin.close()
    assert proc.wait() == 0, "FFmpeg 合成编码失败"
    bg_cap.release()
    pr_cap.release()

    # 3) 安全区逐帧核验
    qa_csv = out_dir / "circle_qa.csv"
    with open(qa_csv, "w", newline="", encoding="utf-8") as f:
        w_csv = csv.writer(f)
        w_csv.writerow(["frame", "x", "y", "d", "protected"])
        w_csv.writerows(circle_rows)
    safe_report = check_rows(circle_rows)
    safe_json = out_dir / "safe_zone_report.json"
    safe_json.write_text(json.dumps(safe_report, ensure_ascii=False, indent=2), encoding="utf-8")

    # 4) 烧录动态关键词高亮硬字幕（转义路径防冒号/空格问题）
    ass_escaped = str(ass_path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    subprocess.run(
        [
            ffmpeg, "-y", "-loglevel", "error",
            "-i", str(nosub_mp4),
            "-vf", f"ass='{ass_escaped}'",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-movflags", "+faststart", str(out_mp4),
        ],
        check=True,
    )
    if nosub_mp4.exists():
        nosub_mp4.unlink()

    # 5) 完整无损解码核验 + 4x4 16帧总览图
    subprocess.run([ffmpeg, "-v", "error", "-i", str(out_mp4), "-f", "null", "-"], check=True)
    contact_jpg = out_dir / "contact_sheet_16.jpg"
    step = max(0.2, total_dur / 16.0)
    subprocess.run(
        [
            ffmpeg, "-y", "-loglevel", "error", "-i", str(out_mp4),
            "-vf", f"fps=1/{step:.3f},scale=270:-1,tile=4x4", "-frames:v", "1", str(contact_jpg),
        ],
        check=True,
    )

    info = subprocess.check_output(
        [
            ffprobe, "-v", "error",
            "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,duration",
            "-of", "default=noprint_wrappers=1", str(out_mp4),
        ],
        text=True,
    ).strip()
    print(f"\n[OK] 成片合成与全帧 0 报错解码验收通过: {out_mp4}")
    print(f"     安全区避让: {'PASSED (0 冲突)' if safe_report['passed'] else 'CONFLICT -> 请查 safe_zone_report.json'} (核验圆窗 {safe_report['checked_circle_frames']} 帧)")
    print(f"     16 帧总览: {contact_jpg}")
    print(info)


if __name__ == "__main__":
    main()
