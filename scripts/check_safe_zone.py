#!/usr/bin/env python3
"""竖屏 9:16 平台安全区与小圆窗逐帧避让检查（ai-koubo-clip 能力 4）。

默认平台禁区（1080×1920 画布）：
- 顶部状态栏/返回键: [0, 0, 1080, 195]
- 右侧互动按钮列:   [900, 960, 1080, 1650]
- 底部文案与字幕区: [0, 1460, 1080, 1920]
"""
from __future__ import annotations
import csv
import json
import sys

BASE_FORBIDDEN = [
    [0, 0, 1080, 195, "顶部安全区"],
    [900, 960, 1080, 1650, "右侧操作按钮栏"],
    [0, 1460, 1080, 1920, "底部字幕与文案区"],
]


def check_circle_hits(x: float, y: float, d: float, extra_rects: list | None = None) -> list[str]:
    r = d / 2.0
    cx, cy = x + r, y + r
    hits = []
    if d <= 0 or min(x, y) < 0 or x + d > 1080 or y + d > 1920:
        hits.append("圆窗越界")
    for l, t, ri, b, name in BASE_FORBIDDEN + (extra_rects or []):
        dx = max(l - cx, 0.0, cx - ri)
        dy = max(t - cy, 0.0, cy - b)
        if dx * dx + dy * dy < r * r:
            hits.append(name)
    return hits


def check_rows(rows: list[tuple]) -> dict:
    issues: dict[str, list[int]] = {}
    for frame, x, y, d, protected in rows:
        rects = json.loads(protected) if isinstance(protected, str) and protected else (protected or [])
        for tag in check_circle_hits(float(x), float(y), float(d), rects):
            issues.setdefault(tag, []).append(int(frame))
    summary = {
        "checked_circle_frames": len(rows),
        "conflict_count": len(issues),
        "conflicts": {
            tag: {"frames": len(fs), "first_frame": min(fs), "last_frame": max(fs)}
            for tag, fs in issues.items()
        },
        "passed": len(issues) == 0,
    }
    return summary


def main():
    if len(sys.argv) < 2:
        print("用法: python3 check_safe_zone.py circle_qa.csv")
        return 1
    rows = []
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            rows.append((row["frame"], row["x"], row["y"], row["d"], row.get("protected") or "[]"))
    res = check_rows(rows)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
