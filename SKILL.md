---
name: ai-koubo-clip
description: 口播短视频 AI 剪辑与高质感动效包装技能（AI剪口播Skill）。输入一段真人口播原片（MP4/MOV）及可选字幕/配图素材，自动完成：10ms 波形谷底切气口防吞字、3 档广播级人声精修（含去尖音温厚男声）、自动配乐与 10 种踩点触觉拟音、小圆窗↔居中圆角大框 0.38s 丝滑变形与平台安全区避让、Chrome+GSAP 手绘批注（红笔划掉/盖章/荧光笔/手绘圈画）、扇形展开/双卡碰撞/重点放大弹窗、聊天气泡与顶部分段进度线、以及动态关键词高亮硬字幕。专注口播剪辑与视觉包装，不负责写稿与做封面。
---

# ai-koubo-clip · AI 剪口播 Skill

本 Skill 专注**竖屏 `9:16`（`1080×1920`, 30fps）口播短视频剪辑与动效包装**。不写口播稿、不做视频封面，把你录好的口播原片直接打磨成节奏紧凑、声音通透、画面高级、不挡平台按钮的成片。

## 8 大招牌能力一览

| 编号 | 能力 | 脚本入口 | 核心效果 |
|---|---|---|---|
| 1 | **10ms 波形谷底切气口防吞字** | `scripts/cut_silence.py` | 按 10ms 真实波形包络找静音谷底，前句尾音多留 `≥120ms` 防吞字，普通停顿压到 `0.06–0.14s` + `30ms` 交叉淡化，自动检测 `>0.30s` 异常断档 |
| 2 | **3 档人声精修与去尖音变声** | `scripts/voice_polish.py` | `clean`（通用广播级去噪润色，默认）/ `warm_male`（基频 `×0.926` 保留共振峰，男声去尖变温厚磁性）/ `custom`（自定义音高倍率），统一 `-16 LUFS` |
| 3 | **自动配乐 + 10 种踩点触觉拟音** | `scripts/mix_audio.py` | 内置 3 首 BGM + 10 种触觉拟音开箱即用；BGM 自动 `-20 dB` + 人声中频挖槽 + 金句位自动压低（Music Drop） |
| 4 | **小圆窗 ↔ 居中大框 0.38s 变形 + 安全区避让** | `scripts/composite_video.py` | 支持右上/左下小圆窗平滑 `0.38s` 变形至居中圆角纵深框（只留头肩胸、裁掉杂乱背景），逐帧校验顶部/右侧按钮栏/底部文案 0 遮挡 |
| 5 | **Chrome + GSAP 手绘批注** | `scripts/render_canvas.cjs` | 零 `npm install`（Node 22 原生直连本机 Chrome）；内置红笔划掉、弹跳盖章、荧光笔擦亮、SVG 手绘椭圆圈画 |
| 6 | **扇形展开 / 双卡碰撞 / 重点放大弹窗** | `templates/motion_kit.js` | 一份 JSON 配置文件驱动：单图扇形炸开、双图旋转碰撞对比、手账纸页、重点放大弹窗与极简步骤卡 |
| 7 | **聊天气泡 + 顶部动态问题与分段进度线** | `templates/motion_kit.js` | 顶部随讲到的段落自动切换问题小标题 + 彩色分段进度线；留白区弹出清爽聊天气泡补充信息 |
| 8 | **动态关键词高亮硬字幕** | `scripts/composite_video.py` | `58–62px` 纯白加粗深描边（无厚重黑底块），重点词/数字进场微弹放大并变色高亮，100% 忠实实际口播 |

---

## 执行工作流（AI Agent 按以下 6 步推进）

> 所有路径以本 Skill 目录为 `<SKILL_DIR>`，当前用户的剪辑输出目录为 `<WORK_DIR>`。

### 第 0 步：环境自检（必跑）

```bash
python3 <SKILL_DIR>/scripts/check_env.py
```

