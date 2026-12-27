# -*- coding: utf-8 -*-
"""
GitHub 开源展台一键构建脚本 v2.0：
- 30 种 3D 风格 × 15 套配色 × 4 类复合物 = 120 张 WebP
- 12 张真实多面板主图矩阵 + 4 张 v2.0 特色验证图（capsule_inline / 自定义颜色 / dual_3d_2d / triad_3d_2d）
- 8 套 2D 相互作用图 × 4 类复合物 = 32 张 WebP（附原版无损 .svg）
- 中英双语静态交互展台 docs/index.html（支持：自由取色器、标注模式/格式切换、2D 风格画廊、3D+2D 联动预览）
"""

import json
from pathlib import Path
from typing import Dict, Tuple
from PIL import Image, ImageDraw, ImageFont

SKILL_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = SKILL_ROOT / "docs"
GALLERY_SRC = SKILL_ROOT / "assets" / "gallery"
GALLERY_2D_SRC = SKILL_ROOT / "assets" / "gallery_2d"
GALLERY_OUT = DOCS_DIR / "gallery"
GALLERY_2D_OUT = DOCS_DIR / "gallery_2d"

REPO_URL = "https://github.com/Vinca-hub/pymol-complex-studio"

EN_SUMMARIES: Dict[str, str] = {
    "nature_crisp": "Pure white canvas, balanced shading, crisp dark outlines, and subtle shadows for general manuscript figures.",
    "baker_rfd": "Matte pastel surfaces, zero plastic glare, warm-sand receptor, orange hotspots, and charcoal ligands (RFdiffusion vibe).",
    "chimerax_soft": "Strong ambient occlusion with low specular highlights for soft clay-like depth across complex crevices.",
    "goodsell": "Quantized cel-shaded fills, zero shadows, bold ink silhouettes, and space-filling atoms inspired by Molecule of the Month.",
    "cell_cylindrical": "Clean cylindrical alpha-helices paired with muted Morandi tones for structured, modern Cell-style figures.",
    "alabaster_porcelain": "Minimalist porcelain-white receptor background putting full visual focus on a single accent ligand or interface.",
    "frosted_glass": "Two-sided frosted translucent envelope revealing crisp internal cartoons, pocket sticks, and buried ligands.",
    "dark_cover_glow": "Deep-space dark canvas with glowing neon cyan, amber, and magenta interface accents tailored for covers and posters.",
    "glossy_studio": "Borderless high-specular studio lighting with smooth highlights ideal for TOC graphics and presentations.",
    "jmc_medchem_pocket": "Clean medicinal-chemistry pocket view with ball-and-stick ligand and color-coded H-bond, salt-bridge, and pi-pi dashes.",
    "yrb_interface": "Hagemans (2015) atom-level scheme: yellow hydrophobic carbons, red Glu/Asp, blue Arg/Lys, white polar backbone.",
    "apbs_electrostatic": "Smooth red-to-blue surface electrostatic potential (-5/+5 kT/e via APBS, or AMBER PQR Coulomb fallback).",
    "alphafold_plddt": "Official four-band AlphaFold pLDDT confidence colors (auto-detects 0-100 / 0-1 or maps crystallographic B-factors).",
    "spotlight_cutaway": "Slab cutaway surface with solid interior capping exposing deeply buried binding cavities and ligands.",
    "ink_blueprint": "Pure monochrome black-and-white silhouette sketch (ray_trace_mode=2) ideal for schematics and vector tracing.",
    "molscript_fancy": "Classic textbook fancy_helices ribbons with dumbbell borders and crisp flat beta-sheets.",
    "minimal_tube": "Ultra-clean smooth backbone tube eliminating secondary-structure clutter on large multimeric complexes.",
    "licorice_dense": "VMD-inspired dense uniform-radius licorice sticks revealing tight steric packing at pockets and interfaces.",
    "ball_and_stick_acs": "ACS/JACS chemical style with crisp small atomic spheres and slender bonds highlighting heteroatoms and chirality.",
    "qutemol_cavity": "Deep ambient occlusion (scale=30) with strengthened crease lines for dramatic cleft and cavity perception.",
    "wireframe_mesh": "Open wireframe mesh surface envelope (surface_type=2) framing crisp solid internal ribbons and ligands.",
    "dot_envelope": "Minimalist stippled dot-cloud shell (surface_type=1) preserving 100% visibility of interior H-bonds and hotspots.",
    "pastel_ceramic": "Soft macaron pastel ceramics combining moderate AO with subtle satin sheen — warmer than Goodsell, softer than Glossy.",
    "eisenberg_hydrophobicity": "Built-in Eisenberg (1984) hydrophobicity gradient (hydrophilic blue -> white -> hydrophobic orange) with legend bar.",
    "bfactor_putty": "Dual-encoded putty cartoon where tube thickness and color both reflect B-factor / RMSF flexibility.",
    "rainbow_pastel": "Tasteful desaturated N-to-C topological gradient replacing harsh default rainbow coloring.",
    "pocket_cavity_shell": "Cavity-focused shell (surface_cavity_mode=1) highlighting buried binding pockets and inner cavity walls.",
    "nat_biotech_cdr": "Nat. Biotechnol. antibody-antigen look: matte light framework, deep blue CDR loops, warm epitope patch, callout labels.",
    "okabe_colorblind": "Strict Okabe-Ito colorblind-safe palette with sharp outlines and transparency/dash dual encoding.",
    "blueprint_cyanotype": "Prussian-blue (#0D2B45) cyanotype engineering blueprint with inverted pure white silhouette line art.",
}

EN_PALETTE_LABELS: Dict[str, str] = {
    "baker_pastel": "Baker Lab Pastel", "okabe_ito": "Okabe-Ito (CB-safe)", "morandi": "Cell / Morandi Muted",
    "npg": "NPG (Nature)", "aaas": "AAAS (Science)", "jmc_clean": "JMC MedChem Clean",
    "soft_pastel": "Goodsell Pastel", "alabaster": "Alabaster Minimal", "dark_neon": "Dark Cover Neon",
    "monochrome_ink": "Ink Blueprint Mono", "yrb_standard": "YRB Interface", "alphafold_plddt": "AlphaFold pLDDT",
    "ocean_teal": "Ocean Teal & Coral (CB-safe)", "earth_terracotta": "Earth Terracotta", "viridis_safe": "Viridis (CB-safe)",
}

STYLE_GROUP_MAP = {
    "material": ["nature_crisp", "baker_rfd", "chimerax_soft", "goodsell", "alabaster_porcelain", "frosted_glass", "glossy_studio", "qutemol_cavity", "pastel_ceramic"],
    "geometry": ["cell_cylindrical", "molscript_fancy", "minimal_tube", "licorice_dense", "ball_and_stick_acs", "wireframe_mesh", "dot_envelope"],
    "surface": ["yrb_interface", "apbs_electrostatic", "eisenberg_hydrophobicity", "alphafold_plddt", "bfactor_putty", "rainbow_pastel", "pocket_cavity_shell"],
    "specialty": ["jmc_medchem_pocket", "nat_biotech_cdr", "okabe_colorblind", "spotlight_cutaway"],
    "poster": ["dark_cover_glow", "ink_blueprint", "blueprint_cyanotype"],
}


