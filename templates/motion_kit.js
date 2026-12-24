/* ai-koubo-clip Chrome+GSAP 动效套件引擎（JSON 驱动，零硬编码） */
(function () {
  const tl = gsap.timeline({ paused: true, defaults: { ease: "power3.out" } });
  let PLAN = null;
  let CHAPTERS = [];

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  const THEME_PRESETS = {
    editorial_warm: {
      bg: "#FAF7F2",
      accent: "#0A9B96",
      accent_dark: "#077A76",
      accent_soft: "#D3F4F0",
      pop: "#F06428",
      pop_soft: "#FFE4D6",
      ink: "#172024",
    },
    mint_clean: {
      bg: "#F3F6F5",
      accent: "#0ABAB5",
      accent_dark: "#078A85",
      accent_soft: "#C7F5F2",
      pop: "#F06428",
      pop_soft: "#FFE4D6",
      ink: "#141C1E",
    },
    amber_studio: {
      bg: "#FBF6EE",
      accent: "#1B6B93",
      accent_dark: "#134F6D",
      accent_soft: "#D6EEFA",
      pop: "#E85D04",
      pop_soft: "#FFE3CC",
      ink: "#1A1F24",
    },
  };

  function applyTheme(theme = {}) {
    const preset = THEME_PRESETS[theme.preset || "editorial_warm"] || THEME_PRESETS.editorial_warm;
    const merged = { ...preset, ...theme };
    const r = document.documentElement.style;
    if (merged.bg) r.setProperty("--bg", merged.bg);
    if (merged.accent) r.setProperty("--accent", merged.accent);
    if (merged.accent_dark) r.setProperty("--accent-dark", merged.accent_dark);
    if (merged.accent_soft) r.setProperty("--accent-soft", merged.accent_soft);
    if (merged.pop) r.setProperty("--pop", merged.pop);
    if (merged.pop_soft) r.setProperty("--pop-soft", merged.pop_soft);
    if (merged.ink) r.setProperty("--ink", merged.ink);
    if (merged.warn) r.setProperty("--warn", merged.warn);
  }

  function buildHeader(header = {}, duration = 15) {
    const el = document.getElementById("top-header");
    if (!header || !header.enabled || !Array.isArray(header.chapters) || header.chapters.length === 0) {
      el.classList.add("hidden");
      return;
    }
    el.classList.remove("hidden");
    document.getElementById("header-badge").textContent = header.badge || "实战";
    const track = document.getElementById("progress-track");
    track.innerHTML = "";

    CHAPTERS = header.chapters.map((c, idx) => {
      const nextStart = idx + 1 < header.chapters.length ? header.chapters[idx + 1].start : duration;
      const start = Number(c.start || 0);
      const end = Number(c.end || nextStart);
      const seg = document.createElement("div");
      seg.className = "prog-seg";
      seg.style.flex = String(Math.max(0.5, end - start));
      const fill = document.createElement("div");
      fill.className = "prog-fill";
      seg.appendChild(fill);
      track.appendChild(seg);
      return { start, end, title: c.title || "", fill };
    });
  }

  function updateHeader(t) {
    if (!CHAPTERS.length) return;
    let activeIdx = 0;
    for (let i = 0; i < CHAPTERS.length; i++) {
      const ch = CHAPTERS[i];
      if (t >= ch.start - 0.015) activeIdx = i;
      const p = Math.max(0, Math.min(1, (t - ch.start) / Math.max(0.01, ch.end - ch.start)));
      ch.fill.style.width = `${(p * 100).toFixed(2)}%`;
    }
    document.getElementById("header-title").textContent = CHAPTERS[activeIdx].title;
  }

  function showScene(id, at, fade = 0.08) {
    tl.set(`#${id}`, { visibility: "visible" }, at).to(`#${id}`, { opacity: 1, duration: fade }, at);
  }

  function hideScene(id, at) {
    tl.set(`#${id}`, { visibility: "hidden", opacity: 0 }, at);
  }

  function mountAnnotateCard(sc, idx) {
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="annotate-wrap">
        <div class="paper-card" id="${id}_card">
          <div class="paper-kicker">${esc(sc.kicker || "核心批注")}</div>
          <div class="strike-row" id="${id}_row1">
            <span class="strike-text">
              ${esc(sc.strike_text || "旧做法")}
              <svg class="strike-svg" viewBox="0 0 420 44" preserveAspectRatio="none">
                <path id="${id}_strike1" d="M 4 30 Q 210 12 416 14" stroke="#C83E2B" stroke-width="9" stroke-linecap="round" fill="none" stroke-dasharray="460" stroke-dashoffset="460" />
                <path id="${id}_strike2" d="M 14 38 Q 220 24 404 28" stroke="#C83E2B" stroke-width="5" stroke-linecap="round" fill="none" stroke-dasharray="460" stroke-dashoffset="460" />
              </svg>
            </span>
            <span class="stamp-badge" id="${id}_stamp">${esc(sc.stamp_text || "别这么做")}</span>
          </div>
          <div class="focus-line" id="${id}_lead">${esc(sc.lead_text || "关键其实只有一点：")}</div>
          <div class="hl-stage" id="${id}_hlstage">
            <div class="hl-bar" id="${id}_hlbar"></div>
            <div class="hl-text">${esc(sc.highlight_text || "核心重点")}</div>
            <svg class="oval-svg" viewBox="0 0 460 120" preserveAspectRatio="none">
              <path id="${id}_oval" d="M 28 60 C 26 16, 434 10, 434 62 C 434 112, 24 110, 28 56" stroke="var(--accent)" stroke-width="7" stroke-linecap="round" fill="none" stroke-dasharray="1150" stroke-dashoffset="1150" />
            </svg>
          </div>
        </div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    const tStrike = sc.strike_at ?? s + 0.55;
    const tStamp = sc.stamp_at ?? tStrike + 0.25;
    const tLead = sc.lead_at ?? tStamp + 0.35;
    const tHl = sc.highlight_at ?? tLead + 0.30;
    const tOval = sc.oval_at ?? tHl + 0.22;

    showScene(id, s, 0.08);
    tl.fromTo(`#${id}_card`, { scale: 1.12, x: -42, rotation: -3.2, opacity: 0 }, { scale: 1, x: 0, rotation: 0, opacity: 1, duration: 0.55 }, s + 0.02);
    tl.from(`#${id}_row1`, { x: 26, opacity: 0, duration: 0.34 }, s + 0.18);
    tl.to(`#${id}_strike1`, { strokeDashoffset: 0, duration: 0.42, ease: "power2.inOut" }, tStrike);
    tl.to(`#${id}_strike2`, { strokeDashoffset: 0, duration: 0.34, ease: "power2.inOut" }, tStrike + 0.10);
    tl.from(`#${id}_stamp`, { scale: 1.75, opacity: 0, duration: 0.32, ease: "back.out(1.8)" }, tStamp);
    tl.from(`#${id}_lead`, { x: 24, opacity: 0, duration: 0.38 }, tLead);
    tl.from(`#${id}_hlstage`, { scale: 0.78, opacity: 0, duration: 0.40, ease: "back.out(1.4)" }, tHl);
    tl.to(`#${id}_hlbar`, { scaleX: 1, duration: 0.48, ease: "power2.out" }, tHl + 0.08);
    tl.to(`#${id}_oval`, { strokeDashoffset: 0, duration: 0.65, ease: "sine.inOut" }, tOval);
    hideScene(id, e);
  }

  function mountFanSpread(sc, idx) {
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const items = (sc.items || []).slice(0, 5);
    const cardsHtml = items
      .map((it, i) => {
        if (it.image) {
          return `<div class="fan-card ${id}_fc${i}"><img src="${esc(it.image)}" /><div class="fan-card-label">${esc(it.label || "")}</div></div>`;
        }
        return `<div class="fan-card ${id}_fc${i}"><div class="fan-card-solid"><div class="fan-card-num">${esc(it.num || `0${i + 1}`)}</div><div class="fan-card-txt">${esc(it.label || "")}</div></div></div>`;
      })
      .join("");

    const originHtml = sc.origin_image
      ? `<img src="${esc(sc.origin_image)}" />`
      : `<div class="fan-origin-placeholder"><span class="fan-origin-badge">${esc(sc.origin_badge || "一段原片")}</span><div class="fan-origin-title">${esc(sc.origin_title || "原始口播")}</div></div>`;

    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="fan-stage">
        <div class="scene-heading" id="${id}_head">${esc(sc.title || "一套流程自动展开")}</div>
        <div class="fan-arena">
          ${cardsHtml}
          <div class="fan-origin" id="${id}_orig">${originHtml}</div>
          <div class="fan-stamp" id="${id}_stamp">${esc(sc.stamp || "AI 自动包装")}</div>
        </div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    const tSpread = sc.spread_at ?? s + 0.85;
    showScene(id, s, 0.08);
    tl.set(`.${id}_fc0, .${id}_fc1, .${id}_fc2, .${id}_fc3, .${id}_fc4`, { opacity: 0, scale: 0.55, x: 0, y: 80, rotation: 0 }, s);
    tl.set(`#${id}_stamp`, { opacity: 0, scale: 1.45 }, s);
    tl.from(`#${id}_head`, { y: -24, opacity: 0, duration: 0.40 }, s + 0.04);
    tl.fromTo(`#${id}_orig`, { y: -110, scale: 1.15, rotation: -6, opacity: 0 }, { y: 0, scale: 1, rotation: -2, opacity: 1, duration: 0.56 }, s + 0.06);
    tl.to(`#${id}_orig`, { y: 315, scale: 0.62, rotation: 0, duration: 0.52, ease: "power3.inOut" }, tSpread);

    const presets = [
      { x: -305, y: 55, r: -20, sc: 0.86 },
      { x: -158, y: -6, r: -10, sc: 0.94 },
      { x: 0, y: -34, r: 0, sc: 1.00 },
      { x: 158, y: -6, r: 10, sc: 0.94 },
      { x: 305, y: 55, r: 20, sc: 0.86 },
    ];
    const startOffset = Math.floor((5 - items.length) / 2);
    items.forEach((_, i) => {
      const f = presets[startOffset + i] || presets[2];
      tl.to(`.${id}_fc${i}`, { opacity: 1, x: f.x, y: f.y, rotation: f.r, scale: f.sc, duration: 0.62, ease: "back.out(1.25)" }, tSpread + 0.08 + i * 0.055);
    });
    tl.to(`#${id}_stamp`, { opacity: 1, scale: 1, duration: 0.38, ease: "back.out(1.6)" }, tSpread + 0.34);
    hideScene(id, e);
  }

  function mountDualCompare(sc, idx) {
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const L = sc.left || {};
    const R = sc.right || {};
    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="dual-stage">
        <div class="dual-top" id="${id}_top">
          <div class="scene-heading">${esc(sc.title || "前后直接对比")}</div>
        </div>
        <div class="dual-grid">
          <div class="dual-card left-card" id="${id}_left">
            <span class="dual-tag">${esc(L.tag || "剪辑前")}</span>
            <div class="dual-metric">${esc(L.metric || "2小时")}</div>
            <div class="dual-desc">${esc(L.desc || "")}</div>
          </div>
          <div class="dual-card right-card" id="${id}_right">
            <span class="dual-tag">${esc(R.tag || "AI 剪完")}</span>
            <div class="dual-metric">${esc(R.metric || "几分钟")}</div>
            <div class="dual-desc">${esc(R.desc || "")}</div>
          </div>
        </div>
        ${sc.footnote ? `<div class="dual-foot" id="${id}_foot">${esc(sc.footnote)}</div>` : ""}
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    const tPulse = sc.pulse_at ?? s + 1.05;
    showScene(id, s, 0.08);
    tl.from(`#${id}_top`, { y: -24, opacity: 0, duration: 0.38 }, s + 0.04);
    tl.fromTo(`#${id}_left`, { x: -460, rotation: -12, opacity: 0 }, { x: 0, rotation: -2.2, opacity: 1, duration: 0.56 }, s + 0.08);
    tl.fromTo(`#${id}_right`, { x: 460, rotation: 12, opacity: 0 }, { x: 0, rotation: 2.2, opacity: 1, duration: 0.56 }, s + 0.32);
    tl.to(`#${id}_left`, { opacity: 0.55, scale: 0.96, duration: 0.36 }, tPulse);
    tl.to(`#${id}_right`, { scale: 1.05, rotation: 0, duration: 0.38, ease: "back.out(1.6)" }, tPulse);
    if (sc.footnote) {
      tl.from(`#${id}_foot`, { x: 40, opacity: 0, duration: 0.42 }, tPulse + 0.14);
    }
    hideScene(id, e);
  }

  function mountFocusPopup(sc, idx) {
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="popup-stage">
        <div class="scene-heading" id="${id}_head">${esc(sc.title || "")}</div>
        <div class="popup-panel" id="${id}_panel">
          <div class="popup-sub">${esc(sc.subtitle || "")}</div>
          <div class="popup-callout" id="${id}_callout">
            <span class="popup-callout-label">${esc(sc.callout_badge || "重点放大")}</span>
            <div class="popup-callout-big">${esc(sc.callout_big || "")}</div>
            <div class="popup-callout-note">${esc(sc.callout_note || "")}</div>
          </div>
        </div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    const tPop = sc.popup_at ?? s + 0.55;
    showScene(id, s, 0.08);
    tl.from(`#${id}_head`, { y: -20, opacity: 0, duration: 0.38 }, s + 0.03);
    tl.from(`#${id}_panel`, { y: 36, opacity: 0, duration: 0.44 }, s + 0.12);
    tl.from(`#${id}_callout`, { y: 70, scale: 0.88, opacity: 0, duration: 0.42, ease: "back.out(1.5)" }, tPop);
    hideScene(id, e);
  }

  function mountStepList(sc, idx) {
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const steps = sc.steps || [];
    const itemsHtml = steps
      .map(
        (st, i) => `
      <div class="step-item" id="${id}_st${i}">
        <div class="step-num">${esc(st.num || i + 1)}</div>
        <div class="step-txt">${esc(st.text || "")}</div>
      </div>`
      )
      .join("");

    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="step-stage">
        <div class="step-card" id="${id}_card">
          <div class="paper-kicker">${esc(sc.title || "操作步骤")}</div>
          ${itemsHtml}
        </div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    showScene(id, s, 0.08);
    tl.from(`#${id}_card`, { y: 40, opacity: 0, duration: 0.45 }, s + 0.03);
    steps.forEach((st, i) => {
      const at = st.at ?? s + 0.25 + i * 0.45;
      tl.from(`#${id}_st${i}`, { x: -34, opacity: 0, duration: 0.40 }, at);
    });
    hideScene(id, e);
  }

  function mountQuoteStage(sc, idx) {
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="quote-top" id="${id}_top">
        ${sc.badge ? `<span class="scene-eyebrow">${esc(sc.badge)}</span>` : ""}
        ${sc.top_title ? `<div class="scene-heading" style="margin-top:16px">${esc(sc.top_title)}</div>` : ""}
      </div>
      <div class="quote-foot" id="${id}_foot">
        <div class="quote-foot-txt">${esc(sc.quote || "")}</div>
        <svg class="quote-wave-svg" viewBox="0 0 560 22" preserveAspectRatio="none">
          <path id="${id}_wave" d="M 8 12 Q 140 2 280 12 T 552 12" stroke="var(--accent)" stroke-width="8" stroke-linecap="round" fill="none" stroke-dasharray="600" stroke-dashoffset="600" />
        </svg>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    const tQuote = sc.quote_at ?? s + 0.35;
    showScene(id, s, 0.06);
    tl.from(`#${id}_top`, { y: -24, opacity: 0, duration: 0.40 }, s + 0.05);
    tl.from(`#${id}_foot`, { y: 26, opacity: 0, duration: 0.42 }, tQuote);
    tl.to(`#${id}_wave`, { strokeDashoffset: 0, duration: 0.56, ease: "power2.inOut" }, tQuote + 0.14);
    hideScene(id, e);
  }

  function mountBubbles(bubbles = []) {
    const layer = document.getElementById("bubble-layer");
    bubbles.forEach((b, i) => {
      const id = `bub_${i}`;
      const el = document.createElement("div");
      el.className = "chat-bubble";
      el.id = id;
      el.style.left = `${b.x ?? 86}px`;
      el.style.top = `${b.y ?? 1040}px`;
      el.innerHTML = `<span class="bubble-pill">${esc(b.tag || "提示")}</span><span>${esc(b.text || "")}</span>`;
      layer.appendChild(el);
      const s = Number(b.start || 0);
      const e = Number(b.end || s + 2.5);
      tl.set(`#${id}`, { visibility: "visible" }, s);
      tl.fromTo(`#${id}`, { y: 22, scale: 0.92, opacity: 0 }, { y: 0, scale: 1, opacity: 1, duration: 0.32, ease: "back.out(1.6)" }, s);
      tl.to(`#${id}`, { y: -12, opacity: 0, duration: 0.24 }, Math.max(s + 0.4, e - 0.24));
      tl.set(`#${id}`, { visibility: "hidden" }, e);
    });
  }

  // ===== V2 超直观具象组件 =====

  function mountTimelineCut(sc, idx) {
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const heights = [26, 44, 52, 34, 8, 6, 7, 8, 40, 56, 48, 32, 7, 6, 8, 50, 44, 36, 28, 7, 6, 7, 46, 54, 40, 30, 8, 6, 44, 50, 38, 26];
    const barsHtml = heights
      .map((h, i) => {
        const isSil = h <= 10;
        return `<span class="tl-bar ${isSil ? `silence ${id}_sil` : ""}" style="height:${h}px"></span>`;
      })
      .join("");
    const chips = (sc.chips || ["切气口防吞字", "自动对字幕", "自动配音效"])
      .map((c, i) => `<span class="tl-chip" id="${id}_chip${i}">✓ ${esc(c)}</span>`)
      .join("");

    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="tl-stage">
        <div class="scene-heading" id="${id}_head" style="margin-bottom:28px">${esc(sc.title || "只录一口播，剩下全交给 AI")}</div>
        <div class="tl-window" id="${id}_win">
          <div class="tl-topbar">
            <div class="tl-dots"><span class="tl-dot r"></span><span class="tl-dot y"></span><span class="tl-dot g"></span></div>
            <div class="tl-clock" id="${id}_clock">AI 时间线 · 00:00.00</div>
          </div>
          <div class="tl-tracks">
            <div class="tl-row"><span class="tl-label">转场</span><div class="tl-lane"><div class="tl-clip c-blue ${id}_clip" style="width:110px;margin-left:80px"></div><div class="tl-clip c-blue ${id}_clip" style="width:140px;margin-left:120px"></div></div></div>
            <div class="tl-row"><span class="tl-label">配乐</span><div class="tl-lane"><div class="tl-clip c-gold ${id}_clip" style="width:94%"></div></div></div>
            <div class="tl-row"><span class="tl-label">动效</span><div class="tl-lane"><div class="tl-clip c-pop ${id}_clip" style="width:180px"></div><div class="tl-clip c-pop ${id}_clip" style="width:210px;margin-left:20px"></div><div class="tl-clip c-pop ${id}_clip" style="width:170px;margin-left:18px"></div></div></div>
            <div class="tl-row"><span class="tl-label">字幕</span><div class="tl-lane"><div class="tl-clip c-teal ${id}_clip" style="width:150px"></div><div class="tl-clip c-teal ${id}_clip" style="width:175px"></div><div class="tl-clip c-teal ${id}_clip" style="width:160px"></div><div class="tl-clip c-teal ${id}_clip" style="width:140px"></div></div></div>
            <div class="tl-row"><span class="tl-label">口播</span><div class="tl-wave-lane">${barsHtml}</div></div>
          </div>
          <div class="tl-playhead" id="${id}_headbar"></div>
        </div>
        <div class="tl-badge-row">${chips}</div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    const cutAt = sc.cut_at ?? s + 0.9;
    showScene(id, s, 0.08);
    tl.from(`#${id}_head`, { y: -20, opacity: 0, duration: 0.35 }, s + 0.02);
    tl.from(`#${id}_win`, { y: 36, scale: 0.95, opacity: 0, duration: 0.45 }, s + 0.08);
    tl.from(`.${id}_clip`, { scaleX: 0, transformOrigin: "left center", duration: 0.42, stagger: 0.06 }, s + 0.35);
    // 播放头扫过同时红静音块被剪掉收紧！
    tl.to(`#${id}_headbar`, { x: 740, duration: Math.max(1.2, e - s - 0.5), ease: "none" }, s + 0.35);
    tl.to(`.${id}_sil`, { width: 0, margin: 0, opacity: 0, duration: 0.45, ease: "power2.inOut", stagger: 0.03 }, cutAt);
    (sc.chips || ["", "", ""]).forEach((_, i) => {
      tl.from(`#${id}_chip${i}`, { y: 24, scale: 0.85, opacity: 0, duration: 0.35, ease: "back.out(1.6)" }, cutAt + 0.25 + i * 0.22);
    });
    hideScene(id, e);
  }

  function mountVoiceCompare(sc, idx) {
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const sw = sc.switch_at ?? (s + e) / 2;
    const barCount = 24;
    const bars = Array.from({ length: barCount }, (_, i) => {
      const h = 38 + Math.round(Math.abs(Math.sin(i * 0.72 + 0.5)) * 120);
      return `<div class="vc-bar ${id}_vbar" data-i="${i}" style="height:${h}px"></div>`;
    }).join("");

    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="vc-stage">
        <div class="vc-box" id="${id}_box">
          <div class="vc-status-row">
            <span class="vc-pill raw" id="${id}_raw">${esc(sc.raw_label || "未调音原声 · 偏尖发干")}</span>
            <span class="vc-pill pro" id="${id}_pro" style="opacity:0.28">${esc(sc.pro_label || "AI 温厚版 · 0.926")}</span>
          </div>
          <div class="vc-meter">${bars}</div>
          <div class="vc-caption" id="${id}_cap">${esc(sc.raw_caption || "听一下原本偏尖的原声")}</div>
        </div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    showScene(id, s, 0.06);
    tl.from(`#${id}_box`, { y: 36, opacity: 0, duration: 0.42 }, s + 0.02);
    // 波形律动 + 切换瞬间整体由红变青并沉稳化
    for (let k = 0; k < barCount; k++) {
      tl.to(`.${id}_vbar:nth-child(${k + 1})`, {
        scaleY: 0.45 + (k % 3) * 0.35,
        duration: 0.22,
        repeat: Math.max(2, Math.floor((e - s) / 0.22)),
        yoyo: true,
        ease: "sine.inOut",
      }, s + (k % 5) * 0.04);
    }
    tl.to(`#${id}_raw`, { opacity: 0.28, scale: 0.95, duration: 0.25 }, sw);
    tl.to(`#${id}_pro`, { opacity: 1, scale: 1.06, duration: 0.30, ease: "back.out(1.7)" }, sw);
    tl.to(`.${id}_vbar`, { backgroundColor: "#0ABAB5", duration: 0.25 }, sw);
    tl.call(() => {}, [], sw);
    // 用自定义时间钩子切换文案
    if (!window.__customUpdaters) window.__customUpdaters = [];
    window.__customUpdaters.push((t) => {
      const cap = document.getElementById(`${id}_cap`);
      if (cap) cap.textContent = t >= sw ? (sc.pro_caption || "AI 降噪 + 去尖音温厚磁性版") : (sc.raw_caption || "听一下原本偏尖的原声");
    });
    hideScene(id, e);
  }

  function mountKineticType(sc, idx) {
    // 原创 3 大直观字效：01 荧光笔横刷擦亮 / 02 旧词红笔划掉+翻牌换新词 / 03 关键词弹跳盖章
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const sweepTxt = sc.sweep_text || "重点一刷就亮";
    const oldTxt = sc.old_text || "废话连篇";
    const newTxt = sc.new_text || "直给重点";
    const stampWord = sc.stamp_word || "核心结论";
    const stampSeal = sc.stamp_seal || "拍板盖章";

    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="kt-stage">
        <div class="kt-block" id="${id}_b1">
          <div class="kt-tag">01 荧光笔擦亮</div>
          <div>
            <span class="kt-sweep-wrap">
              <span class="kt-sweep-bar" id="${id}_swbar"></span>
              <span class="kt-sweep-txt">${esc(sweepTxt)}</span>
            </span>
          </div>
        </div>
        <div class="kt-block" id="${id}_b2">
          <div class="kt-tag">02 划掉翻牌换词</div>
          <div class="kt-flip-row">
            <span class="kt-old-wrap">
              ${esc(oldTxt)}
              <svg class="kt-strike-svg" viewBox="0 0 260 36" preserveAspectRatio="none">
                <path id="${id}_st1" d="M 4 24 Q 130 10 256 12" stroke="#D64032" stroke-width="8" stroke-linecap="round" fill="none" stroke-dasharray="300" stroke-dashoffset="300"/>
              </svg>
            </span>
            <span class="kt-arrow" id="${id}_arr">→</span>
            <span class="kt-new-card" id="${id}_new">${esc(newTxt)}</span>
          </div>
        </div>
        <div class="kt-block dark" id="${id}_b3">
          <div class="kt-tag">03 关键词盖章 & 手绘圈画</div>
          <div class="kt-stamp-row">
            <span class="kt-stamp-word-wrap">
              <span class="kt-stamp-word" id="${id}_sword">${esc(stampWord)}</span>
              <svg class="kt-oval-svg" viewBox="0 0 360 110" preserveAspectRatio="none">
                <path id="${id}_oval" d="M 20 55 C 18 14, 342 10, 342 56 C 342 100, 18 100, 20 52" stroke="#1CE0D8" stroke-width="7" stroke-linecap="round" fill="none" stroke-dasharray="920" stroke-dashoffset="920"/>
              </svg>
            </span>
            <span class="kt-stamp-seal" id="${id}_sseal">${esc(stampSeal)}</span>
          </div>
        </div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    const at1 = sc.sweep_at ?? s + 0.18;
    const at2 = sc.flip_at ?? s + 1.05;
    const at3 = sc.stamp_at ?? s + 1.95;
    const atOval = sc.oval_at ?? null;

    showScene(id, s, 0.06);
    tl.from(`#${id}_b1`, { y: 26, opacity: 0, duration: 0.30 }, s + 0.02);
    tl.to(`#${id}_swbar`, { scaleX: 1, duration: 0.52, ease: "power2.out" }, at1);

    tl.from(`#${id}_b2`, { y: 26, opacity: 0, duration: 0.30 }, at2 - 0.14);
    tl.to(`#${id}_st1`, { strokeDashoffset: 0, duration: 0.38, ease: "power2.inOut" }, at2);
    tl.from(`#${id}_arr`, { x: -18, opacity: 0, duration: 0.24 }, at2 + 0.22);
    tl.fromTo(`#${id}_new`, { scaleX: 0.1, rotationY: 70, opacity: 0 }, { scaleX: 1, rotationY: 0, opacity: 1, duration: 0.42, ease: "back.out(1.6)" }, at2 + 0.32);

    tl.from(`#${id}_b3`, { y: 26, opacity: 0, duration: 0.28 }, at3 - 0.10);
    tl.from(`#${id}_sword`, { scale: 0.85, opacity: 0, duration: 0.30 }, at3);
    tl.fromTo(`#${id}_sseal`, { scale: 2.1, rotation: -22, opacity: 0 }, { scale: 1, rotation: -8, opacity: 1, duration: 0.36, ease: "back.out(1.9)" }, at3 + 0.20);
    if (atOval !== null) {
      tl.to(`#${id}_oval`, { strokeDashoffset: 0, duration: 0.62, ease: "sine.inOut" }, atOval);
    }
    hideScene(id, e);
  }

  function mountDataChart(sc, idx) {
    // 原创动态耗时压缩 + 环形效率仪表（告别枯燥两根柱子）
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const startVal = Number(sc.from_num ?? 120);
    const endVal = Number(sc.to_num ?? 15);
    const unit = sc.unit || "分钟";
    const pctTarget = Number(sc.ring_pct ?? 87);
    const circ = 2 * Math.PI * 92; // r=92 -> ~578

    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="dc-stage">
        <div class="dc-card" id="${id}_card">
          <div class="dc-top-flex">
            <div>
              <div class="dc-quote-bar">${esc(sc.quote || "单条口播后期耗时")}</div>
              <div class="dc-big-num"><span id="${id}_num">${startVal}</span><span style="font-size:44px;margin-left:6px">${esc(unit)}</span></div>
              <div class="dc-big-sub">${esc(sc.sub_note || "从手动 2 小时压到 AI 15 分钟")}</div>
            </div>
            <div class="dc-ring-wrap">
              <svg class="dc-ring-svg" viewBox="0 0 230 230">
                <circle cx="115" cy="115" r="92" stroke="#EDE9E1" stroke-width="22" fill="none"/>
                <circle id="${id}_ring" cx="115" cy="115" r="92" stroke="var(--pop)" stroke-width="22" stroke-linecap="round" fill="none" stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${circ.toFixed(1)}"/>
              </svg>
              <div class="dc-ring-center">
                <div class="dc-ring-pct" id="${id}_pct">0%</div>
                <div class="dc-ring-lbl">${esc(sc.ring_label || "时间省下")}</div>
              </div>
            </div>
          </div>
          <div class="dc-hbar-group">
            <div class="dc-hbar-row">
              <div class="dc-hbar-meta"><span>${esc(sc.before_label || "手动精剪")}</span><span style="color:var(--muted)">${esc(sc.before_val || "120 分钟")}</span></div>
              <div class="dc-hbar-track"><div class="dc-hbar-fill before" id="${id}_hb1" style="width:96%"></div></div>
            </div>
            <div class="dc-hbar-row">
              <div class="dc-hbar-meta"><span style="color:var(--accent-dark)">${esc(sc.after_label || "AI 剪口播")}</span><span style="color:var(--pop)">${esc(sc.after_val || "15 分钟 · 提效 8 倍")}</span></div>
              <div class="dc-hbar-track"><div class="dc-hbar-fill after" id="${id}_hb2" style="width:${Number(sc.after_pct ?? 18)}%"></div></div>
            </div>
          </div>
        </div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    const animAt = sc.grow_at ?? s + 0.35;
    showScene(id, s, 0.08);
    tl.from(`#${id}_card`, { y: 32, opacity: 0, duration: 0.40 }, s + 0.02);
    tl.fromTo(`#${id}_hb1`, { scaleX: 0 }, { scaleX: 1, duration: 0.55, ease: "power2.out" }, animAt);
    tl.fromTo(`#${id}_hb2`, { scaleX: 0 }, { scaleX: 1, duration: 0.65, ease: "back.out(1.2)" }, animAt + 0.32);
    tl.to(`#${id}_ring`, { strokeDashoffset: circ * (1 - pctTarget / 100), duration: 1.05, ease: "power3.out" }, animAt + 0.15);

    if (!window.__customUpdaters) window.__customUpdaters = [];
    window.__customUpdaters.push((t) => {
      const numEl = document.getElementById(`${id}_num`);
      const pctEl = document.getElementById(`${id}_pct`);
      if (!numEl || !pctEl) return;
      const p = Math.max(0, Math.min(1, (t - animAt) / 1.05));
      const eased = 1 - Math.pow(1 - p, 3);
      numEl.textContent = String(Math.round(startVal + (endVal - startVal) * eased));
      pctEl.textContent = `${Math.round(pctTarget * eased)}%`;
    });
    hideScene(id, e);
  }

  function mountFlowDiagram(sc, idx) {
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const flow = sc.flow || ["录口播", "AI 剪辑", "直接出片"];
    const rootTxt = sc.tree_root || "一套口播剪辑";
    const children = sc.tree_children || ["波形切气口", "人声精修", "动效字幕"];

    const flowHtml = flow
      .map((n, i) => {
        const node = `<div class="fd-node ${i === 1 ? "primary" : ""}" id="${id}_fn${i}">${esc(n)}</div>`;
        const arr = i < flow.length - 1
          ? `<svg class="fd-arrow-svg" viewBox="0 0 78 36"><path id="${id}_fa${i}" d="M 4 18 L 68 18 M 56 8 L 70 18 L 56 28" stroke="var(--accent)" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" fill="none" stroke-dasharray="120" stroke-dashoffset="120"/></svg>`
          : "";
        return node + arr;
      })
      .join("");

    const childrenHtml = children.map((c, i) => `<div class="fd-node" id="${id}_tc${i}">${esc(c)}</div>`).join("");

    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="fd-stage">
        <div class="fd-card" id="${id}_card">
          <div class="fd-sec-title">01 流程自动生长</div>
          <div class="fd-flow-row">${flowHtml}</div>
          <div class="fd-sec-title">02 层级结构图</div>
          <div class="fd-tree-wrap">
            <div class="fd-node primary fd-tree-root" id="${id}_tr">${esc(rootTxt)}</div>
            <svg class="fd-tree-svg" viewBox="0 0 860 90" preserveAspectRatio="none">
              <path id="${id}_tl0" d="M 430 0 L 430 42 L 135 42 L 135 88" stroke="var(--accent)" stroke-width="5" fill="none" stroke-dasharray="480" stroke-dashoffset="480"/>
              <path id="${id}_tl1" d="M 430 0 L 430 88" stroke="var(--accent)" stroke-width="5" fill="none" stroke-dasharray="120" stroke-dashoffset="120"/>
              <path id="${id}_tl2" d="M 430 0 L 430 42 L 725 42 L 725 88" stroke="var(--accent)" stroke-width="5" fill="none" stroke-dasharray="480" stroke-dashoffset="480"/>
            </svg>
            <div class="fd-tree-children">${childrenHtml}</div>
          </div>
        </div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    const treeAt = sc.tree_at ?? s + 1.15;
    showScene(id, s, 0.08);
    tl.from(`#${id}_card`, { y: 30, opacity: 0, duration: 0.38 }, s + 0.02);
    flow.forEach((_, i) => {
      tl.from(`#${id}_fn${i}`, { scale: 0.75, opacity: 0, duration: 0.32, ease: "back.out(1.6)" }, s + 0.16 + i * 0.28);
      if (i < flow.length - 1) {
        tl.to(`#${id}_fa${i}`, { strokeDashoffset: 0, duration: 0.28 }, s + 0.32 + i * 0.28);
      }
    });
    tl.from(`#${id}_tr`, { scale: 0.78, opacity: 0, duration: 0.34, ease: "back.out(1.5)" }, treeAt);
    [0, 1, 2].forEach((i) => {
      tl.to(`#${id}_tl${i}`, { strokeDashoffset: 0, duration: 0.38 }, treeAt + 0.22 + i * 0.08);
      tl.from(`#${id}_tc${i}`, { y: 24, opacity: 0, duration: 0.34, ease: "back.out(1.4)" }, treeAt + 0.42 + i * 0.12);
    });
    hideScene(id, e);
  }

  function mountUiSpotlight(sc, idx) {
    // 原创深色声画控制台 + 鼠标滑动拨动开关 + 聚光灯局部 1.55x 放大特写
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const steps = sc.steps || ["自动识别气口", "打开去尖音 0.926", "局部聚光特写"];
    const chkHtml = steps
      .map((st, i) => `<div class="ui-chk-item" id="${id}_chk${i}"><span class="ui-chk-dot">✓</span><span>${esc(st)}</span></div>`)
      .join("");

    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="ui-stage">
        <div class="ui-frame" id="${id}_frame">
          <div class="ui-zoom-inner" id="${id}_zoom">
            <div class="ui-bar">
              <div class="tl-dots"><span class="tl-dot r"></span><span class="tl-dot y"></span><span class="tl-dot g"></span></div>
              <div class="ui-title">${esc(sc.window_title || "AI 声画精修控制台")}</div>
            </div>
            <div class="ui-console-body">
              <div class="ui-switch-card" id="${id}_sw1">
                <div>
                  <div class="ui-sw-title">${esc(sc.item1_title || "波形防吞字切气口")}</div>
                  <div class="ui-sw-sub">${esc(sc.item1_sub || "句尾自动保留余量 · 0 异常断档")}</div>
                </div>
                <div class="ui-toggle" id="${id}_tg1" style="background:#0A9B96"><div class="ui-toggle-knob" style="transform:translateX(44px)"></div></div>
              </div>
              <div class="ui-switch-card" id="${id}_sw2">
                <div>
                  <div class="ui-sw-title">${esc(sc.item2_title || "温厚磁性人声精修")}</div>
                  <div class="ui-sw-sub">${esc(sc.item2_sub || "去尖音 0.926 · 保留原声特征 · -16 LUFS")}</div>
                </div>
                <div class="ui-toggle" id="${id}_tg2"><div class="ui-toggle-knob" id="${id}_kb2"></div></div>
              </div>
              <div class="ui-switch-card" id="${id}_sw3">
                <div>
                  <div class="ui-sw-title">${esc(sc.item3_title || "平台安全区自动避让")}</div>
                  <div class="ui-sw-sub">${esc(sc.item3_sub || "逐帧防挡右侧按钮与底部字幕")}</div>
                </div>
                <div class="ui-toggle" style="background:#0A9B96"><div class="ui-toggle-knob" style="transform:translateX(44px)"></div></div>
              </div>
            </div>
            <svg class="ui-cursor" id="${id}_cur" viewBox="0 0 36 36">
              <path d="M 4 3 L 4 29 L 11 22 L 17 33 L 22 30 L 16 19 L 27 19 Z" fill="#FFFFFF" stroke="#161F22" stroke-width="2.5" stroke-linejoin="round"/>
            </svg>
            <div class="ui-ripple" id="${id}_rip"></div>
          </div>
        </div>
        <div class="ui-checklist" id="${id}_list">${chkHtml}</div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    const clickAt = sc.click_at ?? s + 0.85;
    const zoomAt = sc.zoom_at ?? clickAt + 0.25;
    showScene(id, s, 0.08);
    tl.from(`#${id}_frame`, { y: 36, opacity: 0, duration: 0.40 }, s + 0.02);
    tl.from(`#${id}_list`, { x: 30, opacity: 0, duration: 0.36 }, s + 0.18);
    // 鼠标滑向第二栏开关 -> 拨开变橘青亮起 -> 其余压暗 + 局部聚光放大 1.48x
    tl.to(`#${id}_cur`, { x: 635, y: 175, duration: 0.58, ease: "power2.inOut" }, s + 0.24);
    tl.fromTo(`#${id}_rip`, { scale: 0.3, opacity: 0.95 }, { scale: 2.3, opacity: 0, duration: 0.44 }, clickAt);
    tl.to(`#${id}_tg2`, { backgroundColor: "#F06428", duration: 0.22 }, clickAt);
    tl.to(`#${id}_kb2`, { x: 44, duration: 0.24, ease: "back.out(1.7)" }, clickAt);
    tl.to(`#${id}_sw2`, { backgroundColor: "rgba(10, 155, 150, 0.24)", borderColor: "#1CE0D8", duration: 0.25 }, clickAt);
    tl.to(`#${id}_sw1, #${id}_sw3`, { opacity: 0.28, duration: 0.32 }, zoomAt);
    tl.to(`#${id}_zoom`, { scale: 1.22, y: -14, duration: 0.58, ease: "power3.inOut" }, zoomAt);
    steps.forEach((_, i) => {
      tl.from(`#${id}_chk${i}`, { x: -20, opacity: 0.25, duration: 0.28 }, s + 0.30 + i * 0.42);
    });
    hideScene(id, e);
  }

  function mountSplitWipe(sc, idx) {
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;
    div.innerHTML = `
      <div class="sw-stage">
        <div class="scene-heading" id="${id}_head" style="margin-bottom:26px">${esc(sc.title || "一秒拉出前后对比")}</div>
        <div class="sw-frame" id="${id}_frame">
          <div class="sw-pane before">
            <div class="sw-big">${esc(sc.before_big || "素颜原片")}</div>
            <div class="sw-list">${esc(sc.before_desc || "气口卡顿 · 声音发尖 · 白墙死屏")}</div>
          </div>
          <div class="sw-pane after" id="${id}_after">
            <div class="sw-big" style="color:var(--accent-dark)">${esc(sc.after_big || "AI 精剪成片")}</div>
            <div class="sw-list">${esc(sc.after_desc || "防吞字 · 温厚男声 · 手绘动效字幕")}</div>
          </div>
          <span class="sw-tag left">${esc(sc.before_tag || "原片")}</span>
          <span class="sw-tag right">${esc(sc.after_tag || "成片")}</span>
          <div class="sw-divider" id="${id}_div"><div class="sw-handle">‹ ›</div></div>
        </div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    showScene(id, s, 0.06);
    tl.from(`#${id}_head`, { y: -20, opacity: 0, duration: 0.35 }, s + 0.02);
    tl.from(`#${id}_frame`, { scale: 0.94, opacity: 0, duration: 0.40 }, s + 0.06);

    const wipeStart = sc.wipe_at ?? s + 0.45;
    const wipeDur = Math.max(0.9, (e - wipeStart) * 0.72);
    if (!window.__customUpdaters) window.__customUpdaters = [];
    window.__customUpdaters.push((t) => {
      const afterEl = document.getElementById(`${id}_after`);
      const divEl = document.getElementById(`${id}_div`);
      if (!afterEl || !divEl) return;
      // 滑块从 82% 顺滑推到 16%，展示“原片瞬间变成片”
      const p = Math.max(0, Math.min(1, (t - wipeStart) / wipeDur));
      const smooth = p * p * (3 - 2 * p);
      const pct = 82 - smooth * 66;
      afterEl.style.clipPath = `inset(0 0 0 ${pct.toFixed(2)}%)`;
      divEl.style.left = `${pct.toFixed(2)}%`;
    });
    hideScene(id, e);
  }

  function mountIntroHook(sc, idx) {
    // 0-1.6s 全屏真人顶部高反差吸睛钩子层（支持大标题 + 红笔划掉翻牌反差，位于 y=195..475 绝不挡脸）
    const id = `sc_${idx}`;
    const s = sc.start, e = sc.end;
    const div = document.createElement("section");
    div.className = "scene";
    div.id = id;

    if (sc.strike_old && sc.flip_new) {
      div.innerHTML = `
        <div class="ih-top">
          <div class="ih-pill big" id="${id}_pill">${esc(sc.headline || "这条片子 · 全是 AI 剪的")}</div>
          <div class="ih-flip-card" id="${id}_fcard">
            <span class="ih-old">
              ${esc(sc.strike_old)}
              <svg class="ih-strike-svg" viewBox="0 0 240 36" preserveAspectRatio="none">
                <path id="${id}_st" d="M 4 24 Q 120 8 236 14" stroke="#FF5A4E" stroke-width="9" stroke-linecap="round" fill="none" stroke-dasharray="280" stroke-dashoffset="280"/>
              </svg>
            </span>
            <span class="ih-arrow" id="${id}_arr">→</span>
            <span class="ih-new" id="${id}_new">${esc(sc.flip_new)}</span>
          </div>
        </div>`;
      document.getElementById("scene-layer").appendChild(div);
      showScene(id, s, 0.01);
      tl.from(`#${id}_pill`, { y: -26, scale: 0.88, opacity: 0, duration: 0.28, ease: "back.out(1.7)" }, s + 0.01);
      tl.from(`#${id}_fcard`, { y: 18, scale: 0.90, opacity: 0, duration: 0.26, ease: "back.out(1.5)" }, s + 0.14);
      tl.to(`#${id}_st`, { strokeDashoffset: 0, duration: 0.30, ease: "power2.inOut" }, s + 0.36);
      tl.from(`#${id}_arr`, { x: -12, opacity: 0, duration: 0.20 }, s + 0.50);
      tl.fromTo(`#${id}_new`, { scaleX: 0.2, opacity: 0 }, { scaleX: 1, opacity: 1, duration: 0.32, ease: "back.out(1.8)" }, s + 0.56);
      hideScene(id, e);
      return;
    }

    const chips = (sc.chips || ["自动剪气口", "原创动效", "AI 调音"])
      .map((c, i) => `<span class="ih-chip" id="${id}_ch${i}">✓ ${esc(c)}</span>`)
      .join("");
    div.innerHTML = `
      <div class="ih-top">
        <div class="ih-pill" id="${id}_pill">${esc(sc.headline || "这条片子 · 全是 AI 剪的")}</div>
        <div class="ih-chips">${chips}</div>
      </div>`;
    document.getElementById("scene-layer").appendChild(div);

    showScene(id, s, 0.01);
    tl.from(`#${id}_pill`, { y: -32, scale: 0.84, opacity: 0, duration: 0.34, ease: "back.out(1.7)" }, s + 0.02);
    (sc.chips || ["", "", ""]).forEach((_, i) => {
      tl.from(`#${id}_ch${i}`, { y: 18, scale: 0.78, opacity: 0, duration: 0.28, ease: "back.out(1.6)" }, s + 0.35 + i * 0.24);
    });
    hideScene(id, e);
  }

  window.__initPlan = function (plan) {
    PLAN = plan;
    window.__customUpdaters = [];
    applyTheme(plan.theme || {});
    buildHeader(plan.header || {}, Number(plan.duration || 15));

    (plan.scenes || []).forEach((sc, idx) => {
      switch (sc.type) {
        case "intro_hook": mountIntroHook(sc, idx); break;
        case "timeline_cut": mountTimelineCut(sc, idx); break;
        case "voice_compare": mountVoiceCompare(sc, idx); break;
        case "kinetic_type": mountKineticType(sc, idx); break;
        case "data_chart": mountDataChart(sc, idx); break;
        case "flow_diagram": mountFlowDiagram(sc, idx); break;
        case "ui_spotlight": mountUiSpotlight(sc, idx); break;
        case "split_wipe": mountSplitWipe(sc, idx); break;
        case "annotate_card": mountAnnotateCard(sc, idx); break;
        case "fan_spread": mountFanSpread(sc, idx); break;
        case "dual_compare": mountDualCompare(sc, idx); break;
        case "focus_popup": mountFocusPopup(sc, idx); break;
        case "step_list": mountStepList(sc, idx); break;
        case "quote_stage": mountQuoteStage(sc, idx); break;
        default: mountQuoteStage(sc, idx); break;
      }
    });

    mountBubbles(plan.bubbles || []);
    tl.time(0, false);
    updateHeader(0);
    window.__customUpdaters.forEach((fn) => fn(0));
    return true;
  };

  window.__setTime = function (t) {
    tl.time(t + 0.00001, false);
    updateHeader(t);
    if (window.__customUpdaters) {
      window.__customUpdaters.forEach((fn) => fn(t));
    }
  };
})();