确认 FFmpeg、Python 3（含 `numpy`/`opencv-python` 或 `uv`）、Chrome、Node `≥22` 状态。若启用 `warm_male` / `custom` 变声模式，确保 `uv` 可用（脚本自动通过 `uv run --with praat-parselmouth --with scipy --with numpy` 运行，无需污染系统 Python）。

### 第 1 步：审原片与智能切气口

1. 询问或确认用户提供的口播原片路径、是否需要变声模式（默认 `clean`；男声去尖音选 `warm_male`；女声或保留原音色选 `clean`）、以及是否自带配图/字幕 SRT。
2. 先运行 10ms 波形谷底切气口（**保留原速 1.0x，绝不盲目按 ASR 字尾硬切**）：

```bash
python3 <SKILL_DIR>/scripts/cut_silence.py \
  --input <原片.mp4> \
  --output-dir <WORK_DIR>/step1_cut \
  --tail-pad-ms 130 \
  --max-gap-ms 110 \
  --crossfade-ms 30
```

产出：`cut_video.mp4`（已紧切气口的 30fps 人像视频）、`cut_audio.wav`（对应净声轨）、`cut_report.json`（切点清单与异常断档扫描）。
> 若原片有多次口误重录，先让用户确认保留哪些遍次，或通过 `--keep-ranges` 显式传入保留时间区间再切气口。

### 第 2 步：人声精修 / 变声

```bash
# 模式 A：通用广播级降噪润色（默认，男女声通用）
python3 <SKILL_DIR>/scripts/voice_polish.py \
  --input <WORK_DIR>/step1_cut/cut_audio.wav \
  --output <WORK_DIR>/step2_voice/voice_clean.wav \
  --mode clean

# 模式 B：温厚磁性男声（基频 × 0.926 保留共振峰，去尖音）
uv run --with praat-parselmouth --with scipy --with numpy \
  python <SKILL_DIR>/scripts/voice_polish.py \
  --input <WORK_DIR>/step1_cut/cut_audio.wav \
  --output <WORK_DIR>/step2_voice/voice_warm.wav \
  --mode warm_male
```

### 第 3 步：生成 JSON 视觉分镜与字幕配置

参考 `<SKILL_DIR>/examples/demo_plan.json` 编写 `<WORK_DIR>/plan.json`，定义：
- `theme`：支持一键切换 3 套配色皮肤（`editorial_warm` 暖象牙纸纹+翡翠青+活力琥珀橘+深墨焦点卡，默认 / `mint_clean` 清爽青白 / `amber_studio` 深海蓝橘），也可自定义色值；
- `header`：顶部动态问题章节数组与双色分段进度线开关；
- `scenes`：每一镜的时间区间与组件类型（原创**具象直观表演组件**，说到什么就演什么）：
  - `intro_hook`：0–2.2s 全屏真人顶部吸睛钩子胶囊 + 3 枚青边勾选标签（专攻 2 秒/5 秒留存，搭配 `fullscreen` → `fullscreen_to_circle` 0.38s 丝滑收缩）；
  - `timeline_cut`：深色电影感多轨剪辑台，播放头扫过当场剪掉红色静音气口；
  - `voice_compare`：深色声波对比条动态律动 + 切换瞬间由红变青（配合原声 vs `0.926` 温厚男声对比）；
  - `kinetic_type`：荧光笔横刷擦亮 + 旧词红笔斜划翻牌换新词 + 关键词弹跳盖章；
  - `data_chart`：动态数字压缩/滚动 + 环形百分比仪表盘 + 横向耗时/效率对比条；
  - `flow_diagram`：横向流程卡片接力箭头与树状层级结构连线自动生长；
  - `ui_spotlight`：深色声画控制台 + 鼠标滑动拨开开关 + 周边压暗聚光灯局部 `1.4×` 放大特写 + 步骤勾选；
  - `split_wipe`：原片 vs 成片左右分屏滑块拉幕对比；
  - `annotate_card`：奶油白手账纸页 + 红笔划掉 / 弹跳盖章 / 荧光笔擦亮 / 手绘椭圆圈画；
  - `fan_spread` / `dual_compare` / `focus_popup` / `step_list` / `quote_stage`（扇形展开、双卡碰撞、重点放大弹窗、步骤卡与居中大框金句台）；
