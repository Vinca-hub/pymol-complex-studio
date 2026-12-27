# -*- coding: utf-8 -*-
"""
机读接触表（.contacts.tsv）与零 CDN 交互式单文件 HTML 报告（_report.html）生成器。
借鉴 polyketide/ligplot2d 交互检查理念：
  - 内嵌可缩放 2D 矢量 SVG（保留 data-edge-id / data-kind / data-dist / data-rec / data-par）
  - 实时 2.5–4.5 Å 距离阈值滑块 + 作用类型开关 + near-miss 临界距离切换 + 搜索框
  - SVG ↔ 表格双向悬停高亮联动
  - 原生 SVG 作用类型统计柱状图 + 距离分布直方图（实时随阈值重绘）
  - 客户端一键导出：筛选后 CSV / 矢量 SVG / 3× 高清 PNG
"""

from pathlib import Path
from typing import Dict, List, Optional
import csv
import html
import json

from interactions import CUTOFF_RULES

KIND_META = {
    "metal": ("Metal coord.", "#B45309"),
    "saltbridge": ("Salt bridge", "#DC2626"),
    "cation_pi": ("Cation–π", "#DB2777"),
    "hbond": ("H-bond", "#7C3AED"),
    "halogen": ("Halogen bond", "#0891B2"),
    "water_bridge": ("Water bridge", "#0284C7"),
    "pi_stack": ("π–π stacking", "#16A34A"),
    "hydrophobic": ("Hydrophobic", "#D97706"),
}


def export_contacts_tsv(contacts: List[Dict], out_tsv: Path) -> Path:
    """导出标准制表符分隔的相互作用清单（含 near-miss 临界记录）。"""
    out_tsv.parent.mkdir(parents=True, exist_ok=True)
    cols = [
        "edge_id", "kind", "status", "rec_chain", "rec_resn", "rec_resi", "rec_atom",
        "par_chain", "par_resn", "par_resi", "par_atom", "dist_A", "angle_deg",
        "bridge_water", "cutoff_rule",
    ]
    with out_tsv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(cols)
        for c in contacts:
            w.writerow([
                c.get("edge_id", ""),
                c.get("kind", ""),
                "near_miss" if c.get("near_miss") else "active",
                c.get("rec_chain", ""),
                c.get("rec_resn", ""),
                c.get("rec_resi", ""),
                c.get("rec_atom", ""),
                c.get("par_chain", ""),
                c.get("par_resn", ""),
                c.get("par_resi", ""),
                c.get("par_atom", ""),
                f"{float(c.get('dist', 0.0)):.2f}",
                "" if c.get("angle") is None else f"{float(c['angle']):.1f}",
                c.get("bridge_water", ""),
                CUTOFF_RULES.get(c.get("kind", ""), ""),
            ])
    return out_tsv


def export_interactive_report_html(
    svg_path: Path,
    contacts: List[Dict],
    title: str,
    meta_summary: Optional[Dict],
    out_html: Path,
) -> Path:
    """生成零外部 CDN 依赖的单文件交互式 2D 相互作用报告 HTML。"""
    svg_raw = svg_path.read_text(encoding="utf-8") if svg_path.exists() else '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="400"><text x="40" y="60">SVG not found</text></svg>'
    clean_rows = []
    for c in contacts:
        clean_rows.append({
            "edge_id": c.get("edge_id", ""),
            "kind": c.get("kind", ""),
            "near_miss": bool(c.get("near_miss", False)),
            "rec": c.get("rec", ""),
            "par": c.get("par", ""),
            "rec_lbl": f"{c.get('rec_chain', '_')}:{c.get('rec_resn', '').capitalize()}{c.get('rec_resi', '')}",
            "rec_atom": c.get("rec_atom", ""),
            "par_lbl": "LIG" if c.get("par") == "LIG" else f"{c.get('par_chain', '_')}:{c.get('par_resn', '').capitalize()}{c.get('par_resi', '')}",
            "par_atom": c.get("par_atom", ""),
            "dist": round(float(c.get("dist", 0.0)), 2),
            "angle": c.get("angle"),
            "bridge_water": c.get("bridge_water", ""),
            "rule": CUTOFF_RULES.get(c.get("kind", ""), ""),
        })

    payload = {
        "title": title,
        "summary": meta_summary or {},
        "contacts": clean_rows,
        "kinds": KIND_META,
    }
    data_json = json.dumps(payload, ensure_ascii=False)
    safe_title = html.escape(title)
    summary = meta_summary or {}
    sub_parts = [
        f"Type: {summary.get('complex_type', 'auto')}",
        f"Mode: {summary.get('mode_2d', 'auto')}",
        f"Method: {summary.get('method', 'geometric_rule_based')}",
        f"Style: {summary.get('style_2d', 'nature_crisp_2d')}",
    ]
    safe_sub = html.escape(" · ".join(sub_parts))

    doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{safe_title} · Interactive Interaction Report</title>