def _convert_all_webp(manifest: Dict, manifest_2d: Dict) -> Tuple[int, float, float]:
    count = src_b = dst_b = 0
    for ctype in ("peptide", "ligand", "antibody", "ppi"):
        sdir = GALLERY_SRC / ctype
        ddir = GALLERY_OUT / ctype
        ddir.mkdir(parents=True, exist_ok=True)
        if sdir.exists():
            for fp in sorted(sdir.glob("*.png")):
                out = ddir / (fp.stem + ".webp")
                Image.open(fp).convert("RGB").save(str(out), "WEBP", quality=84, method=6)
                src_b += fp.stat().st_size
                dst_b += out.stat().st_size
                count += 1

    ddemo = GALLERY_OUT / "_demos"
    ddemo.mkdir(parents=True, exist_ok=True)
    seen = set()
    for info in list(manifest.get("multipanel_suite", {}).values()) + list(manifest_2d.get("v2_demos", {}).values()):
        fin = info.get("final_figure")
        if not fin:
            continue
        fn = Path(fin).name
        if fn in seen:
            continue
        seen.add(fn)
        fp = GALLERY_SRC / "_demos" / fn
        if fp.exists():
            out = ddemo / (fp.stem + ".webp")
            Image.open(fp).convert("RGB").save(str(out), "WEBP", quality=86, method=6)
            src_b += fp.stat().st_size
            dst_b += out.stat().st_size
            count += 1

    # 32 张 2D 交互图 + _modes 跨形态预览图 WebP
    for ctype in ("peptide", "ligand", "antibody", "ppi", "_modes"):
        sdir = GALLERY_2D_SRC / ctype
        ddir = GALLERY_2D_OUT / ctype
        ddir.mkdir(parents=True, exist_ok=True)
        if sdir.exists():
            for fp in sorted(sdir.glob("*.png")):
                out = ddir / (fp.stem + ".webp")
                Image.open(fp).convert("RGB").save(str(out), "WEBP", quality=86, method=6)
                src_b += fp.stat().st_size
                dst_b += out.stat().st_size
                count += 1

    return count, round(src_b / (1024 * 1024), 2), round(dst_b / (1024 * 1024), 2)