- `bubbles`：可选聊天气泡弹窗（指定时间、位置、1 行精简文案）；
- `presenter`：真人出镜时间段（`circle_tr` 右上小圆窗 / `circle_bl` 左下小圆窗 / `morph_to_card` `0.38s` 丝滑展开为居中圆角大框 / `card` 稳定大框 / `hidden` 全屏展示素材不叠窗）；
- `subtitles`：逐句时间戳、忠实原文、以及需要高亮微弹的 `highlights` 关键词列表；
- `audio`：BGM 编号（`01`/`03`/`05` 或自定义路径）、金句骤停区间 `music_drops`、以及 10 种触觉拟音的踩点时间戳 `sfx_cues`。

> **先出 10–15 秒样片再渲整片**：默认先用 `--duration 15` 跑出前 15 秒样片让用户确认画面、声音与构图，确认无误后再渲全片。

### 第 4 步：Chrome + GSAP 逐帧渲染动效底片

```bash
node <SKILL_DIR>/scripts/render_canvas.cjs \
  --plan <WORK_DIR>/plan.json \
  --output <WORK_DIR>/step4_canvas/bg_canvas.mp4 \
  --workers 2
```

无需安装任何 npm 包：脚本调用 Node 22 原生 WebSocket 直连本机 Chrome，并行渲染 1080×1920 30fps 无损级底片。

### 第 5 步：自动混音 + 人像变形合成 + 动态高亮字幕 + 质检

```bash
# 5.1 自动配乐与 10 种拟音混音
python3 <SKILL_DIR>/scripts/mix_audio.py \
  --voice <WORK_DIR>/step2_voice/voice_polished.wav \
  --plan <WORK_DIR>/plan.json \
  --output <WORK_DIR>/step5_final/mix_audio.m4a

# 5.2 人像变形合成 + 安全区避让校验 + 动态高亮硬字幕 + 16 帧验收总览
python3 <SKILL_DIR>/scripts/composite_video.py \
  --plan <WORK_DIR>/plan.json \
  --canvas <WORK_DIR>/step4_canvas/bg_canvas.mp4 \
  --presenter <WORK_DIR>/step1_cut/cut_video.mp4 \
  --audio <WORK_DIR>/step5_final/mix_audio.m4a \
  --output <WORK_DIR>/step5_final/final_video.mp4
```

脚本自动输出：
- `final_video.mp4`（`1080×1920` / 30fps / H.264 + AAC 48kHz / `-16 LUFS`）
- `subtitles.srt` + `subtitles.ass`
- `safe_zone_report.json`（逐帧核验圆窗与保护区/平台按钮栏/字幕区 0 相交）
- `contact_sheet_16.jpg`（4×4 全片 16 帧总览图，方便一眼目视验收）
- 自动执行 `ffmpeg -v error -i final_video.mp4 -f null -` 全帧解码校验。

---

## 质量红线（AI 交付前必查）

1. **防吞字**：严禁跳过 10ms 波形谷底切点直接按文字时间戳硬切；拼接处前后连听无吞字、无重录残音。
2. **防挡脸挡按钮**：小圆窗头部上方留 12%–18% 空间、下巴以下露出颈领，绝不切嘴切下巴；安全区脚本必须报告 `0` 处相交（避开顶部 `y<195`、右侧按钮 `x>900`、底部字幕文案 `y>1460`）。
3. **单主角原则**：同一时刻只有 1 个视觉主体做明显动作，核心大字落定稳住 `≥1.5s`，不堆砌廉价黑底花字。
4. **本地原速输出**：默认按 `1.0x` 原速导出，不在成片里硬写全局加速，把倍速选择权留给发布阶段。
5. **实看再交**：每次交付前必须检查 `contact_sheet_16.jpg` 与首尾关键帧图片，确认无错字、无遮挡、无解码报错。