<style>
  :root {{
    --bg:#f4f6fa; --card:#ffffff; --ink:#0f172a; --muted:#5a6577; --border:#dde3ec;
    --accent:#0b6bcb; --soft:#e8f1fb; --warn:#b45309; --warn-bg:#fef3c7;
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; background:var(--bg); color:var(--ink); }}
  header {{ background:#fff; border-bottom:1px solid var(--border); padding:14px 22px; display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; }}
  header h1 {{ margin:0; font-size:18px; font-weight:800; }}
  header p {{ margin:3px 0 0; font-size:12px; color:var(--muted); }}
  .btns {{ display:flex; flex-wrap:wrap; gap:8px; }}
  .btn {{ border:1px solid var(--border); background:#fff; color:var(--ink); padding:6px 12px; border-radius:8px; font-size:12px; font-weight:600; cursor:pointer; }}
  .btn.pri {{ background:var(--accent); color:#fff; border-color:var(--accent); }}
  .wrap {{ max-width:1540px; margin:16px auto 40px; padding:0 18px; display:grid; grid-template-columns:1.55fr 1fr; gap:16px; }}
  @media (max-width:1100px) {{ .wrap {{ grid-template-columns:1fr; }} }}
  .card {{ background:#fff; border:1px solid var(--border); border-radius:14px; padding:14px 16px; box-shadow:0 2px 10px rgba(15,23,42,.04); }}
  .card h2 {{ margin:0 0 10px; font-size:14.5px; display:flex; justify-content:space-between; align-items:center; }}
  .svg-stage {{ width:100%; border:1px solid var(--border); border-radius:10px; background:#fff; overflow:auto; text-align:center; padding:6px; }}
  .svg-stage svg {{ max-width:100%; height:auto; display:block; margin:0 auto; }}
  .svg-stage [data-edge-id] {{ transition:opacity .15s ease, filter .15s ease; cursor:pointer; }}
  .svg-stage .dimmed {{ opacity:0.12 !important; }}
  .svg-stage .hl {{ filter:drop-shadow(0 0 5px rgba(11,107,203,0.9)); opacity:1 !important; }}
  .stats {{ display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-bottom:12px; }}
  .kpi {{ background:#f8fafc; border:1px solid var(--border); border-radius:10px; padding:9px 10px; text-align:center; }}
  .kpi strong {{ display:block; font-size:20px; font-weight:800; color:var(--accent); }}
  .kpi span {{ font-size:11px; color:var(--muted); }}
  .ctl {{ margin-bottom:12px; font-size:12px; }}
  .ctl label.row {{ display:flex; justify-content:space-between; font-weight:700; margin-bottom:4px; }}
  input[type="range"] {{ width:100%; }}
  input[type="search"] {{ width:100%; border:1px solid var(--border); border-radius:8px; padding:7px 10px; font-size:12px; }}
  .kind-pills {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:6px; }}
  .kp {{ display:inline-flex; align-items:center; gap:5px; border:1px solid var(--border); border-radius:999px; padding:3px 9px; font-size:11px; cursor:pointer; user-select:none; background:#fff; }}
  .kp i {{ width:9px; height:9px; border-radius:50%; display:inline-block; }}
  .kp.off {{ opacity:0.35; text-decoration:line-through; }}
  .mini-charts {{ display:grid; grid-template-columns:1fr; gap:10px; margin-top:8px; }}
  .table-card {{ grid-column:1 / -1; }}
  table {{ width:100%; border-collapse:collapse; font-size:12px; }}
  th,td {{ text-align:left; padding:7px 9px; border-bottom:1px solid #eef2f7; }}
  th {{ background:#f8fafc; font-weight:700; position:sticky; top:0; cursor:pointer; }}
  tr.active-row:hover, tr.hl-row {{ background:var(--soft) !important; }}
  tr.nm-row {{ background:#fffbeb; color:#78350f; }}
  .badge {{ display:inline-block; padding:2px 7px; border-radius:999px; font-size:10.5px; font-weight:700; color:#fff; }}
  .badge.nm {{ background:var(--warn-bg); color:var(--warn); }}
  .note {{ margin-top:8px; font-size:11px; color:var(--muted); }}
</style>
</head>
<body>
<header>
  <div>
    <h1>{safe_title}</h1>
    <p>{safe_sub}</p>
  </div>
  <div class="btns">
    <button class="btn" id="btnCsv">⬇ 导出筛选 CSV</button>
    <button class="btn" id="btnSvg">⬇ 下载矢量 SVG</button>
    <button class="btn pri" id="btnPng">⬇ 下载 3× PNG</button>
  </div>
</header>

<div class="wrap">
  <section class="card">
    <h2><span>2D 相互作用图（悬停高亮联动）</span><span id="zoomHint" style="font-size:11px;color:var(--muted);font-weight:400;"></span></h2>
    <div class="svg-stage" id="svgStage">{svg_raw}</div>
    <p class="note">注：本报告相互作用判定采用明确的几何距离/角度规则（<code>geometric_rule_based</code>），非 HBPLUS / PLIP 后端；发表时请注明具体截断阈值。π–π 与阳离子–π 为环心距离，不受原子滑块上限裁掉。</p>
  </section>

  <aside class="card">
    <h2><span>交互筛选与统计</span></h2>
    <div class="stats">
      <div class="kpi"><strong id="kpiActive">0</strong><span>当前可见作用</span></div>
      <div class="kpi"><strong id="kpiNm">0</strong><span>临界 near-miss</span></div>
      <div class="kpi"><strong id="kpiRes">0</strong><span>涉及残基数</span></div>
    </div>

    <div class="ctl">
      <label class="row"><span>原子作用距离阈值（滑块）</span><span id="cutVal">4.00 Å</span></label>
      <input type="range" id="cutSlider" min="2.5" max="4.5" step="0.05" value="4.0" />
    </div>

    <div class="ctl">
      <label class="row"><span>搜索残基 / 原子 / ID</span><label style="font-weight:400;cursor:pointer;"><input type="checkbox" id="chkNm" checked /> 显示 near-miss</label></label>
      <input type="search" id="searchInput" placeholder="如 Glu640, Asp810, hbond, N..." />
    </div>

    <div class="ctl">
      <label class="row"><span>相互作用类型筛选</span></label>
      <div class="kind-pills" id="kindPills"></div>
    </div>

    <div class="mini-charts">
      <div id="barChart"></div>
      <div id="histChart"></div>
    </div>
  </aside>

  <section class="card table-card">
    <h2><span>接触明细表（共 <span id="tblCount">0</span> 行）</span><span style="font-size:11px;color:var(--muted);font-weight:400;">点击表头排序 · 悬停行高亮对应连线</span></h2>
    <div style="max-height:420px;overflow:auto;border:1px solid var(--border);border-radius:10px;">
      <table>
        <thead>
          <tr>
            <th data-col="edge_id">ID</th>
            <th data-col="kind">作用类型</th>
            <th data-col="status">状态</th>
            <th data-col="rec_lbl">受体残基</th>
            <th data-col="rec_atom">受体原子</th>
            <th data-col="par_lbl">伴侣/配体</th>
            <th data-col="par_atom">原子</th>
            <th data-col="dist">距离 (Å)</th>
            <th data-col="angle">角度 (°)</th>
            <th data-col="bridge_water">桥接水/金属</th>
          </tr>
        </thead>
        <tbody id="tblBody"></tbody>
      </table>
    </div>
  </section>
</div>

<script>
const REPORT = {data_json};
const RING_KINDS = new Set(["pi_stack", "cation_pi"]);
let state = {{
  cutoff: 4.0,
  showNm: true,
  query: "",
  enabledKinds: new Set(Object.keys(REPORT.kinds)),
  sortCol: "dist",
  sortAsc: true,
  hoverEdge: null
}};

function initKindPills() {{
  const box = document.getElementById("kindPills");
  const present = new Set(REPORT.contacts.map(c => c.kind));
  box.innerHTML = Object.entries(REPORT.kinds).filter(([k]) => present.has(k) || ["hbond","saltbridge","pi_stack","hydrophobic"].includes(k)).map(([k, [lbl, col]]) => `
    <span class="kp" data-k="${{k}}"><i style="background:${{col}}"></i>${{lbl}}</span>
  `).join("");
  box.querySelectorAll(".kp").forEach(el => {{
    el.onclick = () => {{
      const k = el.dataset.k;
      if (state.enabledKinds.has(k)) {{ state.enabledKinds.delete(k); el.classList.add("off"); }}
      else {{ state.enabledKinds.add(k); el.classList.remove("off"); }}
      refresh();
    }};
  }});
}}

function filteredContacts() {{
  const q = state.query.trim().toLowerCase();
  return REPORT.contacts.filter(c => {{
    if (!state.enabledKinds.has(c.kind)) return false;
    if (c.near_miss && !state.showNm) return false;
    if (!RING_KINDS.has(c.kind) && c.dist > state.cutoff) return false;
    if (q) {{
      const hay = `${{c.edge_id}} ${{c.kind}} ${{c.rec_lbl}} ${{c.rec_atom}} ${{c.par_lbl}} ${{c.par_atom}} ${{c.bridge_water}}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});
}}

function renderCharts(rows) {{
  const counts = {{}};
  rows.forEach(r => {{ if (!r.near_miss) counts[r.kind] = (counts[r.kind] || 0) + 1; }});
  const items = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  const maxC = Math.max(1, ...items.map(x => x[1]));
  const bh = Math.max(70, items.length * 24 + 28);
  let bsvg = `<svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 380 ${{bh}}"><text x="4" y="14" font-size="11.5" font-weight="700" fill="#334155">作用类型分布（Active）</text>`;
  if (!items.length) bsvg += `<text x="4" y="42" font-size="11" fill="#94a3b8">当前阈值下无激活作用</text>`;
  items.forEach(([k, v], i) => {{
    const [lbl, col] = REPORT.kinds[k] || [k, "#64748b"];
    const y = 26 + i * 24, w = Math.round(v / maxC * 210);
    bsvg += `<text x="4" y="${{y + 12}}" font-size="11" fill="#334155">${{lbl}}</text><rect x="108" y="${{y + 2}}" width="${{w}}" height="14" rx="4" fill="${{col}}"/><text x="${{114 + w}}" y="${{y + 13}}" font-size="10.5" font-weight="700" fill="#334155">${{v}}</text>`;
  }});
  bsvg += `</svg>`;
  document.getElementById("barChart").innerHTML = bsvg;

  // 距离分布直方图（2.2–4.6 Å，每 0.2 Å 一格）
  const bins = new Array(12).fill(0);
  REPORT.contacts.forEach(c => {{
    if (RING_KINDS.has(c.kind) || !state.enabledKinds.has(c.kind)) return;
    const idx = Math.floor((c.dist - 2.2) / 0.2);
    if (idx >= 0 && idx < 12) bins[idx]++;
  }});
  const maxB = Math.max(1, ...bins);
  const cx = Math.max(20, Math.min(356, 20 + (state.cutoff - 2.2) / 2.4 * 336));
  let hsvg = `<svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 380 118"><text x="4" y="14" font-size="11.5" font-weight="700" fill="#334155">原子距离分布（2.2–4.6 Å）</text>`;
  bins.forEach((v, i) => {{
    const x = 20 + i * 28, h = Math.round(v / maxB * 62), y = 90 - h;
    const dMid = 2.2 + (i + 0.5) * 0.2;
    const col = dMid <= state.cutoff ? "#0b6bcb" : "#cbd5e1";
    hsvg += `<rect x="${{x + 2}}" y="${{y}}" width="24" height="${{h}}" rx="3" fill="${{col}}"/>`;
  }});
  hsvg += `<line x1="${{cx}}" y1="22" x2="${{cx}}" y2="94" stroke="#dc2626" stroke-width="2" stroke-dasharray="4,3"/><text x="${{cx}}" y="109" font-size="9.5" text-anchor="middle" fill="#dc2626" font-weight="700">${{state.cutoff.toFixed(2)}} Å</text>`;
  hsvg += `<text x="20" y="109" font-size="9.5" fill="#64748b">2.2</text><text x="356" y="109" font-size="9.5" text-anchor="end" fill="#64748b">4.6</text></svg>`;
  document.getElementById("histChart").innerHTML = hsvg;
}}

function syncSvg(rows) {{
  const stage = document.getElementById("svgStage");
  const ids = new Set(rows.map(r => r.edge_id));
  stage.querySelectorAll("[data-edge-id]").forEach(el => {{
    const eid = el.getAttribute("data-edge-id");
    el.classList.remove("hl", "dimmed");
    if (state.hoverEdge) {{
      if (eid === state.hoverEdge) el.classList.add("hl");
      else el.classList.add("dimmed");
    }} else if (eid && !ids.has(eid)) {{
      el.classList.add("dimmed");
    }}
  }});
}}

function renderTable(rows) {{
  const sorted = [...rows].sort((a, b) => {{
    let va = a[state.sortCol], vb = b[state.sortCol];
    if (state.sortCol === "status") {{ va = a.near_miss ? 1 : 0; vb = b.near_miss ? 1 : 0; }}
    if (va == null) va = ""; if (vb == null) vb = "";
    const cmp = typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb));
    return state.sortAsc ? cmp : -cmp;
  }});
  document.getElementById("tblCount").textContent = sorted.length;
  const tb = document.getElementById("tblBody");
  tb.innerHTML = sorted.map(r => {{
    const [lbl, col] = REPORT.kinds[r.kind] || [r.kind, "#64748b"];
    const stTag = r.near_miss ? `<span class="badge nm">near-miss</span>` : `<span style="color:#15803d;font-weight:700;">active</span>`;
    return `<tr class="active-row ${{r.near_miss?'nm-row':''}} ${{state.hoverEdge===r.edge_id?'hl-row':''}}" data-eid="${{r.edge_id}}">
      <td><code>${{r.edge_id}}</code></td>
      <td><span class="badge" style="background:${{col}}">${{lbl}}</span></td>
      <td>${{stTag}}</td>
      <td>${{r.rec_lbl}}</td>
      <td><code>${{r.rec_atom}}</code></td>
      <td>${{r.par_lbl}}</td>
      <td><code>${{r.par_atom}}</code></td>
      <td><strong>${{r.dist.toFixed(2)}}</strong></td>
      <td>${{r.angle == null ? '—' : r.angle.toFixed(1)}}</td>
      <td>${{r.bridge_water || '—'}}</td>
    </tr>`;
  }}).join("");
  tb.querySelectorAll("tr").forEach(tr => {{
    tr.onmouseenter = () => {{ state.hoverEdge = tr.dataset.eid; syncSvg(rows); tr.classList.add("hl-row"); }};
    tr.onmouseleave = () => {{ state.hoverEdge = null; syncSvg(rows); tr.classList.remove("hl-row"); }};
  }});
}}

function bindSvgHover(rows) {{
  document.getElementById("svgStage").querySelectorAll("[data-edge-id]").forEach(el => {{
    el.onmouseenter = () => {{
      state.hoverEdge = el.getAttribute("data-edge-id");
      syncSvg(filteredContacts());
      document.querySelectorAll("#tblBody tr").forEach(tr => tr.classList.toggle("hl-row", tr.dataset.eid === state.hoverEdge));
    }};
    el.onmouseleave = () => {{
      state.hoverEdge = null;
      syncSvg(filteredContacts());
      document.querySelectorAll("#tblBody tr").forEach(tr => tr.classList.remove("hl-row"));
    }};
  }});
}}

function refresh() {{
  const rows = filteredContacts();
  const active = rows.filter(r => !r.near_miss);
  const nm = rows.filter(r => r.near_miss);
  const resSet = new Set();
  active.forEach(r => {{ resSet.add(r.rec); resSet.add(r.par); }});
  document.getElementById("kpiActive").textContent = active.length;
  document.getElementById("kpiNm").textContent = nm.length;
  document.getElementById("kpiRes").textContent = resSet.size;
  renderCharts(rows);
  renderTable(rows);
  syncSvg(rows);
}}

document.getElementById("cutSlider").oninput = e => {{
  state.cutoff = parseFloat(e.target.value);
  document.getElementById("cutVal").textContent = state.cutoff.toFixed(2) + " Å";
  refresh();
}};
document.getElementById("chkNm").onchange = e => {{ state.showNm = e.target.checked; refresh(); }};
document.getElementById("searchInput").oninput = e => {{ state.query = e.target.value; refresh(); }};
document.querySelectorAll("th[data-col]").forEach(th => {{
  th.onclick = () => {{
    const c = th.dataset.col;
    if (state.sortCol === c) state.sortAsc = !state.sortAsc; else {{ state.sortCol = c; state.sortAsc = true; }}
    refresh();
  }};
}});

document.getElementById("btnCsv").onclick = () => {{
  const rows = filteredContacts();
  const header = ["edge_id","kind","status","rec_res","rec_atom","par_res","par_atom","dist_A","angle_deg","bridge_water"];
  const lines = [header.join(",")].concat(rows.map(r => [r.edge_id,r.kind,r.near_miss?"near_miss":"active",r.rec_lbl,r.rec_atom,r.par_lbl,r.par_atom,r.dist,r.angle??"",r.bridge_water].map(x => `"${{String(x).replace(/"/g,'""')}}"`).join(",")));
  const blob = new Blob(["\\uFEFF" + lines.join("\\n")], {{type:"text/csv;charset=utf-8"}});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "interactions_filtered.csv"; a.click();
}};
document.getElementById("btnSvg").onclick = () => {{
  const svgEl = document.querySelector("#svgStage svg");
  if (!svgEl) return;
  const blob = new Blob([svgEl.outerHTML], {{type:"image/svg+xml;charset=utf-8"}});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "interaction_diagram.svg"; a.click();
}};
document.getElementById("btnPng").onclick = () => {{
  const svgEl = document.querySelector("#svgStage svg");
  if (!svgEl) return;
  const xml = new XMLSerializer().serializeToString(svgEl);
  const url = URL.createObjectURL(new Blob([xml], {{type:"image/svg+xml;charset=utf-8"}}));
  const img = new Image();
  img.onload = () => {{
    const s = 3, c = document.createElement("canvas");
    c.width = (svgEl.viewBox.baseVal.width || svgEl.clientWidth || 1000) * s;
    c.height = (svgEl.viewBox.baseVal.height || svgEl.clientHeight || 750) * s;
    const ctx = c.getContext("2d"); ctx.scale(s, s); ctx.drawImage(img, 0, 0);
    URL.revokeObjectURL(url);
    c.toBlob(b => {{ const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "interaction_diagram_3x.png"; a.click(); }}, "image/png");
  }};
  img.src = url;
}};

initKindPills();
refresh();
bindSvgHover();
</script>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    return out_html