def _build_html(styles_db, styles_2d_db, palettes_db, layouts_db, manifest, manifest_2d) -> Path:
    group_lookup = {sid: g for g, sids in STYLE_GROUP_MAP.items() for sid in sids}
    styles_list = [
        {"id": sid, **cfg, "group": group_lookup.get(sid, "material"), "summary_en": EN_SUMMARIES.get(sid, cfg.get("summary", ""))}
        for sid, cfg in sorted(styles_db["styles"].items(), key=lambda kv: kv[1]["order"])
    ]
    styles_2d_list = [
        {"id": sid, **cfg}
        for sid, cfg in sorted(styles_2d_db["styles"].items(), key=lambda kv: kv[1]["order"])
    ]

    results_web = {
        ct: {sid: {**info, "image": info.get("image", "").replace(".png", ".webp")} for sid, info in smap.items()}
        for ct, smap in manifest.get("results", {}).items()
    }
    results_2d_web = {
        ct: {sid: {**info, "image": info.get("png", "").replace(".png", ".webp")} for sid, info in smap.items()}
        for ct, smap in manifest_2d.get("results", {}).items()
    }
    suite_web = {
        key: {
            "ctype": v.get("ctype"), "layout": v.get("layout"), "style": v.get("style"),
            "title": v.get("title"), "image": f"gallery/_demos/{Path(v['final_figure']).stem}.webp",
        }
        for key, v in manifest.get("multipanel_suite", {}).items() if v.get("ok")
    }
    v2_demos_web = {
        key: f"gallery/_demos/{Path(v['final_figure']).stem}.webp"
        for key, v in manifest_2d.get("v2_demos", {}).items() if v.get("ok")
    }

    mode_demos_web = {
        key: {**v, "image": v.get("png", "").replace(".png", ".webp")}
        for key, v in manifest_2d.get("mode_demos", {}).items() if v.get("ok")
    }

    payload = {
        "styles": styles_list,
        "styles2d": styles_2d_list,
        "palettes": {k: {**v, "label_en": EN_PALETTE_LABELS.get(k, v.get("label", k))} for k, v in palettes_db["palettes"].items()},
        "results": results_web,
        "results2d": results_2d_web,
        "modeDemos": mode_demos_web,
        "suite": suite_web,
        "v2Demos": v2_demos_web,
    }
    data_json = json.dumps(payload, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>pymol-complex-studio v2.0 · 30 3D + 8 2D Publication Styles</title>
<style>
  :root {{
    --bg:#f4f6fa; --card:#fff; --ink:#141923; --muted:#5a6577; --border:#dce2ea;
    --accent:#0b6bcb; --accent-soft:#e8f1fb; --ok:#137333; --ok-bg:#e6f4ea;
    --warn:#9c5700; --warn-bg:#fef7e0; --radius:14px; --shadow:0 2px 10px rgba(20,25,35,0.06);
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; background:var(--bg); color:var(--ink); }}
  a {{ color:var(--accent); text-decoration:none; }}
  header {{ position:sticky; top:0; z-index:30; background:rgba(255,255,255,.94); backdrop-filter:blur(12px); border-bottom:1px solid var(--border); padding:11px 20px; display:flex; flex-wrap:wrap; gap:10px; align-items:center; justify-content:space-between; }}
  .brand h1 {{ margin:0; font-size:17.5px; font-weight:800; }}
  .brand p {{ margin:2px 0 0; font-size:11.5px; color:var(--muted); }}
  .top-actions {{ display:flex; flex-wrap:wrap; gap:7px; align-items:center; }}
  .seg {{ display:inline-flex; background:#eaeff5; padding:3px; border-radius:10px; gap:2px; }}
  .seg button {{ border:0; background:transparent; padding:5px 10px; border-radius:7px; font-size:12px; color:var(--muted); cursor:pointer; font-weight:600; }}
  .seg button.active {{ background:#fff; color:var(--ink); box-shadow:0 1px 3px rgba(0,0,0,.08); }}
  .lang-btn,.gh-btn {{ border:1px solid var(--border); background:#fff; color:var(--ink); padding:6px 11px; border-radius:9px; font-size:12px; font-weight:600; cursor:pointer; }}
  .gh-btn {{ background:#141923; color:#fff; border-color:#141923; }}
  input[type="search"] {{ border:1px solid var(--border); border-radius:9px; padding:6px 10px; font-size:12px; min-width:155px; outline:none; }}
  .workspace {{ display:grid; grid-template-columns:1fr 390px; gap:18px; padding:18px 20px 48px; max-width:1740px; margin:0 auto; align-items:start; }}
  @media (max-width:1180px) {{ .workspace {{ grid-template-columns:1fr; }} .sidebar {{ position:static !important; }} }}

  .box {{ background:#fff; border:1px solid var(--border); border-radius:16px; padding:15px 17px; box-shadow:var(--shadow); margin-bottom:16px; }}
  .box-head {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; justify-content:space-between; margin-bottom:10px; }}
  .box-head h2,.box-head h3 {{ margin:0; font-size:15px; display:flex; align-items:center; gap:8px; }}
  .pill {{ font-size:11px; padding:2px 9px; border-radius:999px; font-weight:700; }}
  .pill.real {{ background:var(--ok-bg); color:var(--ok); }}
  .pill.live {{ background:var(--warn-bg); color:var(--warn); }}
  .stage-screen {{ border:1px solid var(--border); border-radius:12px; background:#fbfcfe; min-height:280px; padding:12px; display:flex; align-items:center; justify-content:center; }}
  .stage-screen.dark {{ background:#090d16; }}
  .stage-screen.cyano {{ background:#0d2b45; }}
  .stage-screen img.real-mp {{ max-width:100%; max-height:430px; object-fit:contain; border-radius:8px; cursor:zoom-in; }}
  .mock-grid {{ width:100%; display:grid; gap:9px; }}
  .mock-grid.global_inset,.mock-grid.dual_3d_2d {{ grid-template-columns:1fr 1fr; }}
  .mock-grid.triad_openbook,.mock-grid.triad_3d_2d {{ grid-template-columns:1.35fr 1fr 1fr; }}
  .mock-grid.quad_full {{ grid-template-columns:1fr 1fr; }}
  .mock-slot {{ position:relative; border:1px solid #d5dce5; border-radius:10px; background:#fff; padding:22px 7px 7px; min-height:160px; overflow:hidden; display:flex; align-items:center; justify-content:center; }}
  .mock-lbl {{ position:absolute; top:4px; left:8px; font-size:11.5px; font-weight:800; color:#141923; }}
  .mock-slot img {{ max-width:100%; max-height:210px; object-fit:contain; }}
  .mock-slot img.zoomed {{ transform:scale(1.6); }}
  .mock-slot img.flipped {{ transform:scaleX(-1); }}
  .mock-box {{ position:absolute; width:42%; height:42%; border:2px dashed #e05c3e; border-radius:4px; }}
  .suite-strip {{ display:flex; gap:7px; overflow-x:auto; padding-top:10px; margin-top:10px; border-top:1px solid #edf0f5; }}
  .suite-chip {{ flex:0 0 auto; border:1px solid var(--border); background:#fff; border-radius:8px; padding:5px 9px; font-size:11px; cursor:pointer; text-align:left; min-width:138px; }}
  .suite-chip.active {{ border-color:var(--accent); background:var(--accent-soft); color:var(--accent); }}
  .suite-chip small {{ display:block; color:var(--muted); font-size:10px; }}

  .grid-2d {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(230px,1fr)); gap:12px; }}
  .card-2d {{ border:2px solid transparent; border-radius:12px; overflow:hidden; background:#fff; box-shadow:var(--shadow); cursor:pointer; }}
  .card-2d.selected {{ border-color:var(--accent); box-shadow:0 0 0 3px var(--accent-soft); }}
  .card-2d img {{ width:100%; aspect-ratio:4/3; object-fit:contain; display:block; }}
  .card-2d .c2d {{ padding:7px 10px; font-size:12px; font-weight:700; display:flex; justify-content:space-between; }}

  .group-tabs,.tags-row {{ display:flex; flex-wrap:wrap; gap:6px; margin-bottom:10px; align-items:center; }}
  .gtab {{ border:1px solid var(--border); background:#fff; font-weight:600; padding:5px 12px; border-radius:9px; font-size:12px; cursor:pointer; }}
  .gtab.active {{ background:#141923; color:#fff; border-color:#141923; }}
  .chip {{ border:1px solid var(--border); background:#fff; color:var(--muted); border-radius:999px; padding:4px 10px; font-size:11px; cursor:pointer; }}
  .chip.active {{ background:var(--accent); color:#fff; border-color:var(--accent); }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(244px,1fr)); gap:13px; }}
  .card {{ background:#fff; border:2px solid transparent; border-radius:13px; overflow:hidden; box-shadow:var(--shadow); cursor:pointer; display:flex; flex-direction:column; }}
  .card.selected {{ border-color:var(--accent); box-shadow:0 0 0 3px var(--accent-soft); }}
  .thumb {{ position:relative; aspect-ratio:4/3; background:#fff; overflow:hidden; }}
  .thumb.dark {{ background:#090d16; }} .thumb.cyano {{ background:#0d2b45; }}
  .thumb img {{ width:100%; height:100%; object-fit:contain; display:block; }}
  .badge-l,.badge-r,.badge-hot {{ position:absolute; top:6px; font-size:10px; font-weight:700; padding:2px 6px; border-radius:999px; }}
  .badge-l {{ left:6px; background:rgba(20,25,35,.78); color:#fff; }}
  .badge-hot {{ left:36px; background:#fef3c7; color:#b45309; border:1px solid #f59e0b66; }}
  .badge-r {{ right:6px; background:var(--ok-bg); color:var(--ok); }}
  .badge-r.warn {{ background:var(--warn-bg); color:var(--warn); }}
  .cbody {{ padding:9px 11px 11px; display:flex; flex-direction:column; gap:3px; flex:1; }}
  .ctitle {{ font-size:13px; font-weight:700; margin:0; }}
  .cid {{ font-size:10px; color:var(--muted); font-family:ui-monospace,Consolas,monospace; }}
  .cdesc {{ font-size:11px; color:var(--muted); line-height:1.42; margin:2px 0; flex:1; }}

  .sidebar {{ position:sticky; top:70px; background:#fff; border:1px solid var(--border); border-radius:15px; padding:14px; box-shadow:var(--shadow); max-height:calc(100vh - 88px); overflow-y:auto; }}
  .sidebar h2 {{ margin:0 0 2px; font-size:14.5px; }}
  .sidebar .sub {{ margin:0 0 10px; font-size:11px; color:var(--muted); }}
  .field {{ margin-bottom:10px; }}
  .field label {{ display:block; font-size:11px; font-weight:700; margin-bottom:3px; color:#1f2937; }}
  .field select {{ width:100%; padding:5px 8px; border-radius:7px; border:1px solid var(--border); background:#fff; font-size:12px; }}
  .layout-pills {{ display:grid; grid-template-columns:1fr 1fr; gap:4px; }}
  .lpill {{ border:1px solid var(--border); background:#f8fafc; border-radius:7px; padding:5px 6px; font-size:11px; font-weight:600; cursor:pointer; color:#334155; }}
  .lpill.active {{ border-color:var(--accent); background:var(--accent-soft); color:var(--accent); }}
  .color-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:6px; }}
  .cpick {{ display:flex; align-items:center; justify-content:space-between; gap:5px; border:1px solid var(--border); border-radius:7px; padding:4px 7px; font-size:11px; }}
  .cpick input[type="color"] {{ width:24px; height:20px; border:0; background:none; padding:0; cursor:pointer; }}
  .reset-btn {{ border:1px solid var(--border); background:#f8fafc; font-size:11px; padding:3px 8px; border-radius:6px; cursor:pointer; float:right; }}
  .ov-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:4px; }}
  .ov-item {{ display:flex; align-items:center; gap:5px; font-size:11px; padding:4px 6px; border:1px solid var(--border); border-radius:7px; cursor:pointer; }}
  .code-tabs {{ display:flex; gap:4px; margin-bottom:5px; }}
  .code-tabs button {{ flex:1; padding:5px 8px; font-size:11px; border:1px solid var(--border); background:#f5f7fa; border-radius:7px; cursor:pointer; font-weight:600; color:var(--muted); }}
  .code-tabs button.active {{ background:var(--accent-soft); color:var(--accent); border-color:var(--accent); }}
  .prompt-box {{ width:100%; min-height:105px; padding:8px; font-family:ui-monospace,Consolas,monospace; font-size:10.5px; line-height:1.45; border:1px solid var(--border); border-radius:8px; background:#f8fafc; resize:vertical; }}
  .copy-btn {{ margin-top:6px; width:100%; padding:9px; border:0; border-radius:9px; background:var(--accent); color:#fff; font-size:12.5px; font-weight:700; cursor:pointer; }}
  details {{ border:1px solid var(--border); border-radius:9px; padding:7px 9px; margin-bottom:9px; background:#fafbfd; }}
  summary {{ font-size:11.5px; font-weight:700; cursor:pointer; color:#1e293b; }}

  .modal-bg {{ position:fixed; inset:0; background:rgba(10,14,20,.74); display:none; align-items:center; justify-content:center; z-index:60; padding:20px; }}
  .modal-bg.open {{ display:flex; }}
  .modal {{ background:#fff; border-radius:16px; max-width:1180px; width:100%; max-height:92vh; overflow:auto; padding:16px 18px; }}
  .modal img {{ max-width:100%; border-radius:10px; border:1px solid var(--border); display:block; margin:0 auto; }}
  .toast {{ position:fixed; bottom:24px; left:50%; transform:translateX(-50%); background:#141923; color:#fff; padding:9px 18px; border-radius:999px; font-size:12.5px; opacity:0; pointer-events:none; transition:opacity .2s; z-index:80; }}
  .toast.show {{ opacity:1; }}
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>pymol-complex-studio <span style="font-size:12px;color:var(--accent);font-weight:700;">v2.0</span></h1>
    <p id="subTitle"></p>
  </div>
  <div class="top-actions">
    <div class="seg" id="typeSeg"></div>
    <input type="search" id="searchBox" placeholder="Search / 搜索..." />
    <button class="lang-btn" id="langBtn">EN / 中文</button>
    <a class="gh-btn" href="{REPO_URL}" target="_blank" rel="noopener">GitHub</a>
  </div>
</header>

<div class="workspace">
  <main>
    <!-- 1. 实时效果预览舞台（含 3D / 多面板 / 3D+2D 联动！） -->
    <section class="box">
      <div class="box-head">
        <h2><span id="stageTitle"></span> <span class="pill real" id="stageBadge"></span></h2>
        <div class="seg" id="stageLayoutSeg"></div>
      </div>
      <div class="stage-screen" id="stageScreen"></div>
      <div class="suite-strip" id="suiteStrip"></div>
    </section>

    <!-- 2. 8 套顶刊 2D 相互作用图画廊 -->
    <section class="box">
      <div class="box-head"><h3 id="g2dTitle"></h3></div>
      <div class="grid-2d" id="grid2d"></div>
    </section>

    <!-- 3. 30 种 3D 风格画廊（默认全部 30 种，最热门排前） -->
    <div class="group-tabs" id="groupBar"></div>
    <div class="tags-row" id="tagBar"></div>
    <div class="grid" id="styleGrid"></div>
  </main>

  <aside class="sidebar">
    <h2 id="selTitle"></h2>
    <p class="sub" id="selSub"></p>

    <div class="field">
      <label id="lblLayout"></label>
      <div class="layout-pills" id="layoutPills"></div>
    </div>

    <div class="field">
      <label id="lblPalette"></label>
      <select id="paletteSel"></select>
    </div>

    <div class="field">
      <label id="lblStyle2d"></label>
      <select id="style2dSel"></select>
    </div>

    <div class="field">
      <label id="lblMode2d"></label>
      <select id="mode2dSel"></select>
    </div>

    <details open>
      <summary id="sumRoles">自由配色（受体 / 伴侣 / 配体）</summary>
      <button class="reset-btn" id="resetRoleColors" style="margin-top:-18px;">重置</button>
      <div class="color-grid" style="margin-top:8px;">
        <div class="cpick"><span>受体 Receptor</span><input type="color" id="cReceptor" value="#d9dee4" /></div>
        <div class="cpick"><span>伴侣/肽 Partner</span><input type="color" id="cPartner" value="#0f766e" /></div>
        <div class="cpick"><span>配体 Ligand</span><input type="color" id="cLigand" value="#2e9e6b" /></div>
        <div class="cpick"><span>热点 Hotspot</span><input type="color" id="cHotspot" value="#e76f51" /></div>
      </div>
    </details>

    <details open>
      <summary id="sumLabel">关键残基标注（模式 / 格式 / 颜色）</summary>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:8px 0;">
        <select id="labelModeSel">
          <option value="callout_outer">外环引线式</option>
          <option value="capsule_inline">贴近胶囊式</option>
          <option value="plain_text">纯文字无修饰 (防遮挡)</option>
          <option value="native">PyMOL 原生</option>
          <option value="none">关闭标注</option>
        </select>
        <select id="labelFmtSel">
          <option value="short">Leu54 (简洁)</option>
          <option value="chain">Leu54(A) (含链)</option>
          <option value="oneletter">L54 (单字母)</option>
        </select>
      </div>
      <div class="color-grid">
        <div class="cpick"><span>文字色 Text</span><input type="color" id="cLblTxt" value="#161a20" /></div>
        <div class="cpick" id="wrapLblBg"><span>胶囊底色 Fill</span><input type="color" id="cLblBg" value="#ffffff" /></div>
        <div class="cpick" id="wrapLblBrd"><span>边框色 Border</span><input type="color" id="cLblBrd" value="#b4bcc8" /></div>
        <div class="cpick" id="wrapLblLine"><span>引线色 Line</span><input type="color" id="cLblLine" value="#343c48" /></div>
      </div>
      <div id="plainHint" style="display:none;margin-top:5px;font-size:10.5px;color:var(--muted);">纯文字模式无底色/边框/引线，自动避开结构；仅文字色与字号生效。</div>
      <div style="display:flex;align-items:center;gap:8px;margin-top:6px;font-size:11px;">
        <span>字号倍率</span>
        <input type="range" id="lblScale" min="0.8" max="1.4" step="0.05" value="1.0" style="flex:1;" />
        <span id="lblScaleVal">1.00</span>
      </div>
    </details>

    <div class="field">
      <div class="ov-grid" id="ovGrid"></div>
    </div>

    <div class="field" style="display:flex;gap:10px;font-size:11px;flex-wrap:wrap;">
      <label class="ov-item" style="flex:1;"><input type="checkbox" id="chkExportTsv" checked /><span>.contacts.tsv</span></label>
      <label class="ov-item" style="flex:1;"><input type="checkbox" id="chkReportHtml" checked /><span>交互报告 HTML</span></label>
    </div>

    <div class="field">
      <div class="code-tabs">
        <button id="tabAgent" class="active"></button>
        <button id="tabCli"></button>
      </div>
      <textarea class="prompt-box" id="promptBox" readonly></textarea>
      <button class="copy-btn" id="copyBtn"></button>
    </div>
  </aside>
</div>

<div class="modal-bg" id="imgModal"><div class="modal"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;"><strong id="modalTitle"></strong><button id="closeModal" style="border:0;background:#edf0f4;border-radius:7px;padding:5px 11px;cursor:pointer;font-weight:700;">×</button></div><img id="modalImg" /></div></div>
<div class="toast" id="toast"></div>

<script>
const DATA = {data_json};
const I18N = {{
  zh: {{
    subTitle:"30 种 3D 风格（热门置顶）× 8 套 2D 矢量图 × 自由取色 × 外环/胶囊/纯文字标注",
    types:[["peptide","多肽 (1YCR)"],["ligand","小分子 (1T46)"],["antibody","抗体 (1VFB)"],["ppi","PPI (1BRS)"]],
    groups:[["all","全部 (30)"],["hot","★ 热门 (8)"],["material","光影材质"],["geometry","几何表征"],["surface","表面属性"],["specialty","专题场景"],["poster","封面线稿"]],
    tags:{{all:"全部",outline:"描边",matte:"哑光",ao:"AO",glossy:"光泽",surface:"表面",functional:"数据映射",transparent:"透明",minimal:"极简",dark:"暗黑",sketch:"线稿"}},
    ov:[["hbonds","氢键"],["saltbridge","盐桥"],["pi_stack","π-π"],["hydrophobic","疏水"],["halogen","卤键"],["cation_pi","阳离子-π"],["metal","金属配位"],["water_bridge","水桥"],["hotspots","热点"],["labels","残基标签"]],
    layouts:[["single","单图 3D"],["global_inset","双联 3D"],["triad_openbook","三联 翻书"],["quad_full","四联 3D"],["dual_3d_2d","双联 3D+2D"],["triad_3d_2d","三联 3D+2D"]],
    stageTitle:(c,l)=>`实时效果预览 · ${{c}} · ${{l}}`,
    badgeReal:"真实 PyMOL 多面板成图（点击放大）", badgeSingle:"真实 PyMOL 单图（点击放大）", badgeLive:"实时布局联动示意（3D+2D 可实时切换）",
    g2dTitle:"RDKit 出版级 2D 相互作用图画廊（Maestro / LigPlot+ / 接触热图 / 环形弦图 / 化学残基 · 双输出 SVG+PNG）",
    lblLayout:"布局切换（立即预览效果）", lblPalette:"3D 配色板（15 套）", lblStyle2d:"2D 配色皮肤（8 套）", lblMode2d:"2D 图形态 (--mode-2d)",
    modes2d:[["auto","自动推荐（Maestro/化学残基/热图）"],["maestro","Maestro 口袋色带 (小分子)"],["ligplot","经典 LigPlot+ 红睫毛 (小分子)"],["chem_res","RDKit 化学残基 DimPlot (大分子)"],["contact_map","界面接触矩阵热图 (大分子)"],["chord","环形弦图 Chord (大分子)"]],
    tabAgent:"Agent 口令", tabCli:"CLI 命令", copyAgent:"复制 Agent 定制口令", copyCli:"复制 CLI 终端命令",
    toast:"已复制到剪贴板！", defaultPal:"跟随风格默认", hotBadge:"★ 热门",
    plainHint:"纯文字模式无底色/边框/引线，自动避开结构；仅文字色与字号生效。"
  }},
  en: {{
    subTitle:"30 3D Styles (Popular First) × 8 2D Vector Maps × Custom Colors × Callout/Capsule/Plain Text",
    types:[["peptide","Peptide (1YCR)"],["ligand","Ligand (1T46)"],["antibody","Antibody (1VFB)"],["ppi","PPI (1BRS)"]],
    groups:[["all","All (30)"],["hot","★ Popular (8)"],["material","Material"],["geometry","Geometry"],["surface","Surface/Data"],["specialty","Specialty"],["poster","Cover/Ink"]],
    tags:{{all:"All",outline:"Outline",matte:"Matte",ao:"AO",glossy:"Glossy",surface:"Surface",functional:"Data Map",transparent:"Glass",minimal:"Minimal",dark:"Dark",sketch:"Sketch"}},
    ov:[["hbonds","H-bonds"],["saltbridge","Salt"],["pi_stack","π-π"],["hydrophobic","Hydroph."],["halogen","Halogen"],["cation_pi","Cation-π"],["metal","Metal"],["water_bridge","Water br."],["hotspots","Hotspots"],["labels","Labels"]],
    layouts:[["single","Single 3D"],["global_inset","2-Panel 3D"],["triad_openbook","Open-book"],["quad_full","4-Panel 3D"],["dual_3d_2d","3D + 2D Dual"],["triad_3d_2d","3D + 2D Triad"]],
    stageTitle:(c,l)=>`Live Preview · ${{c}} · ${{l}}`,
    badgeReal:"Real PyMOL Multi-Panel Render (click to zoom)", badgeSingle:"Real PyMOL Single Render (click to zoom)", badgeLive:"Live Linked Mockup (3D + 2D)",
    g2dTitle:"RDKit Publication-Grade 2D Gallery (Maestro / LigPlot+ / Contact Map / Chord / ChemRes · SVG + PNG)",
    lblLayout:"Layout (Instant Preview)", lblPalette:"3D Palette (15 sets)", lblStyle2d:"2D Theme (8 sets)", lblMode2d:"2D Representation (--mode-2d)",
    modes2d:[["auto","Auto (Maestro / ChemRes / Heatmap)"],["maestro","Maestro Pocket Ribbon (ligand)"],["ligplot","Classic LigPlot+ (ligand)"],["chem_res","RDKit ChemRes DimPlot (macro)"],["contact_map","Contact Map Heatmap (macro)"],["chord","Circular Chord Diagram (macro)"]],
    tabAgent:"Agent Prompt", tabCli:"CLI Command", copyAgent:"Copy Agent Prompt", copyCli:"Copy CLI Command",
    toast:"Copied to clipboard!", defaultPal:"Style default", hotBadge:"★ Top",
    plainHint:"Plain text has no box, border, or leader and auto-avoids structures; only text color & scale apply."
  }}
}};

const HOT_IDS = new Set(["nature_crisp","baker_rfd","jmc_medchem_pocket","chimerax_soft","cell_cylindrical","apbs_electrostatic","yrb_interface","alphafold_plddt"]);

let lang = localStorage.getItem("pcs_lang") || (navigator.language.startsWith("zh") ? "zh" : "en");
let state = {{
  ctype:"ligand", group:"all", tag:"all", q:"", selected:"jmc_medchem_pocket",
  style2d:"nature_crisp_2d", mode2d:"auto", palette:"", layout:"dual_3d_2d", dpi:"300",
  overlays:new Set(["hbonds","saltbridge","pi_stack","labels"]), exportContacts:true, reportHtml:true, codeMode:"agent",
  roleColors:{{receptor:null, partner:null, ligand:null, hotspot:null}},
  labelMode:"capsule_inline", labelFormat:"short",
  labelColors:{{color:null, bg:null, border:null, line_color:null}}, labelScale:1.0
}};
const T = () => I18N[lang];
const sName = s => lang==="zh"?s.name_cn:s.name_en;
const sDesc = s => lang==="zh"?s.summary:s.summary_en;
const typeLbl = k => (T().types.find(x=>x[0]===k)||[k,k])[1];
const layLbl = k => (T().layouts.find(x=>x[0]===k)||[k,k])[1];

function renderStatic() {{
  document.getElementById("subTitle").textContent = T().subTitle;
  document.getElementById("g2dTitle").textContent = T().g2dTitle;
  document.getElementById("plainHint").textContent = T().plainHint;
  document.getElementById("lblLayout").textContent = T().lblLayout;
  document.getElementById("lblPalette").textContent = T().lblPalette;
  document.getElementById("lblStyle2d").textContent = T().lblStyle2d;
  document.getElementById("lblMode2d").textContent = T().lblMode2d;
  document.getElementById("tabAgent").textContent = T().tabAgent;
  document.getElementById("tabCli").textContent = T().tabCli;
  document.getElementById("copyBtn").textContent = state.codeMode==="agent"?T().copyAgent:T().copyCli;

  const ts = document.getElementById("typeSeg");
  ts.innerHTML = T().types.map(([k,l])=>`<button data-t="${{k}}" class="${{state.ctype===k?'active':''}}">${{l}}</button>`).join("");
  ts.querySelectorAll("button").forEach(b=>b.onclick=()=>{{state.ctype=b.dataset.t; renderAll();}});

  const sls = document.getElementById("stageLayoutSeg");
  sls.innerHTML = T().layouts.map(([k,l])=>`<button data-l="${{k}}" class="${{state.layout===k?'active':''}}">${{l}}</button>`).join("");
  sls.querySelectorAll("button").forEach(b=>b.onclick=()=>{{state.layout=b.dataset.l; renderStatic(); renderStage(); renderLayoutPills(); updatePrompt();}});

  const pSel = document.getElementById("paletteSel");
  pSel.innerHTML = `<option value="">${{T().defaultPal}}</option>` + Object.entries(DATA.palettes).map(([id,p])=>`<option value="${{id}}" ${{state.palette===id?'selected':''}}>${{lang==='zh'?p.label:p.label_en}}</option>`).join("");
  pSel.onchange = ()=>{{state.palette=pSel.value; updatePrompt();}};

  const s2Sel = document.getElementById("style2dSel");
  s2Sel.innerHTML = DATA.styles2d.map(s=>`<option value="${{s.id}}" ${{state.style2d===s.id?'selected':''}}>${{sName(s)}} (${{s.id}})</option>`).join("");
  s2Sel.onchange = ()=>{{state.style2d=s2Sel.value; render2dGallery(); renderStage(); updatePrompt();}};

  const m2Sel = document.getElementById("mode2dSel");
  m2Sel.innerHTML = T().modes2d.map(([k,l])=>`<option value="${{k}}" ${{state.mode2d===k?'selected':''}}>${{l}}</option>`).join("");
  m2Sel.onchange = ()=>{{state.mode2d=m2Sel.value; renderStage(); updatePrompt();}};

  const ovG = document.getElementById("ovGrid");
  ovG.innerHTML = T().ov.map(([id,l])=>`<label class="ov-item"><input type="checkbox" value="${{id}}" ${{state.overlays.has(id)?'checked':''}}/><span>${{l}}</span></label>`).join("");
  ovG.querySelectorAll("input").forEach(cb=>cb.onchange=()=>{{cb.checked?state.overlays.add(cb.value):state.overlays.delete(cb.value); updatePrompt();}});
}}

function renderLayoutPills() {{
  const box = document.getElementById("layoutPills");
  box.innerHTML = T().layouts.map(([k,l])=>`<button class="lpill ${{state.layout===k?'active':''}}" data-l="${{k}}">${{l}}</button>`).join("");
  box.querySelectorAll("button").forEach(b=>b.onclick=()=>{{state.layout=b.dataset.l; renderStatic(); renderStage(); renderLayoutPills(); updatePrompt();}});
}}

function renderStage() {{
  const st = DATA.styles.find(x=>x.id===state.selected) || DATA.styles[0];
  const screen = document.getElementById("stageScreen");
  const badge = document.getElementById("stageBadge");
  document.getElementById("stageTitle").textContent = T().stageTitle(typeLbl(state.ctype), layLbl(state.layout));
  const bg = (st.bg_color||"").toLowerCase();
  screen.className = "stage-screen" + (bg==="#090d16"?" dark":(bg==="#0d2b45"?" cyano":""));

  const sk = `${{state.ctype}}__${{state.layout}}`;
  const realMp = DATA.suite[sk];
  const sRes = (DATA.results[state.ctype]||{{}})[state.selected] || {{}};
  const modeDemo = state.mode2d !== "auto" ? (DATA.modeDemos||{{}})[`${{state.ctype}}__${{state.mode2d}}`] : null;
  const r2d = modeDemo || (DATA.results2d[state.ctype]||{{}})[state.style2d] || {{}};

  if (state.layout === "single") {{
    badge.className="pill real"; badge.textContent=T().badgeSingle;
    screen.innerHTML = sRes.image ? `<img class="real-mp" src="${{sRes.image}}" onclick="zoom('${{sRes.image}}','${{sName(st)}}')"/>` : "";
  }} else if (state.layout === "dual_3d_2d" && state.ctype === "ligand" && state.selected === "jmc_medchem_pocket" && state.mode2d === "auto" && DATA.v2Demos.v2_dual_3d_2d) {{
    badge.className="pill real"; badge.textContent=T().badgeReal;
    screen.innerHTML = `<img class="real-mp" src="${{DATA.v2Demos.v2_dual_3d_2d}}" onclick="zoom('${{DATA.v2Demos.v2_dual_3d_2d}}','3D Pocket + RDKit Maestro 2D')"/>`;
  }} else if (state.layout === "triad_3d_2d" && state.ctype === "peptide" && state.selected === "baker_rfd" && state.mode2d === "auto" && DATA.v2Demos.v2_triad_3d_2d) {{
    badge.className="pill real"; badge.textContent=T().badgeReal;
    screen.innerHTML = `<img class="real-mp" src="${{DATA.v2Demos.v2_triad_3d_2d}}" onclick="zoom('${{DATA.v2Demos.v2_triad_3d_2d}}','3D + Close-up + RDKit DimPlot')"/>`;
  }} else if (realMp && realMp.style === state.selected) {{
    badge.className="pill real"; badge.textContent=T().badgeReal;
    screen.innerHTML = `<img class="real-mp" src="${{realMp.image}}" onclick="zoom('${{realMp.image}}','${{realMp.title}}')"/>`;
  }} else {{
    badge.className="pill live"; badge.textContent=T().badgeLive;
    const src = sRes.image || "";
    const d2 = r2d.image || "";
    const m = {{
      global_inset:`<div class="mock-slot"><div class="mock-lbl">a Overall</div><img src="${{src}}"/><div class="mock-box"></div></div><div class="mock-slot"><div class="mock-lbl">b Close-up</div><img class="zoomed" src="${{src}}"/></div>`,
      triad_openbook:`<div class="mock-slot"><div class="mock-lbl">a Overview</div><img src="${{src}}"/></div><div class="mock-slot"><div class="mock-lbl">b Receptor</div><img src="${{src}}"/></div><div class="mock-slot"><div class="mock-lbl">c Partner</div><img class="flipped" src="${{src}}"/></div>`,
      quad_full:`<div class="mock-slot"><div class="mock-lbl">a Overall</div><img src="${{src}}"/><div class="mock-box"></div></div><div class="mock-slot"><div class="mock-lbl">b Detail</div><img class="zoomed" src="${{src}}"/></div><div class="mock-slot"><div class="mock-lbl">c Receptor</div><img src="${{src}}"/></div><div class="mock-slot"><div class="mock-lbl">d Partner</div><img class="flipped" src="${{src}}"/></div>`,
      dual_3d_2d:`<div class="mock-slot"><div class="mock-lbl">a 3D View</div><img src="${{src}}"/></div><div class="mock-slot"><div class="mock-lbl">b 2D Map (${{state.style2d}})</div><img src="${{d2}}"/></div>`,
      triad_3d_2d:`<div class="mock-slot"><div class="mock-lbl">a 3D Overview</div><img src="${{src}}"/><div class="mock-box"></div></div><div class="mock-slot"><div class="mock-lbl">b 3D Zoom</div><img class="zoomed" src="${{src}}"/></div><div class="mock-slot"><div class="mock-lbl">c 2D Map</div><img src="${{d2}}"/></div>`
    }}[state.layout] || "";
    screen.innerHTML = `<div class="mock-grid ${{state.layout}}">${{m}}</div>`;
  }}

  const strip = document.getElementById("suiteStrip");
  strip.innerHTML = Object.entries(DATA.suite).map(([k,v])=>{{
    const act = (state.ctype===v.ctype && state.layout===v.layout && state.selected===v.style);
    const so = DATA.styles.find(x=>x.id===v.style);
    return `<button class="suite-chip ${{act?'active':''}}" data-k="${{k}}"><strong>${{typeLbl(v.ctype)}} · ${{v.layout.replace('_',' ')}}</strong><small>${{so?sName(so):v.style}}</small></button>`;
  }}).join("");
  strip.querySelectorAll("button").forEach(b=>b.onclick=()=>{{const v=DATA.suite[b.dataset.k]; state.ctype=v.ctype; state.layout=v.layout; state.selected=v.style; renderAll();}});
}}

function render2dGallery() {{
  const map = DATA.results2d[state.ctype] || {{}};
  const g = document.getElementById("grid2d");
  g.innerHTML = DATA.styles2d.map(s=>{{
    const r = map[s.id] || {{}};
    return `<div class="card-2d ${{state.style2d===s.id?'selected':''}}" data-s2="${{s.id}}">
      <img src="${{r.image||''}}" loading="lazy"/>
      <div class="c2d"><span>${{sName(s)}}</span><span style="font-size:10px;color:var(--muted);">${{s.id}}</span></div>
    </div>`;
  }}).join("");
  g.querySelectorAll(".card-2d").forEach(c=>c.onclick=()=>{{
    state.style2d = c.dataset.s2;
    if (!state.layout.includes("2d")) state.layout = "dual_3d_2d";
    renderStatic(); render2dGallery(); renderStage(); renderLayoutPills(); updatePrompt();
  }});
}}

function renderGroups() {{
  const gb = document.getElementById("groupBar");
  gb.innerHTML = T().groups.map(([k,l])=>`<button class="gtab ${{state.group===k?'active':''}}" data-g="${{k}}">${{l}}</button>`).join("");
  gb.querySelectorAll("button").forEach(b=>b.onclick=()=>{{state.group=b.dataset.g; renderGroups(); renderGrid();}});
  const tb = document.getElementById("tagBar");
  tb.innerHTML = Object.entries(T().tags).map(([k,l])=>`<button class="chip ${{state.tag===k?'active':''}}" data-tag="${{k}}">${{l}}</button>`).join("");
  tb.querySelectorAll("button").forEach(b=>b.onclick=()=>{{state.tag=b.dataset.tag; renderGroups(); renderGrid();}});
}}

function renderGrid() {{
  const q = state.q.trim().toLowerCase();
  const list = DATA.styles.filter(s => (state.group==="all"||(state.group==="hot"?HOT_IDS.has(s.id):s.group===state.group)) && (state.tag==="all"||(s.category||[]).includes(state.tag)) && (!q || `${{s.id}} ${{s.name_cn}} ${{s.name_en}} ${{s.summary}}`.toLowerCase().includes(q)));
  const g = document.getElementById("styleGrid");
  g.innerHTML = list.map(s=>{{
    const r = ((DATA.results[state.ctype]||{{}})[s.id]) || {{}};
    const bg = (s.bg_color||"").toLowerCase();
    const cls = bg==="#090d16"?"dark":(bg==="#0d2b45"?"cyano":"");
    const hot = HOT_IDS.has(s.id) ? `<span class="badge-hot">${{T().hotBadge}}</span>` : "";
    return `<div class="card ${{state.selected===s.id?'selected':''}}" data-id="${{s.id}}">
      <div class="thumb ${{cls}}">${{r.image?`<img src="${{r.image}}" loading="lazy"/>`:""}}<span class="badge-l">#${{s.order}}</span>${{hot}}${{r.ok?`<span class="badge-r ${{r.electrostatics_fallback?'warn':''}}">${{r.electrostatics_fallback?'ESP':'OK'}}</span>`:""}}</div>
      <div class="cbody"><h3 class="ctitle">${{sName(s)}}</h3><span class="cid">${{s.id}}</span><p class="cdesc">${{sDesc(s)}}</p></div>
    </div>`;
  }}).join("");
  g.querySelectorAll(".card").forEach(c=>c.onclick=()=>{{state.selected=c.dataset.id; renderGrid(); updateSidebar(); renderStage();}});
}}

function updateSidebar() {{
  const st = DATA.styles.find(x=>x.id===state.selected);
  if (!st) return;
  document.getElementById("selTitle").textContent = `#${{st.order}} ${{sName(st)}}`;
  document.getElementById("selSub").textContent = `${{st.id}} · ${{st.reference}}`;
  renderLayoutPills();
  updatePrompt();
}}

function updatePrompt() {{
  const st = DATA.styles.find(x=>x.id===state.selected);
  const pal = state.palette || (st ? st.default_palette : "baker_pastel");
  const ov = state.overlays.size ? Array.from(state.overlays).join(",") : "none";
  const rc = state.roleColors, lc = state.labelColors;
  const want2d = state.layout.includes("2d");

  const cliParts = [
    `$(python scripts/find_pymol.py) scripts/render_complex.py --input YOUR_COMPLEX.pdb`,
    `--style ${{state.selected}} --palette ${{pal}} --type ${{state.ctype}} --layout ${{state.layout}}`,
    `--overlays ${{ov}} --label-mode ${{state.labelMode}} --label-format ${{state.labelFormat}} --label-size ${{state.labelScale}}`
  ];
  if (want2d) cliParts.push(`--diagram-2d --style-2d ${{state.style2d}} --mode-2d ${{state.mode2d}}`);
  if (state.exportContacts) cliParts.push(`--export-contacts`);
  if (state.reportHtml) cliParts.push(`--report-html`);
  if (rc.receptor) cliParts.push(`--receptor-color "${{rc.receptor}}"`);
  if (rc.partner) cliParts.push(`--partner-color "${{rc.partner}}"`);
  if (rc.ligand) cliParts.push(`--ligand-color "${{rc.ligand}}"`);
  if (rc.hotspot) cliParts.push(`--hotspot-color "${{rc.hotspot}}"`);
  if (lc.color) cliParts.push(`--label-color "${{lc.color}}"`);
  if (state.labelMode !== "plain_text") {{
    if (lc.bg) cliParts.push(`--label-bg "${{lc.bg}}"`);
    if (lc.border) cliParts.push(`--label-border "${{lc.border}}"`);
    if (lc.line_color) cliParts.push(`--label-line-color "${{lc.line_color}}"`);
  }}
  cliParts.push(`--dpi ${{state.dpi}} --outdir ./pymol_output`);

  const kv = [
    `风格: ${{state.selected}}`, `配色: ${{pal}}`, `类型: ${{state.ctype}}`, `布局: ${{state.layout}}`,
    `叠加: ${{ov}}`, `标注: ${{state.labelMode}}(${{state.labelFormat}}, x${{state.labelScale}})`,
  ];
  if (want2d) kv.push(`2D风格: ${{state.style2d}} (${{state.mode2d}})`);
  if (state.exportContacts) kv.push(`导出TSV: yes`);
  if (state.reportHtml) kv.push(`交互HTML报告: yes`);
  const customC = Object.entries(rc).filter(([,v])=>v).map(([k,v])=>`${{k}}=${{v}}`);
  const customL = Object.entries(lc).filter(([,v])=>v).map(([k,v])=>`lbl_${{k}}=${{v}}`);
  if (customC.length) kv.push(`角色色: ${{customC.join(",")}}`);
  if (customL.length) kv.push(`标签色: ${{customL.join(",")}}`);

  document.getElementById("promptBox").value = state.codeMode==="agent"
    ? `使用 pymol-complex-studio 渲染：\n${{kv.join(" | ")}}`
    : cliParts.join(" \\\n  ");
}}

function zoom(src, title) {{
  document.getElementById("modalTitle").textContent = title;
  document.getElementById("modalImg").src = src;
  document.getElementById("imgModal").classList.add("open");
}}
function showToast(m) {{ const t=document.getElementById("toast"); t.textContent=m; t.classList.add("show"); setTimeout(()=>t.classList.remove("show"),1800); }}
function syncLabelUI() {{
  const isPlain = state.labelMode === "plain_text";
  ["wrapLblBg","wrapLblBrd","wrapLblLine"].forEach(id=>{{ const el=document.getElementById(id); if(el) el.style.opacity = isPlain ? "0.38" : "1"; }});
  const ph = document.getElementById("plainHint"); if(ph) ph.style.display = isPlain ? "block" : "none";
}}
function renderAll() {{ renderStatic(); render2dGallery(); renderGroups(); renderGrid(); updateSidebar(); renderStage(); syncLabelUI(); }}

document.getElementById("langBtn").onclick = ()=>{{lang=lang==="zh"?"en":"zh"; localStorage.setItem("pcs_lang",lang); renderAll();}};
document.getElementById("searchBox").oninput = e=>{{state.q=e.target.value; renderGrid();}};
document.getElementById("labelModeSel").onchange = e=>{{state.labelMode=e.target.value; syncLabelUI(); updatePrompt();}};
document.getElementById("chkExportTsv").onchange = e=>{{state.exportContacts=e.target.checked; updatePrompt();}};
document.getElementById("chkReportHtml").onchange = e=>{{state.reportHtml=e.target.checked; updatePrompt();}};
document.getElementById("labelFmtSel").onchange = e=>{{state.labelFormat=e.target.value; updatePrompt();}};
document.getElementById("lblScale").oninput = e=>{{state.labelScale=parseFloat(e.target.value); document.getElementById("lblScaleVal").textContent=state.labelScale.toFixed(2); updatePrompt();}};
[["cReceptor","receptor"],["cPartner","partner"],["cLigand","ligand"],["cHotspot","hotspot"]].forEach(([id,k])=>document.getElementById(id).oninput=e=>{{state.roleColors[k]=e.target.value; updatePrompt();}});
[["cLblTxt","color"],["cLblBg","bg"],["cLblBrd","border"],["cLblLine","line_color"]].forEach(([id,k])=>document.getElementById(id).oninput=e=>{{state.labelColors[k]=e.target.value; updatePrompt();}});
document.getElementById("resetRoleColors").onclick = ()=>{{state.roleColors={{receptor:null,partner:null,ligand:null,hotspot:null}}; state.labelColors={{color:null,bg:null,border:null,line_color:null}}; updatePrompt(); showToast("已恢复风格默认色");}};
document.getElementById("tabAgent").onclick = ()=>{{state.codeMode="agent"; document.getElementById("tabAgent").classList.add("active"); document.getElementById("tabCli").classList.remove("active"); document.getElementById("copyBtn").textContent=T().copyAgent; updatePrompt();}};
document.getElementById("tabCli").onclick = ()=>{{state.codeMode="cli"; document.getElementById("tabCli").classList.add("active"); document.getElementById("tabAgent").classList.remove("active"); document.getElementById("copyBtn").textContent=T().copyCli; updatePrompt();}};
document.getElementById("closeModal").onclick = ()=>document.getElementById("imgModal").classList.remove("open");
document.getElementById("imgModal").onclick = e=>{{if(e.target.id==="imgModal") e.target.classList.remove("open");}};
document.getElementById("copyBtn").onclick = async ()=>{{const v=document.getElementById("promptBox").value; try{{await navigator.clipboard.writeText(v);}}catch{{document.getElementById("promptBox").select();document.execCommand("copy");}} showToast(T().toast);}};

renderAll();
</script>
</body>
</html>
"""
    out = DOCS_DIR / "index.html"
    out.write_text(html, encoding="utf-8")
    return out


def main():
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    styles_db = json.loads((SKILL_ROOT / "config" / "styles.json").read_text(encoding="utf-8"))
    styles_2d_db = json.loads((SKILL_ROOT / "config" / "styles_2d.json").read_text(encoding="utf-8"))
    palettes_db = json.loads((SKILL_ROOT / "config" / "palettes.json").read_text(encoding="utf-8"))
    layouts_db = json.loads((SKILL_ROOT / "config" / "layouts.json").read_text(encoding="utf-8"))
    manifest = json.loads((GALLERY_SRC / "manifest.json").read_text(encoding="utf-8"))
    manifest_2d = json.loads((GALLERY_2D_SRC / "manifest_2d.json").read_text(encoding="utf-8"))

    cnt, png_mb, webp_mb = _convert_all_webp(manifest, manifest_2d)
    idx = _build_html(styles_db, styles_2d_db, palettes_db, layouts_db, manifest, manifest_2d)
    print(f"WebP converted: {cnt} files | {png_mb} MB PNG -> {webp_mb} MB WebP")
    print(f"v2.0 Showcase HTML: {idx} ({idx.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
