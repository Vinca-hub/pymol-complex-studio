# -*- coding: utf-8 -*-
"""
生成自包含静态可视化风格选择面板 assets/panel.html：
- 零后端依赖，双击或浏览器打开即可使用
- 数据内联自 config/styles.json、palettes.json、layouts.json 与 assets/gallery/manifest.json
- 支持：复合物类型切换 / 标签筛选 / 搜索 / 并排对比（Compare） / 参数定制 / 一键复制 Agent 口令
"""

import json
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent


def build_panel():
    styles_db = json.loads((SKILL_ROOT / "config" / "styles.json").read_text(encoding="utf-8"))
    palettes_db = json.loads((SKILL_ROOT / "config" / "palettes.json").read_text(encoding="utf-8"))
    layouts_db = json.loads((SKILL_ROOT / "config" / "layouts.json").read_text(encoding="utf-8"))
    manifest_p = SKILL_ROOT / "assets" / "gallery" / "manifest.json"
    manifest = json.loads(manifest_p.read_text(encoding="utf-8")) if manifest_p.exists() else {"results": {}, "samples": {}, "multipanel_demos": {}}

    # 整理有序风格数组
    styles_list = []
    for sid, cfg in sorted(styles_db["styles"].items(), key=lambda kv: kv[1]["order"]):
        styles_list.append({"id": sid, **cfg})

    payload = {
        "styles": styles_list,
        "palettes": palettes_db["palettes"],
        "layouts": layouts_db["layouts"],
        "manifest": manifest,
    }
    data_json = json.dumps(payload, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>PyMOL 顶刊复合物风格选择面板 · Complex Studio</title>
<style>
  :root {{
    --bg: #f5f7fa;
    --card: #ffffff;
    --ink: #161b22;
    --muted: #5c6672;
    --border: #dfe4ea;
    --accent: #0b6bcb;
    --accent-soft: #e8f1fb;
    --ok: #137333;
    --ok-bg: #e6f4ea;
    --warn: #b06000;
    --warn-bg: #fef7e0;
    --err: #b3261e;
    --err-bg: #fce8e6;
    --radius: 14px;
    --shadow: 0 2px 10px rgba(22, 27, 34, 0.06);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    background: var(--bg);
    color: var(--ink);
  }}
  header {{
    position: sticky;
    top: 0;
    z-index: 30;
    background: rgba(255,255,255,0.92);
    backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--border);
    padding: 14px 24px;
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    align-items: center;
    justify-content: space-between;
  }}
  .brand h1 {{
    margin: 0;
    font-size: 19px;
    font-weight: 700;
    letter-spacing: -0.01em;
  }}
  .brand p {{
    margin: 2px 0 0;
    font-size: 12px;
    color: var(--muted);
  }}
  .controls-bar {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }}
  .seg {{
    display: inline-flex;
    background: #ebeff4;
    padding: 3px;
    border-radius: 10px;
    gap: 2px;
  }}
  .seg button {{
    border: 0;
    background: transparent;
    padding: 6px 12px;
    border-radius: 7px;
    font-size: 13px;
    color: var(--muted);
    cursor: pointer;
    font-weight: 500;
    transition: all 0.15s ease;
  }}
  .seg button.active {{
    background: #fff;
    color: var(--ink);
    box-shadow: 0 1px 3px rgba(0,0,0,0.08);
  }}
  input[type="search"] {{
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 7px 12px;
    font-size: 13px;
    background: #fff;
    min-width: 190px;
    outline: none;
  }}
  input[type="search"]:focus {{ border-color: var(--accent); }}
  .workspace {{
    display: grid;
    grid-template-columns: 1fr 350px;
    gap: 20px;
    padding: 20px 24px 40px;
    max-width: 1640px;
    margin: 0 auto;
    align-items: start;
  }}
  @media (max-width: 1120px) {{
    .workspace {{ grid-template-columns: 1fr; }}
    .sidebar {{ position: static !important; }}
  }}
  .tags-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 14px;
    align-items: center;
  }}
  .chip {{
    border: 1px solid var(--border);
    background: #fff;
    color: var(--muted);
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 12px;
    cursor: pointer;
    transition: all 0.15s;
  }}
  .chip.active {{
    background: var(--accent);
    color: #fff;
    border-color: var(--accent);
  }}
  .compare-btn {{
    margin-left: auto;
    border: 1px solid var(--accent);
    background: var(--accent-soft);
    color: var(--accent);
    padding: 6px 14px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }}
  .compare-btn:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}
  .grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
    gap: 16px;
  }}
  .card {{
    background: var(--card);
    border: 2px solid transparent;
    border-radius: var(--radius);
    overflow: hidden;
    box-shadow: var(--shadow);
    transition: transform 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease;
    display: flex;
    flex-direction: column;
    cursor: pointer;
  }}
  .card:hover {{ transform: translateY(-2px); box-shadow: 0 8px 22px rgba(22,27,34,0.10); }}
  .card.selected {{ border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }}
  .thumb-wrap {{
    position: relative;
    aspect-ratio: 4 / 3;
    background: #eef1f5;
    overflow: hidden;
  }}
  .thumb-wrap.dark-bg {{ background: #090d16; }}
  .thumb-wrap img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    display: block;
  }}
  .order-badge {{
    position: absolute;
    top: 8px;
    left: 8px;
    background: rgba(22,27,34,0.72);
    color: #fff;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 999px;
  }}
  .status-badge {{
    position: absolute;
    top: 8px;
    right: 8px;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 999px;
  }}
  .status-ok {{ background: var(--ok-bg); color: var(--ok); }}
  .status-warn {{ background: var(--warn-bg); color: var(--warn); }}
  .status-err {{ background: var(--err-bg); color: var(--err); }}
  .card-body {{
    padding: 12px 14px 14px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    flex: 1;
  }}
  .card-title-row {{
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 6px;
  }}
  .card-title {{ font-size: 15px; font-weight: 700; margin: 0; }}
  .card-id {{ font-size: 11px; color: var(--muted); font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }}
  .card-ref {{ font-size: 11.5px; color: var(--accent); font-weight: 500; }}
  .card-desc {{ font-size: 12.5px; color: var(--muted); line-height: 1.48; margin: 2px 0 4px; flex: 1; }}
  .card-foot {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-top: 8px;
    border-top: 1px solid #f0f2f5;
    font-size: 12px;
  }}
  .cmp-check {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    color: var(--muted);
    cursor: pointer;
    user-select: none;
  }}
  .mini-tags {{
    display: flex;
    gap: 4px;
    flex-wrap: wrap;
  }}
  .mini-tag {{
    background: #f0f3f7;
    color: #495462;
    font-size: 10.5px;
    padding: 2px 6px;
    border-radius: 5px;
  }}
  /* 右侧定制栏 */
  .sidebar {{
    position: sticky;
    top: 84px;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 16px;
    box-shadow: var(--shadow);
  }}
  .sidebar h2 {{ margin: 0 0 4px; font-size: 16px; }}
  .sidebar .sub {{ font-size: 12px; color: var(--muted); margin: 0 0 14px; }}
  .field {{ margin-bottom: 13px; }}
  .field label {{ display: block; font-size: 12px; font-weight: 600; margin-bottom: 5px; color: #2b333d; }}
  .field select {{
    width: 100%;
    padding: 7px 10px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: #fff;
    font-size: 13px;
  }}
  .swatches {{ display: flex; gap: 4px; margin-top: 6px; flex-wrap: wrap; }}
  .swatch {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid rgba(0,0,0,0.12); }}
  .ov-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }}
  .ov-item {{
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: #36404d;
    padding: 5px 8px;
    border: 1px solid var(--border);
    border-radius: 8px;
    cursor: pointer;
  }}
  .prompt-box {{
    width: 100%;
    min-height: 92px;
    padding: 10px;
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    font-size: 12px;
    line-height: 1.5;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: #f8fafc;
    color: #161b22;
    resize: vertical;
  }}
  .copy-btn {{
    margin-top: 8px;
    width: 100%;
    padding: 10px;
    border: 0;
    border-radius: 10px;
    background: var(--accent);
    color: #fff;
    font-size: 13.5px;
    font-weight: 600;
    cursor: pointer;
    transition: background 0.15s;
  }}
  .copy-btn:hover {{ background: #0959a8; }}
  .demo-section {{
    margin-top: 26px;
    background: #fff;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 16px;
  }}
  .demo-section h3 {{ margin: 0 0 12px; font-size: 15px; }}
  .demo-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }}
  .demo-card {{ border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }}
  .demo-card img {{ width: 100%; display: block; background: #fff; }}
  .demo-card div {{ padding: 8px 10px; font-size: 12px; color: var(--muted); }}
  /* 模态框 */
  .modal-bg {{
    position: fixed;
    inset: 0;
    background: rgba(10,14,20,0.68);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 60;
    padding: 20px;
  }}
  .modal-bg.open {{ display: flex; }}
  .modal {{
    background: #fff;
    border-radius: 16px;
    max-width: 1320px;
    width: 100%;
    max-height: 90vh;
    overflow: auto;
    padding: 18px 20px;
  }}
  .modal-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }}
  .modal-head h3 {{ margin: 0; font-size: 17px; }}
  .close-btn {{ border: 0; background: #edf0f4; border-radius: 8px; padding: 6px 12px; cursor: pointer; font-weight: 600; }}
  .cmp-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }}
  .cmp-col {{ border: 1px solid var(--border); border-radius: 12px; overflow: hidden; }}
  .cmp-col img {{ width: 100%; aspect-ratio: 4/3; object-fit: contain; background: #f2f4f7; display: block; }}
  .cmp-col .cap {{ padding: 10px 12px; font-size: 12.5px; }}
  .toast {{
    position: fixed;
    bottom: 24px;
    left: 50%;
    transform: translateX(-50%);
    background: #161b22;
    color: #fff;
    padding: 10px 20px;
    border-radius: 999px;
    font-size: 13px;
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.2s;
    z-index: 80;
  }}
  .toast.show {{ opacity: 1; }}
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>PyMOL 顶刊复合物风格选择面板</h1>
    <p>15 种实测风格 × 4 类复合物（蛋白-多肽 / 小分子 / 抗体-抗原 / 蛋白-蛋白）· 本地 PyMOL 渲染画廊</p>
  </div>
  <div class="controls-bar">
    <div class="seg" id="typeSeg">
      <button data-type="peptide" class="active">蛋白-多肽 (1YCR)</button>
      <button data-type="ligand">小分子对接 (1T46)</button>
      <button data-type="antibody">抗体-抗原 (1VFB)</button>
      <button data-type="ppi">蛋白-蛋白 (1BRS)</button>
    </div>
    <input type="search" id="searchBox" placeholder="搜索风格名 / ID / 顶刊..." />
  </div>
</header>

<div class="workspace">
  <main>
    <div class="tags-row" id="tagBar"></div>
    <div class="grid" id="styleGrid"></div>
    <section class="demo-section" id="demoSection" style="display:none;">
      <h3>自动多面板主图实测样例（Global+Inset / Triad Open-book / Quad Full）</h3>
      <div class="demo-grid" id="demoGrid"></div>
    </section>
  </main>

  <aside class="sidebar">
    <h2 id="selTitle">请选择左侧风格</h2>
    <p class="sub" id="selSub">点击卡片选定主风格，然后定制参数并复制口令发给 Agent</p>

    <div class="field">
      <label>配色板（支持覆盖风格默认色）</label>
      <select id="paletteSel"></select>
      <div class="swatches" id="swatchRow"></div>
    </div>

    <div class="field">
      <label>构图与多面板拼图布局</label>
      <select id="layoutSel"></select>
    </div>

    <div class="field">
      <label>背景与分辨率</label>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
        <select id="bgSel">
          <option value="style_default">跟随风格默认</option>
          <option value="#FFFFFF">纯白背景</option>
          <option value="transparent">透明背景</option>
          <option value="#090D16">暗黑封面底</option>
        </select>
        <select id="dpiSel">
          <option value="300">300 DPI（期刊标准）</option>
          <option value="600">600 DPI（超高清）</option>
        </select>
      </div>
    </div>

    <div class="field">
      <label>相互作用与信息叠加层</label>
      <div class="ov-grid" id="ovGrid"></div>
    </div>

    <div class="field">
      <label>复制以下口令发给 Agent 即可自动制作</label>
      <textarea class="prompt-box" id="promptBox" readonly></textarea>
      <button class="copy-btn" id="copyBtn">复制定制口令</button>
    </div>
  </aside>
</div>

<div class="modal-bg" id="cmpModal">
  <div class="modal">
    <div class="modal-head">
      <h3>风格并排对比</h3>
      <button class="close-btn" id="closeCmp">关闭</button>
    </div>
    <div class="cmp-grid" id="cmpGrid"></div>
  </div>
</div>

<div class="toast" id="toast">已复制定制口令，直接粘贴发送给 Agent 即可！</div>

<script>
const DATA = {data_json};
const OVERLAY_OPTIONS = [
  ["hbonds", "氢键虚线"],
  ["saltbridge", "盐桥虚线"],
  ["pi_stack", "π-π 堆积"],
  ["hydrophobic", "疏水接触"],
  ["hotspots", "热点残基"],
  ["labels", "精简标签"]
];
const TAG_LABELS = {{
  all: "全部 (15)",
  outline: "描边",
  matte: "哑光",
  ao: "AO 柔光",
  glossy: "光泽",
  dark: "暗黑封面",
  surface: "功能表面",
  functional: "属性映射",
  transparent: "透明透视",
  cutaway: "剖面切面",
  minimal: "极简",
  illustration: "插画",
  sketch: "线稿"
}};

let state = {{
  ctype: "peptide",
  tag: "all",
  q: "",
  selected: DATA.styles[0]?.id || "nature_crisp",
  compare: new Set(),
  palette: "",
  layout: "global_inset",
  bg: "style_default",
  dpi: "300",
  overlays: new Set(["hbonds", "saltbridge", "labels"])
}};

function initSelects() {{
  const pSel = document.getElementById("paletteSel");
  pSel.innerHTML = `<option value="">跟随风格默认</option>` +
    Object.entries(DATA.palettes).map(([id, p]) =>
      `<option value="${{id}}">${{p.label}}${{p.colorblind_safe ? " ★色盲友好" : ""}}</option>`
    ).join("");
  pSel.onchange = () => {{ state.palette = pSel.value; renderSwatches(); updatePrompt(); }};

  const lSel = document.getElementById("layoutSel");
  lSel.innerHTML = Object.entries(DATA.layouts).map(([id, l]) =>
    `<option value="${{id}}" ${{id === state.layout ? "selected" : ""}}>${{l.label}}</option>`
  ).join("");
  lSel.onchange = () => {{ state.layout = lSel.value; updatePrompt(); }};

  document.getElementById("bgSel").onchange = e => {{ state.bg = e.target.value; updatePrompt(); }};
  document.getElementById("dpiSel").onchange = e => {{ state.dpi = e.target.value; updatePrompt(); }};

  const ovGrid = document.getElementById("ovGrid");
  ovGrid.innerHTML = OVERLAY_OPTIONS.map(([id, lbl]) => `
    <label class="ov-item">
      <input type="checkbox" value="${{id}}" ${{state.overlays.has(id) ? "checked" : ""}} />
      <span>${{lbl}}</span>
    </label>
  `).join("");
  ovGrid.querySelectorAll("input").forEach(cb => {{
    cb.onchange = () => {{
      if (cb.checked) state.overlays.add(cb.value);
      else state.overlays.delete(cb.value);
      updatePrompt();
    }};
  }});
}}

function renderSwatches() {{
  const st = DATA.styles.find(s => s.id === state.selected);
  const pid = state.palette || (st ? st.default_palette : "baker_pastel");
  const p = DATA.palettes[pid];
  const row = document.getElementById("swatchRow");
  if (!p) {{ row.innerHTML = ""; return; }}
  row.innerHTML = (p.series || []).slice(0, 8).map(hx => `<span class="swatch" style="background:${{hx}}" title="${{hx}}"></span>`).join("");
}}

function renderTags() {{
  const bar = document.getElementById("tagBar");
  bar.innerHTML = Object.entries(TAG_LABELS).map(([k, lbl]) =>
    `<button class="chip ${{state.tag === k ? "active" : ""}}" data-tag="${{k}}">${{lbl}}</button>`
  ).join("") + `<button class="compare-btn" id="openCmpBtn" ${{state.compare.size < 2 ? "disabled" : ""}}>并排对比 (${{state.compare.size}}/4)</button>`;
  bar.querySelectorAll(".chip").forEach(btn => {{
    btn.onclick = () => {{ state.tag = btn.dataset.tag; renderTags(); renderGrid(); }};
  }});
  document.getElementById("openCmpBtn").onclick = openCompare;
}}

function getRes(styleId) {{
  return (((DATA.manifest || {{}}).results || {{}})[state.ctype] || {{}})[styleId] || null;
}}

function renderGrid() {{
  const grid = document.getElementById("styleGrid");
  const q = state.q.trim().toLowerCase();
  const filtered = DATA.styles.filter(s => {{
    if (state.tag !== "all" && !(s.category || []).includes(state.tag)) return false;
    if (q) {{
      const hay = `${{s.id}} ${{s.name_cn}} ${{s.name_en}} ${{s.reference}} ${{s.summary}}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});

  grid.innerHTML = filtered.map(s => {{
    const res = getRes(s.id);
    const imgSrc = res && res.ok ? res.image : "";
    const isDark = (s.bg_color || "").toLowerCase() === "#090d16";
    let badgeHtml = `<span class="status-badge status-warn">待渲染</span>`;
    if (res && res.ok) {{
      if (res.electrostatics_fallback) badgeHtml = `<span class="status-badge status-warn">库仑ESP · ${{res.elapsed_sec}}s</span>`;
      else badgeHtml = `<span class="status-badge status-ok">实测通过 · ${{res.elapsed_sec}}s</span>`;
    }} else if (res && !res.ok) {{
      badgeHtml = `<span class="status-badge status-err">失败</span>`;
    }}
    const checked = state.compare.has(s.id) ? "checked" : "";
    const tags = (s.category || []).slice(0, 3).map(t => `<span class="mini-tag">${{TAG_LABELS[t] || t}}</span>`).join("");

    return `
      <div class="card ${{state.selected === s.id ? "selected" : ""}}" data-id="${{s.id}}">
        <div class="thumb-wrap ${{isDark ? "dark-bg" : ""}}">
          ${{imgSrc ? `<img src="${{imgSrc}}" alt="${{s.name_cn}}" loading="lazy" />` : `<div style="padding:24px;color:#8892a0;font-size:12px;">暂无此类型预览图</div>`}}
          <span class="order-badge">#${{s.order}}</span>
          ${{badgeHtml}}
        </div>
        <div class="card-body">
          <div class="card-title-row">
            <h3 class="card-title">${{s.name_cn}}</h3>
            <span class="card-id">${{s.id}}</span>
          </div>
          <div class="card-ref">${{s.reference}}</div>
          <p class="card-desc">${{s.summary}}</p>
          <div class="card-foot">
            <div class="mini-tags">${{tags}}</div>
            <label class="cmp-check" onclick="event.stopPropagation()">
              <input type="checkbox" class="cmp-cb" data-id="${{s.id}}" ${{checked}} />
              对比
            </label>
          </div>
        </div>
      </div>
    `;
  }}).join("");

  grid.querySelectorAll(".card").forEach(card => {{
    card.onclick = () => {{
      state.selected = card.dataset.id;
      const st = DATA.styles.find(x => x.id === state.selected);
      if (st) {{
        state.overlays = new Set((st.default_overlays || []).filter(x => OVERLAY_OPTIONS.some(o => o[0] === x)));
        document.querySelectorAll("#ovGrid input").forEach(cb => cb.checked = state.overlays.has(cb.value));
      }}
      renderGrid();
      updateSidebar();
    }};
  }});
  grid.querySelectorAll(".cmp-cb").forEach(cb => {{
    cb.onchange = () => {{
      if (cb.checked) {{
        if (state.compare.size >= 4) {{ cb.checked = false; showToast("最多同时对比 4 个风格"); return; }}
        state.compare.add(cb.dataset.id);
      }} else {{
        state.compare.delete(cb.dataset.id);
      }}
      renderTags();
    }};
  }});
}}

function updateSidebar() {{
  const st = DATA.styles.find(s => s.id === state.selected);
  if (!st) return;
  document.getElementById("selTitle").textContent = `#${{st.order}} ${{st.name_cn}}`;
  document.getElementById("selSub").textContent = `${{st.id}} · 参考：${{st.reference}}`;
  renderSwatches();
  updatePrompt();
}}

function updatePrompt() {{
  const st = DATA.styles.find(s => s.id === state.selected);
  const pal = state.palette || (st ? st.default_palette : "baker_pastel");
  const ov = state.overlays.size ? Array.from(state.overlays).join(",") : "none";
  const bg = state.bg === "style_default" ? (st ? st.bg_color : "#FFFFFF") : state.bg;
  const txt = `使用 pymol-complex-studio 渲染：\n风格: ${{state.selected}} | 配色: ${{pal}} | 类型: ${{state.ctype}} | 布局: ${{state.layout}} | 叠加: ${{ov}} | 背景: ${{bg}} | 导出: png+pse+pml, ${{state.dpi}}dpi`;
  document.getElementById("promptBox").value = txt;
}}

function openCompare() {{
  const ids = Array.from(state.compare);
  const grid = document.getElementById("cmpGrid");
  grid.innerHTML = ids.map(id => {{
    const s = DATA.styles.find(x => x.id === id);
    const res = getRes(id);
    const img = res && res.ok ? res.image : "";
    return `
      <div class="cmp-col">
        ${{img ? `<img src="${{img}}" />` : ""}}
        <div class="cap"><strong>#${{s.order}} ${{s.name_cn}}</strong><br/><span style="color:#5c6672">${{s.id}} · ${{s.reference}}</span></div>
      </div>
    `;
  }}).join("");
  document.getElementById("cmpModal").classList.add("open");
}}

function renderDemos() {{
  const demos = (DATA.manifest || {{}}).multipanel_demos || {{}};
  const okItems = Object.entries(demos).filter(([, v]) => v && v.ok);
  if (!okItems.length) return;
  document.getElementById("demoSection").style.display = "block";
  const labels = {{
    global_inset: "双联 · Global + Inset（1T46 · JMC 药化风）",
    triad_openbook: "三联 · 总览 + Open-book 翻书双面（1YCR · Baker 风）",
    quad_full: "四联 · 顶刊完整主图（1BRS · YRB 界面风）"
  }};
  document.getElementById("demoGrid").innerHTML = okItems.map(([lid, v]) => {{
    const fn = (v.final_figure || "").split(/[\\\\/]/).pop();
    return `
      <div class="demo-card">
        <img src="gallery/_demos/${{fn}}" alt="${{lid}}" loading="lazy" />
        <div><strong>${{labels[lid] || lid}}</strong><br/>PSE 回放校验：${{v.pse_reload_ok ? "通过" : "失败"}}（${{v.pse_atoms || 0}} 原子）</div>
      </div>
    `;
  }}).join("");
}}

function showToast(msg) {{
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2200);
}}

document.querySelectorAll("#typeSeg button").forEach(btn => {{
  btn.onclick = () => {{
    document.querySelectorAll("#typeSeg button").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    state.ctype = btn.dataset.type;
    renderGrid();
    updatePrompt();
  }};
}});
document.getElementById("searchBox").oninput = e => {{ state.q = e.target.value; renderGrid(); }};
document.getElementById("closeCmp").onclick = () => document.getElementById("cmpModal").classList.remove("open");
document.getElementById("copyBtn").onclick = async () => {{
  const val = document.getElementById("promptBox").value;
  try {{
    await navigator.clipboard.writeText(val);
  }} catch {{
    document.getElementById("promptBox").select();
    document.execCommand("copy");
  }}
  showToast("已复制定制口令，直接发给 Agent 即可开始渲染！");
}};

initSelects();
renderTags();
renderGrid();
updateSidebar();
renderDemos();
</script>
</body>
</html>
"""

    out_path = SKILL_ROOT / "assets" / "panel.html"
    out_path.write_text(html, encoding="utf-8")
    print(f"Generated {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    build_panel()
