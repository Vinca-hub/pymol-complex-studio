# -*- coding: utf-8 -*-
"""
GitHub 开源展台一键构建脚本（30 种风格 × 15 套配色 × 12 张交互式多面板实测矩阵）：
1. docs/hero_grid.png         — 30 种招牌风格 6×5 对比总览大海报（供 README 首屏）
2. docs/hero_multipanel.png   — 4 类复合物代表多面板 2×2 大拼板
3. docs/gallery/**/*.webp     — 120 张单图 + 12 张多面板主图轻量 WebP
4. docs/index.html            — 中英双语交互展示台（支持：
   - EN / 中文切换
   - 30 种风格 6 大主题分组 + 细标签筛选 + 搜索
   - 2–4 套并排对比 + Before/After 拖动滑块 + 参数详情弹窗
   - 【新增】交互式多面板实时预览器：切换 复合物 × 布局 × 风格 立刻看到真实成图或实时布局联动预览！
   - Agent 口令 / CLI 命令双模式一键复制）
"""

import json
from pathlib import Path
from typing import Dict, Tuple
from PIL import Image, ImageDraw, ImageFont

SKILL_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = SKILL_ROOT / "docs"
GALLERY_SRC = SKILL_ROOT / "assets" / "gallery"
GALLERY_OUT = DOCS_DIR / "gallery"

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
    "baker_pastel": "Baker Lab Pastel",
    "okabe_ito": "Okabe-Ito (Colorblind-Safe)",
    "morandi": "Cell / Morandi Muted",
    "npg": "NPG (Nature Publishing)",
    "aaas": "AAAS (Science)",
    "jmc_clean": "JMC MedChem Clean",
    "soft_pastel": "Goodsell Soft Pastel",
    "alabaster": "Alabaster Minimal",
    "dark_neon": "Dark Cover Neon",
    "monochrome_ink": "Ink Blueprint Mono",
    "yrb_standard": "YRB Hydrophobic/Charge",
    "alphafold_plddt": "AlphaFold pLDDT",
    "ocean_teal": "Ocean Teal & Coral (CB-safe)",
    "earth_terracotta": "Earth Terracotta & Sage",
    "viridis_safe": "Viridis (Colorblind-Safe)",
}

EN_LAYOUT_LABELS: Dict[str, str] = {
    "single": "Single High-Res",
    "global_inset": "2-Panel · Global + Inset",
    "triad_openbook": "3-Panel · Overview + Open-book",
    "quad_full": "4-Panel · Full Manuscript Figure",
}

STYLE_GROUP_MAP = {
    "material": ["nature_crisp", "baker_rfd", "chimerax_soft", "goodsell", "alabaster_porcelain", "frosted_glass", "glossy_studio", "qutemol_cavity", "pastel_ceramic"],
    "geometry": ["cell_cylindrical", "molscript_fancy", "minimal_tube", "licorice_dense", "ball_and_stick_acs", "wireframe_mesh", "dot_envelope"],
    "surface": ["yrb_interface", "apbs_electrostatic", "eisenberg_hydrophobicity", "alphafold_plddt", "bfactor_putty", "rainbow_pastel", "pocket_cavity_shell"],
    "specialty": ["jmc_medchem_pocket", "nat_biotech_cdr", "okabe_colorblind", "spotlight_cutaway"],
    "poster": ["dark_cover_glow", "ink_blueprint", "blueprint_cyanotype"],
}


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    cands = (
        [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf"]
        if bold
        else [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"]
    )
    for fp in cands:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _convert_gallery_webp(manifest: Dict) -> Tuple[int, float, float]:
    count = 0
    src_bytes = 0
    dst_bytes = 0
    for ctype in ("peptide", "ligand", "antibody", "ppi"):
        sdir = GALLERY_SRC / ctype
        ddir = GALLERY_OUT / ctype
        ddir.mkdir(parents=True, exist_ok=True)
        if not sdir.exists():
            continue
        for fp in sorted(sdir.glob("*.png")):
            out_fp = ddir / (fp.stem + ".webp")
            Image.open(fp).convert("RGB").save(str(out_fp), "WEBP", quality=84, method=6)
            src_bytes += fp.stat().st_size
            dst_bytes += out_fp.stat().st_size
            count += 1

    ddemo = GALLERY_OUT / "_demos"
    ddemo.mkdir(parents=True, exist_ok=True)
    # 转换全部 12 张多面板 suite + 旧 demo（去重）
    seen = set()
    for info in list(manifest.get("multipanel_suite", {}).values()) + list(manifest.get("multipanel_demos", {}).values()):
        fin = info.get("final_figure")
        if not fin:
            continue
        fn = Path(fin).name
        if fn in seen:
            continue
        seen.add(fn)
        fp = GALLERY_SRC / "_demos" / fn
        if fp.exists():
            out_fp = ddemo / (fp.stem + ".webp")
            Image.open(fp).convert("RGB").save(str(out_fp), "WEBP", quality=86, method=6)
            src_bytes += fp.stat().st_size
            dst_bytes += out_fp.stat().st_size
            count += 1

    return count, round(src_bytes / (1024 * 1024), 2), round(dst_bytes / (1024 * 1024), 2)


def _build_hero_grid(styles_db: Dict) -> Path:
    """生成 6 列 × 5 行 = 30 种风格对比总览大海报。"""
    cols, rows = 6, 5
    cw, ch = 390, 336
    gap = 16
    pad = 32
    header_h = 114
    foot_h = 44
    W = pad * 2 + cols * cw + (cols - 1) * gap
    H = header_h + rows * ch + (rows - 1) * gap + pad + foot_h

    canvas = Image.new("RGB", (W, H), (244, 246, 250))
    draw = ImageDraw.Draw(canvas)

    f_h1 = _load_font(42, bold=True)
    f_sub = _load_font(19, bold=False)
    f_card_t = _load_font(16, bold=True)
    f_card_id = _load_font(11, bold=False)
    f_badge = _load_font(12, bold=True)
    f_foot = _load_font(14, bold=False)

    draw.text((pad, 24), "pymol-complex-studio  ·  30 Publication-Ready PyMOL Styles", fill=(18, 24, 34), font=f_h1)
    draw.text(
        (pad, 78),
        "Verified on PyMOL 3.0.3  ·  30 Styles × 15 Palettes × 4 Complex Types (120 Gallery Renders)  ·  12 Multi-Panel Demos  ·  Zero-Overlap Callout Labels",
        fill=(86, 96, 112),
        font=f_sub,
    )

    ligand_show = {"jmc_medchem_pocket", "licorice_dense", "ball_and_stick_acs", "pocket_cavity_shell"}
    antibody_show = {"nat_biotech_cdr"}
    ppi_show = {"yrb_interface", "eisenberg_hydrophobicity", "okabe_colorblind"}

    ordered = sorted(styles_db["styles"].items(), key=lambda kv: kv[1]["order"])
    for idx, (sid, cfg) in enumerate(ordered[:30]):
        r, c = divmod(idx, cols)
        x0 = pad + c * (cw + gap)
        y0 = header_h + r * (ch + gap)
        x1, y1 = x0 + cw, y0 + ch

        draw.rounded_rectangle([x0 + 2, y0 + 3, x1 + 2, y1 + 3], radius=14, fill=(224, 229, 236))
        draw.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=(255, 255, 255), outline=(218, 224, 232), width=1)

        if sid in ligand_show:
            ctype, tag_t = "ligand", "1T46 Ligand"
        elif sid in antibody_show:
            ctype, tag_t = "antibody", "1VFB Ab-Ag"
        elif sid in ppi_show:
            ctype, tag_t = "ppi", "1BRS PPI"
        else:
            ctype, tag_t = "peptide", ""

        img_p = GALLERY_SRC / ctype / f"{sid}.png"
        bg_hex = (cfg.get("bg_color") or "#FFFFFF").lower()
        if bg_hex == "#090d16":
            img_bg = (9, 13, 22)
        elif bg_hex == "#0d2b45":
            img_bg = (13, 43, 69)
        else:
            img_bg = (255, 255, 255)

        img_h = ch - 60
        draw.rounded_rectangle([x0 + 8, y0 + 8, x1 - 8, y0 + img_h], radius=9, fill=img_bg)

        if img_p.exists():
            im = Image.open(img_p).convert("RGB")
            iw, ih = im.size
            avail_w, avail_h = (cw - 20), (img_h - 12)
            scale = min(avail_w / iw, avail_h / ih)
            nw, nh = int(iw * scale), int(ih * scale)
            resized = im.resize((nw, nh), Image.LANCZOS)
            px = x0 + (cw - nw) // 2
            py = y0 + 8 + (img_h - 8 - nh) // 2
            canvas.paste(resized, (px, py))

        # 序号徽章
        bt = f"#{cfg['order']}"
        bw = 40 if cfg["order"] < 10 else 46
        draw.rounded_rectangle([x0 + 14, y0 + 14, x0 + 14 + bw, y0 + 34], radius=10, fill=(20, 25, 34))
        draw.text((x0 + 23, y0 + 16), bt, fill=(255, 255, 255), font=f_badge)

        if tag_t:
            tw = 104
            draw.rounded_rectangle([x1 - tw - 14, y0 + 14, x1 - 14, y0 + 34], radius=10, fill=(11, 107, 203))
            draw.text((x1 - tw - 4, y0 + 16), tag_t, fill=(255, 255, 255), font=f_badge)

        draw.text((x0 + 12, y0 + img_h + 9), cfg["name_en"], fill=(20, 25, 32), font=f_card_t)
        draw.text((x0 + 12, y0 + img_h + 31), f"{sid}  ·  {cfg['name_cn']}", fill=(98, 108, 122), font=f_card_id)

    draw.text(
        (pad, H - foot_h + 10),
        "Note: apbs_electrostatic uses AMBER PQR Coulombic ESP fallback when local APBS lacks MSVCR120.dll.  All renders include editable .pse & reproducible .pml.",
        fill=(106, 116, 130),
        font=f_foot,
    )
    out = DOCS_DIR / "hero_grid.png"
    canvas.save(str(out), optimize=True)
    return out


def _build_hero_multipanel(manifest: Dict) -> Path:
    """精选 4 类复合物各 1 张最具代表性的多面板主图拼成 2×2 大海报。"""
    suite = manifest.get("multipanel_suite", {})
    picks = [
        ("Peptide (1YCR) · 3-Panel Open-book (Baker Cutout)", suite.get("peptide__triad_openbook", {})),
        ("Ligand (1T46) · 2-Panel Global + Inset (JMC MedChem)", suite.get("ligand__global_inset", {})),
        ("Antibody (1VFB) · 2-Panel Immuno Epitope (Nat. Biotech.)", suite.get("antibody__global_inset", {})),
        ("PPI (1BRS) · 4-Panel YRB Interface Analysis", suite.get("ppi__quad_full", {})),
    ]
    W, pad, gap, header_h = 2280, 28, 22, 86
    cw = (W - pad * 2 - gap) // 2
    ch = 720
    H = header_h + ch * 2 + gap + pad
    canvas = Image.new("RGB", (W, H), (244, 246, 250))
    draw = ImageDraw.Draw(canvas)
    f_h = _load_font(34, bold=True)
    f_c = _load_font(19, bold=True)
    draw.text((pad, 24), "Interactive Multi-Panel Suite (12 Real PyMOL Renders · 4 Complex Types × 3 Layouts)", fill=(18, 24, 34), font=f_h)

    for idx, (cap, info) in enumerate(picks):
        r, c = divmod(idx, 2)
        x0 = pad + c * (cw + gap)
        y0 = header_h + r * (ch + gap)
        x1, y1 = x0 + cw, y0 + ch
        draw.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=(255, 255, 255), outline=(218, 224, 232), width=2)
        draw.text((x0 + 20, y0 + 14), cap, fill=(32, 40, 52), font=f_c)
        fin = info.get("final_figure")
        if fin:
            fp = GALLERY_SRC / "_demos" / Path(fin).name
            if fp.exists():
                im = Image.open(fp).convert("RGB")
                iw, ih = im.size
                aw, ah = (cw - 30), (ch - 66)
                sc = min(aw / iw, ah / ih)
                nw, nh = int(iw * sc), int(ih * sc)
                canvas.paste(im.resize((nw, nh), Image.LANCZOS), (x0 + (cw - nw) // 2, y0 + 52 + (ah - nh) // 2))

    out = DOCS_DIR / "hero_multipanel.png"
    canvas.save(str(out), optimize=True)
    return out


def _build_bilingual_html(styles_db: Dict, palettes_db: Dict, layouts_db: Dict, manifest: Dict) -> Path:
    group_lookup = {}
    for g, sids in STYLE_GROUP_MAP.items():
        for sid in sids:
            group_lookup[sid] = g

    styles_list = []
    for sid, cfg in sorted(styles_db["styles"].items(), key=lambda kv: kv[1]["order"]):
        styles_list.append({
            "id": sid,
            **cfg,
            "group": group_lookup.get(sid, "material"),
            "summary_en": EN_SUMMARIES.get(sid, cfg.get("summary", "")),
        })

    results_web = {}
    for ct, smap in manifest.get("results", {}).items():
        results_web[ct] = {}
        for sid, info in smap.items():
            c = dict(info)
            if c.get("image"):
                c["image"] = c["image"].replace(".png", ".webp")
            results_web[ct][sid] = c

    suite_web = {}
    for key, info in manifest.get("multipanel_suite", {}).items():
        if not info.get("ok"):
            continue
        fn = Path(info["final_figure"]).stem + ".webp"
        suite_web[key] = {
            "ctype": info.get("ctype"),
            "layout": info.get("layout"),
            "style": info.get("style"),
            "title": info.get("title"),
            "image": f"gallery/_demos/{fn}",
            "pse_reload_ok": info.get("pse_reload_ok", True),
        }

    payload = {
        "repo_url": REPO_URL,
        "styles": styles_list,
        "palettes": {k: {**v, "label_en": EN_PALETTE_LABELS.get(k, v.get("label", k))} for k, v in palettes_db["palettes"].items()},
        "layouts": {k: {**v, "label_en": EN_LAYOUT_LABELS.get(k, v.get("label", k))} for k, v in layouts_db["layouts"].items()},
        "results": results_web,
        "suite": suite_web,
    }
    data_json = json.dumps(payload, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>pymol-complex-studio · 30 Publication-Ready PyMOL Styles</title>
<style>
  :root {{
    --bg: #f4f6fa; --card: #ffffff; --ink: #141923; --muted: #5a6577;
    --border: #dce2ea; --accent: #0b6bcb; --accent-soft: #e8f1fb;
    --ok: #137333; --ok-bg: #e6f4ea; --warn: #9c5700; --warn-bg: #fef7e0;
    --radius: 14px; --shadow: 0 2px 10px rgba(20,25,35,0.06);
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--ink); }}
  a {{ color: var(--accent); text-decoration: none; }}
  header {{
    position: sticky; top: 0; z-index: 30;
    background: rgba(255,255,255,0.94); backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border); padding: 12px 22px;
    display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between;
  }}
  .brand h1 {{ margin: 0; font-size: 18px; font-weight: 800; letter-spacing: -0.02em; }}
  .brand p {{ margin: 2px 0 0; font-size: 12px; color: var(--muted); }}
  .top-actions {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .seg {{ display: inline-flex; background: #eaeff5; padding: 3px; border-radius: 10px; gap: 2px; }}
  .seg button {{ border: 0; background: transparent; padding: 6px 11px; border-radius: 7px; font-size: 12.5px; color: var(--muted); cursor: pointer; font-weight: 600; }}
  .seg button.active {{ background: #fff; color: var(--ink); box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
  .lang-btn, .gh-btn {{ border: 1px solid var(--border); background: #fff; color: var(--ink); padding: 6px 12px; border-radius: 9px; font-size: 12.5px; font-weight: 600; cursor: pointer; }}
  .gh-btn {{ background: #141923; color: #fff; border-color: #141923; }}
  input[type="search"] {{ border: 1px solid var(--border); border-radius: 9px; padding: 6px 11px; font-size: 12.5px; background: #fff; min-width: 170px; outline: none; }}
  input[type="search"]:focus {{ border-color: var(--accent); }}
  .workspace {{ display: grid; grid-template-columns: 1fr 380px; gap: 20px; padding: 18px 22px 48px; max-width: 1720px; margin: 0 auto; align-items: start; }}
  @media (max-width: 1180px) {{ .workspace {{ grid-template-columns: 1fr; }} .sidebar {{ position: static !important; }} }}

  /* 交互式多面板主舞台 */
  .stage-box {{
    background: #fff; border: 1px solid var(--border); border-radius: 16px;
    padding: 16px 18px; box-shadow: var(--shadow); margin-bottom: 18px;
  }}
  .stage-head {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between; margin-bottom: 12px; }}
  .stage-head h2 {{ margin: 0; font-size: 15.5px; display: flex; align-items: center; gap: 8px; }}
  .mode-pill {{ font-size: 11px; padding: 3px 9px; border-radius: 999px; font-weight: 700; }}
  .mode-pill.real {{ background: var(--ok-bg); color: var(--ok); }}
  .mode-pill.live {{ background: var(--warn-bg); color: var(--warn); }}
  .stage-screen {{
    border: 1px solid var(--border); border-radius: 12px; background: #fbfcfe;
    min-height: 290px; padding: 12px; display: flex; flex-direction: column; align-items: center; justify-content: center;
  }}
  .stage-screen.dark {{ background: #090d16; border-color: #243044; }}
  .stage-screen img.real-mp {{ max-width: 100%; max-height: 460px; object-fit: contain; border-radius: 8px; cursor: zoom-in; display: block; }}
  /* 动态布局实时骨架模拟 */
  .mock-grid {{ width: 100%; display: grid; gap: 10px; }}
  .mock-grid.single {{ grid-template-columns: 1fr; max-width: 560px; }}
  .mock-grid.global_inset {{ grid-template-columns: 1fr 1fr; }}
  .mock-grid.triad_openbook {{ grid-template-columns: 1.75fr 1fr 1fr; }}
  .mock-grid.quad_full {{ grid-template-columns: 1fr 1fr; }}
  .mock-slot {{
    position: relative; border: 1px solid #d5dce5; border-radius: 10px; background: #fff;
    padding: 24px 8px 8px; min-height: 170px; overflow: hidden; display: flex; align-items: center; justify-content: center;
  }}
  .stage-screen.dark .mock-slot {{ background: #0d1320; border-color: #2c3a50; }}
  .mock-lbl {{ position: absolute; top: 5px; left: 9px; font-size: 12px; font-weight: 800; color: #141923; }}
  .stage-screen.dark .mock-lbl {{ color: #edf2f7; }}
  .mock-lbl span {{ font-weight: 500; color: #64748b; margin-left: 4px; font-size: 11px; }}
  .mock-slot img {{ max-width: 100%; max-height: 220px; object-fit: contain; display: block; }}
  .mock-slot img.zoomed {{ transform: scale(1.68); transform-origin: center center; }}
  .mock-slot img.flipped {{ transform: scaleX(-1); filter: saturate(1.1); }}
  .mock-box {{
    position: absolute; width: 42%; height: 42%; border: 2px dashed #e05c3e; border-radius: 4px;
    pointer-events: none;
  }}
  .suite-strip {{
    display: flex; gap: 8px; overflow-x: auto; padding-top: 12px; margin-top: 12px;
    border-top: 1px solid #edf0f5;
  }}
  .suite-chip {{
    flex: 0 0 auto; border: 1px solid var(--border); background: #fff; border-radius: 9px;
    padding: 5px 10px; font-size: 11.5px; cursor: pointer; display: flex; flex-direction: column; gap: 2px;
    min-width: 145px; text-align: left;
  }}
  .suite-chip.active {{ border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }}
  .suite-chip small {{ color: var(--muted); font-size: 10.5px; }}

  /* 分组与筛选 */
  .group-tabs {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; align-items: center; }}
  .gtab {{
    border: 1px solid var(--border); background: #fff; color: var(--ink); font-weight: 600;
    padding: 6px 13px; border-radius: 10px; font-size: 12.5px; cursor: pointer;
  }}
  .gtab.active {{ background: #141923; color: #fff; border-color: #141923; }}
  .tags-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; align-items: center; }}
  .chip {{ border: 1px solid var(--border); background: #fff; color: var(--muted); border-radius: 999px; padding: 4px 10px; font-size: 11.5px; cursor: pointer; }}
  .chip.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .compare-btn {{ margin-left: auto; border: 1px solid var(--accent); background: var(--accent-soft); color: var(--accent); padding: 6px 13px; border-radius: 999px; font-size: 12px; font-weight: 700; cursor: pointer; }}
  .compare-btn:disabled {{ opacity: 0.4; cursor: not-allowed; }}

  /* 30 风格画廊卡片 */
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(252px, 1fr)); gap: 14px; }}
  .card {{
    background: var(--card); border: 2px solid transparent; border-radius: var(--radius);
    overflow: hidden; box-shadow: var(--shadow); cursor: pointer;
    display: flex; flex-direction: column; transition: transform 0.14s, border-color 0.14s;
  }}
  .card:hover {{ transform: translateY(-2px); box-shadow: 0 8px 20px rgba(20,25,35,0.10); }}
  .card.selected {{ border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }}
  .thumb {{ position: relative; aspect-ratio: 4/3; background: #fff; overflow: hidden; }}
  .thumb.dark {{ background: #090d16; }}
  .thumb.cyano {{ background: #0d2b45; }}
  .thumb img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
  .badge-l, .badge-r {{ position: absolute; top: 7px; font-size: 10.5px; font-weight: 700; padding: 2px 7px; border-radius: 999px; }}
  .badge-l {{ left: 7px; background: rgba(20,25,35,0.78); color: #fff; }}
  .badge-r {{ right: 7px; background: var(--ok-bg); color: var(--ok); }}
  .badge-r.warn {{ background: var(--warn-bg); color: var(--warn); }}
  .cbody {{ padding: 10px 12px 12px; display: flex; flex-direction: column; gap: 4px; flex: 1; }}
  .ctitle {{ font-size: 13.5px; font-weight: 700; margin: 0; }}
  .cid {{ font-size: 10.5px; color: var(--muted); font-family: ui-monospace, Consolas, monospace; }}
  .cref {{ font-size: 11px; color: var(--accent); font-weight: 500; }}
  .cdesc {{ font-size: 11.5px; color: var(--muted); line-height: 1.44; flex: 1; margin: 2px 0; }}
  .cfoot {{ display: flex; justify-content: space-between; align-items: center; border-top: 1px solid #eef1f5; padding-top: 6px; font-size: 11.5px; }}
  .detail-link {{ color: var(--accent); font-size: 11.5px; font-weight: 600; cursor: pointer; background: none; border: 0; padding: 0; }}

  /* 侧栏 */
  .sidebar {{ position: sticky; top: 72px; background: var(--card); border: 1px solid var(--border); border-radius: var(--radius); padding: 15px; box-shadow: var(--shadow); }}
  .sidebar h2 {{ margin: 0 0 2px; font-size: 15px; }}
  .sidebar .sub {{ margin: 0 0 11px; font-size: 11.5px; color: var(--muted); }}
  .field {{ margin-bottom: 11px; }}
  .field label {{ display: block; font-size: 11.5px; font-weight: 700; margin-bottom: 4px; }}
  .field select {{ width: 100%; padding: 6px 9px; border-radius: 8px; border: 1px solid var(--border); background: #fff; font-size: 12.5px; }}
  .swatches {{ display: flex; gap: 4px; margin-top: 5px; flex-wrap: wrap; }}
  .swatch {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid rgba(0,0,0,0.12); }}
  .layout-pills {{ display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }}
  .lpill {{
    border: 1px solid var(--border); background: #f8fafc; border-radius: 8px; padding: 6px 7px;
    font-size: 11.5px; font-weight: 600; cursor: pointer; text-align: center; color: #334155;
  }}
  .lpill.active {{ border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }}
  .ov-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }}
  .ov-item {{ display: flex; align-items: center; gap: 5px; font-size: 11.5px; padding: 4px 7px; border: 1px solid var(--border); border-radius: 7px; cursor: pointer; }}
  .code-tabs {{ display: flex; gap: 4px; margin-bottom: 5px; }}
  .code-tabs button {{ flex: 1; padding: 5px 8px; font-size: 11.5px; border: 1px solid var(--border); background: #f5f7fa; border-radius: 7px; cursor: pointer; font-weight: 600; color: var(--muted); }}
  .code-tabs button.active {{ background: var(--accent-soft); color: var(--accent); border-color: var(--accent); }}
  .prompt-box {{ width: 100%; min-height: 98px; padding: 8px; font-family: ui-monospace, Consolas, monospace; font-size: 11px; line-height: 1.45; border: 1px solid var(--border); border-radius: 9px; background: #f8fafc; color: #141923; resize: vertical; }}
  .copy-btn {{ margin-top: 7px; width: 100%; padding: 9px; border: 0; border-radius: 9px; background: var(--accent); color: #fff; font-size: 13px; font-weight: 700; cursor: pointer; }}

  /* Before/After */
  .section-box {{ margin-top: 22px; background: #fff; border: 1px solid var(--border); border-radius: var(--radius); padding: 16px; box-shadow: var(--shadow); }}
  .section-box h3 {{ margin: 0 0 12px; font-size: 15px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; }}
  .ba-wrap {{ position: relative; width: 100%; max-width: 760px; aspect-ratio: 4/3; margin: 0 auto; overflow: hidden; border-radius: 12px; border: 1px solid var(--border); user-select: none; }}
  .ba-wrap img {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; pointer-events: none; }}
  .ba-top {{ position: absolute; inset: 0; overflow: hidden; clip-path: inset(0 50% 0 0); background: #fff; }}
  .ba-handle {{ position: absolute; top: 0; bottom: 0; left: 50%; width: 3px; background: var(--accent); pointer-events: none; }}
  .ba-knob {{ position: absolute; top: 50%; left: 50%; transform: translate(-50%,-50%); width: 32px; height: 32px; border-radius: 50%; background: var(--accent); color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 700; }}
  .ba-tag {{ position: absolute; top: 10px; background: rgba(20,25,35,0.74); color: #fff; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 600; }}
  .ba-tag.l {{ left: 10px; }} .ba-tag.r {{ right: 10px; }}

  /* 弹窗 */
  .modal-bg {{ position: fixed; inset: 0; background: rgba(10,14,20,0.72); display: none; align-items: center; justify-content: center; z-index: 60; padding: 20px; }}
  .modal-bg.open {{ display: flex; }}
  .modal {{ background: #fff; border-radius: 16px; max-width: 1280px; width: 100%; max-height: 92vh; overflow: auto; padding: 18px 20px; }}
  .modal-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }}
  .close-btn {{ border: 0; background: #edf0f4; border-radius: 8px; padding: 6px 12px; cursor: pointer; font-weight: 600; }}
  .detail-layout {{ display: grid; grid-template-columns: 1.3fr 1fr; gap: 18px; align-items: start; }}
  @media (max-width: 900px) {{ .detail-layout {{ grid-template-columns: 1fr; }} }}
  .detail-img {{ width: 100%; border-radius: 12px; border: 1px solid var(--border); }}
  pre.cfg-box {{ background: #0f172a; color: #e2e8f0; padding: 12px; border-radius: 10px; font-size: 11.5px; overflow: auto; max-height: 360px; }}
  .cmp-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 14px; }}
  .cmp-col {{ border: 1px solid var(--border); border-radius: 11px; overflow: hidden; }}
  .cmp-col img {{ width: 100%; aspect-ratio: 4/3; object-fit: contain; background: #f4f6f9; display: block; }}
  .cmp-col .cap {{ padding: 8px 10px; font-size: 12px; }}
  .toast {{ position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%); background: #141923; color: #fff; padding: 10px 20px; border-radius: 999px; font-size: 13px; opacity: 0; pointer-events: none; transition: opacity 0.2s; z-index: 80; }}
  .toast.show {{ opacity: 1; }}
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>pymol-complex-studio</h1>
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
    <!-- 实时交互式多面板效果预览舞台 -->
    <section class="stage-box">
      <div class="stage-head">
        <h2>
          <span id="stageTitle"></span>
          <span class="mode-pill real" id="stageBadge"></span>
        </h2>
        <div class="seg" id="stageLayoutSeg"></div>
      </div>
      <div class="stage-screen" id="stageScreen"></div>
      <div class="suite-strip" id="suiteStrip"></div>
    </section>

    <!-- 30 种风格分类筛选 -->
    <div class="group-tabs" id="groupBar"></div>
    <div class="tags-row" id="tagBar"></div>
    <div class="grid" id="styleGrid"></div>

    <!-- Before/After 滑块 -->
    <section class="section-box">
      <h3>
        <span id="baTitle"></span>
        <span style="display:flex;gap:6px;align-items:center;font-weight:400;font-size:12px;">
          <select id="baLeft" style="padding:4px 8px;border-radius:7px;border:1px solid var(--border);"></select>
          vs
          <select id="baRight" style="padding:4px 8px;border-radius:7px;border:1px solid var(--border);"></select>
        </span>
      </h3>
      <div class="ba-wrap" id="baWrap">
        <img id="baImgR" alt="right" />
        <div class="ba-top" id="baTop"><img id="baImgL" alt="left" /></div>
        <div class="ba-handle" id="baHandle"><div class="ba-knob">↔</div></div>
        <span class="ba-tag l" id="baTagL"></span>
        <span class="ba-tag r" id="baTagR"></span>
      </div>
    </section>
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
      <div class="swatches" id="swatchRow"></div>
    </div>

    <div class="field">
      <label id="lblBgDpi"></label>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
        <select id="bgSel"></select>
        <select id="dpiSel"><option value="300">300 DPI</option><option value="600">600 DPI</option></select>
      </div>
    </div>

    <div class="field">
      <label id="lblOverlays"></label>
      <div class="ov-grid" id="ovGrid"></div>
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

<div class="modal-bg" id="cmpModal"><div class="modal"><div class="modal-head"><h3 id="cmpTitle"></h3><button class="close-btn" id="closeCmp">×</button></div><div class="cmp-grid" id="cmpGrid"></div></div></div>
<div class="modal-bg" id="detailModal"><div class="modal"><div class="modal-head"><h3 id="detTitle"></h3><button class="close-btn" id="closeDet">×</button></div><div class="detail-layout"><img class="detail-img" id="detImg" /><div><p id="detRef" style="color:var(--accent);font-weight:600;margin:0 0 6px;font-size:13px;"></p><p id="detDesc" style="color:var(--muted);font-size:13px;line-height:1.55;margin:0 0 12px;"></p><div style="font-size:12px;font-weight:700;margin-bottom:6px;" id="detCfgLbl"></div><pre class="cfg-box" id="detCfg"></pre></div></div></div></div>
<div class="toast" id="toast"></div>

<script>
const DATA = {data_json};
const I18N = {{
  zh: {{
    subTitle: "30 种顶刊实测 PyMOL 风格 × 15 套配色板 × 4 类复合物 × 12 张多面板主图",
    types: [["peptide","多肽 (1YCR)"],["ligand","小分子 (1T46)"],["antibody","抗体 (1VFB)"],["ppi","PPI (1BRS)"]],
    groups: [["all","全部 (30)"],["material","光影材质 (9)"],["geometry","几何表征 (7)"],["surface","表面属性 (7)"],["specialty","专题场景 (4)"],["poster","封面线稿 (3)"]],
    tags: {{all:"全部标签",outline:"描边",matte:"哑光",ao:"AO柔光",glossy:"光泽",geometry:"几何",surface:"表面",functional:"属性映射",transparent:"透明",cutaway:"剖面空腔",minimal:"极简",illustration:"插画",pastel:"粉彩",dark:"暗黑",sketch:"线稿",cover:"封面"}},
    ov: [["hbonds","氢键虚线"],["saltbridge","盐桥虚线"],["pi_stack","π-π 堆积"],["hydrophobic","疏水接触"],["hotspots","热点残基"],["labels","外环引线"]],
    bg: [["style_default","跟随风格默认"],["#FFFFFF","纯白背景"],["transparent","透明背景"],["#090D16","暗黑封面底"],["#0D2B45","蓝图普鲁士蓝"]],
    layoutsShort: [["single","单图"],["global_inset","双联 · 总览+放大"],["triad_openbook","三联 · 翻书双面"],["quad_full","四联 · 完整主图"]],
    stageTitle: (ct, l) => `实时效果预览 · ${{ct}} · ${{l}}`,
    badgeReal: "真实 PyMOL 多面板实测图（点击放大）",
    badgeSingle: "真实 PyMOL 单图实测成图（点击放大）",
    badgeLive: "实时布局联动示意 · 复制口令可精确渲染",
    lblPalette: "配色板（15 套可自由换肤）",
    lblLayout: "切换布局立即看效果",
    lblBgDpi: "背景与分辨率",
    lblOverlays: "相互作用与标签叠加层",
    tabAgent: "Agent 口令", tabCli: "CLI 命令",
    copyAgent: "复制 Agent 定制口令", copyCli: "复制 CLI 终端命令",
    compareBtn: n => `并排对比 (${{n}}/4)`, cmpTitle: "风格并排对比", cmpLabel: "对比",
    detailBtn: "参数详情", baTitle: "Before / After 拖动对比滑块",
    badgeOk: s => `通过 · ${{s}}s`, badgeEsp: s => `库仑ESP · ${{s}}s`,
    toastCopied: "已复制到剪贴板！", toastMaxCmp: "最多同时对比 4 个风格",
    defaultPal: "跟随风格默认", cbStar: " ★色盲友好", detCfgLbl: "核心 PyMOL 参数（styles.json）"
  }},
  en: {{
    subTitle: "30 Verified PyMOL Styles × 15 Palettes × 4 Complex Types × 12 Multi-Panel Demos",
    types: [["peptide","Peptide (1YCR)"],["ligand","Ligand (1T46)"],["antibody","Antibody (1VFB)"],["ppi","PPI (1BRS)"]],
    groups: [["all","All (30)"],["material","Lighting/Material (9)"],["geometry","Geometry (7)"],["surface","Surface/Data (7)"],["specialty","Specialty (4)"],["poster","Cover/Ink (3)"]],
    tags: {{all:"All Tags",outline:"Outline",matte:"Matte",ao:"AO Soft",glossy:"Glossy",geometry:"Geometry",surface:"Surface",functional:"Data Map",transparent:"Transparent",cutaway:"Cutaway",minimal:"Minimal",illustration:"Illustration",pastel:"Pastel",dark:"Dark",sketch:"Sketch",cover:"Cover"}},
    ov: [["hbonds","H-bonds"],["saltbridge","Salt bridges"],["pi_stack","π-π stacking"],["hydrophobic","Hydrophobic"],["hotspots","Hotspots"],["labels","Callout labels"]],
    bg: [["style_default","Style default"],["#FFFFFF","Pure white"],["transparent","Transparent"],["#090D16","Dark cover"],["#0D2B45","Cyanotype blue"]],
    layoutsShort: [["single","Single"],["global_inset","2-Panel · Inset"],["triad_openbook","3-Panel · Open-book"],["quad_full","4-Panel · Full"]],
    stageTitle: (ct, l) => `Live Preview · ${{ct}} · ${{l}}`,
    badgeReal: "Real PyMOL Multi-Panel Render (click to zoom)",
    badgeSingle: "Real PyMOL Single Render (click to zoom)",
    badgeLive: "Live Layout Mockup · Copy prompt for exact PyMOL render",
    lblPalette: "Palette (15 swappable sets)",
    lblLayout: "Switch Layout to Preview Instantly",
    lblBgDpi: "Background & DPI",
    lblOverlays: "Interaction & Label Overlays",
    tabAgent: "Agent Prompt", tabCli: "CLI Command",
    copyAgent: "Copy Agent Prompt", copyCli: "Copy CLI Command",
    compareBtn: n => `Compare (${{n}}/4)`, cmpTitle: "Side-by-Side Comparison", cmpLabel: "Compare",
    detailBtn: "Details", baTitle: "Before / After Style Slider",
    badgeOk: s => `OK · ${{s}}s`, badgeEsp: s => `Coulomb ESP · ${{s}}s`,
    toastCopied: "Copied to clipboard!", toastMaxCmp: "Compare up to 4 styles at once",
    defaultPal: "Style default", cbStar: " ★CB-safe", detCfgLbl: "PyMOL Settings (styles.json)"
  }}
}};

let lang = localStorage.getItem("pcs_lang") || (navigator.language.startsWith("zh") ? "zh" : "en");
let state = {{
  ctype: "ligand",
  group: "all",
  tag: "all",
  q: "",
  selected: "jmc_medchem_pocket",
  compare: new Set(),
  palette: "",
  layout: "global_inset",
  bg: "style_default",
  dpi: "300",
  overlays: new Set(["hbonds", "saltbridge", "pi_stack", "labels"]),
  codeMode: "agent",
  baL: "nature_crisp",
  baR: "blueprint_cyanotype"
}};

const T = () => I18N[lang];
const sName = s => lang === "zh" ? s.name_cn : s.name_en;
const sDesc = s => lang === "zh" ? s.summary : s.summary_en;
const typeLabel = k => (T().types.find(x => x[0] === k) || [k, k])[1];
const layoutLabel = k => (T().layoutsShort.find(x => x[0] === k) || [k, k])[1];

function isDarkBg(hex) {{
  return ["#090d16", "#0d2b45"].includes((hex || "").toLowerCase());
}}

function renderStatic() {{
  document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
  document.getElementById("subTitle").textContent = T().subTitle;
  document.getElementById("lblPalette").textContent = T().lblPalette;
  document.getElementById("lblLayout").textContent = T().lblLayout;
  document.getElementById("lblBgDpi").textContent = T().lblBgDpi;
  document.getElementById("lblOverlays").textContent = T().lblOverlays;
  document.getElementById("tabAgent").textContent = T().tabAgent;
  document.getElementById("tabCli").textContent = T().tabCli;
  document.getElementById("copyBtn").textContent = state.codeMode === "agent" ? T().copyAgent : T().copyCli;
  document.getElementById("cmpTitle").textContent = T().cmpTitle;
  document.getElementById("baTitle").textContent = T().baTitle;
  document.getElementById("detCfgLbl").textContent = T().detCfgLbl;

  const ts = document.getElementById("typeSeg");
  ts.innerHTML = T().types.map(([k, l]) => `<button data-type="${{k}}" class="${{state.ctype===k?'active':''}}">${{l}}</button>`).join("");
  ts.querySelectorAll("button").forEach(b => b.onclick = () => {{ state.ctype = b.dataset.type; renderAll(); }});

  const sls = document.getElementById("stageLayoutSeg");
  sls.innerHTML = T().layoutsShort.map(([k, l]) => `<button data-layout="${{k}}" class="${{state.layout===k?'active':''}}">${{l}}</button>`).join("");
  sls.querySelectorAll("button").forEach(b => b.onclick = () => {{ state.layout = b.dataset.layout; renderStage(); renderLayoutPills(); updatePrompt(); }});

  const pSel = document.getElementById("paletteSel");
  pSel.innerHTML = `<option value="">${{T().defaultPal}}</option>` + Object.entries(DATA.palettes).map(([id, p]) =>
    `<option value="${{id}}" ${{state.palette===id?'selected':''}}>${{lang==='zh'?p.label:p.label_en}}${{p.colorblind_safe?T().cbStar:''}}</option>`
  ).join("");
  pSel.onchange = () => {{ state.palette = pSel.value; renderSwatches(); updatePrompt(); }};

  const bSel = document.getElementById("bgSel");
  bSel.innerHTML = T().bg.map(([k, l]) => `<option value="${{k}}" ${{state.bg===k?'selected':''}}>${{l}}</option>`).join("");
  bSel.onchange = () => {{ state.bg = bSel.value; updatePrompt(); renderStage(); }};

  const ovG = document.getElementById("ovGrid");
  ovG.innerHTML = T().ov.map(([id, l]) => `<label class="ov-item"><input type="checkbox" value="${{id}}" ${{state.overlays.has(id)?'checked':''}} /><span>${{l}}</span></label>`).join("");
  ovG.querySelectorAll("input").forEach(cb => cb.onchange = () => {{ cb.checked ? state.overlays.add(cb.value) : state.overlays.delete(cb.value); updatePrompt(); }});

  ["baLeft","baRight"].forEach((id, i) => {{
    const el = document.getElementById(id);
    const cur = i === 0 ? state.baL : state.baR;
    el.innerHTML = DATA.styles.map(s => `<option value="${{s.id}}" ${{s.id===cur?'selected':''}}>${{sName(s)}}</option>`).join("");
    el.onchange = () => {{ if (i===0) state.baL = el.value; else state.baR = el.value; renderSlider(); }};
  }});
}}

function renderLayoutPills() {{
  const box = document.getElementById("layoutPills");
  box.innerHTML = T().layoutsShort.map(([k, l]) => `<button class="lpill ${{state.layout===k?'active':''}}" data-l="${{k}}">${{l}}</button>`).join("");
  box.querySelectorAll("button").forEach(b => b.onclick = () => {{
    state.layout = b.dataset.l;
    renderStatic(); renderStage(); updatePrompt();
  }});
}}

function renderStage() {{
  const st = DATA.styles.find(x => x.id === state.selected) || DATA.styles[0];
  const screen = document.getElementById("stageScreen");
  const badge = document.getElementById("stageBadge");
  document.getElementById("stageTitle").textContent = T().stageTitle(typeLabel(state.ctype), layoutLabel(state.layout));

  const effBg = state.bg === "style_default" ? (st.bg_color || "#FFFFFF") : state.bg;
  screen.className = "stage-screen" + (isDarkBg(effBg) ? " dark" : "");

  const suiteKey = `${{state.ctype}}__${{state.layout}}`;
  const realMp = DATA.suite[suiteKey];
  const singleRes = (DATA.results[state.ctype] || {{}})[state.selected] || {{}};

  // 1. 单图模式：始终显示真实的当前风格 PyMOL 单图！
  if (state.layout === "single") {{
    badge.className = "mode-pill real";
    badge.textContent = T().badgeSingle;
    screen.innerHTML = singleRes.image
      ? `<img class="real-mp" src="${{singleRes.image}}" onclick="openImageZoom('${{singleRes.image}}','${{sName(st)}}')" />`
      : "";
  }}
  // 2. 多面板且刚好匹配到预渲染的 12 张真实合成主图（且风格匹配）→ 展示真合成图！
  else if (realMp && realMp.style === state.selected) {{
    badge.className = "mode-pill real";
    badge.textContent = T().badgeReal;
    screen.innerHTML = `<img class="real-mp" src="${{realMp.image}}" onclick="openImageZoom('${{realMp.image}}','${{realMp.title}}')" />`;
  }}
  // 3. 否则：用当前选中风格的真实单图 + 动态 CSS 多面板布局实时联动预览！
  else {{
    badge.className = "mode-pill live";
    badge.textContent = T().badgeLive;
    const src = singleRes.image || "";
    const slotsHtml = {{
      global_inset: `
        <div class="mock-slot"><div class="mock-lbl">a<span>Overall</span></div><img src="${{src}}" /><div class="mock-box"></div></div>
        <div class="mock-slot"><div class="mock-lbl">b<span>Close-up</span></div><img class="zoomed" src="${{src}}" /></div>`,
      triad_openbook: `
        <div class="mock-slot"><div class="mock-lbl">a<span>Overview</span></div><img src="${{src}}" /></div>
        <div class="mock-slot"><div class="mock-lbl">b<span>Receptor</span></div><img src="${{src}}" /></div>
        <div class="mock-slot"><div class="mock-lbl">c<span>Partner</span></div><img class="flipped" src="${{src}}" /></div>`,
      quad_full: `
        <div class="mock-slot"><div class="mock-lbl">a<span>Overall</span></div><img src="${{src}}" /><div class="mock-box"></div></div>
        <div class="mock-slot"><div class="mock-lbl">b<span>Detail</span></div><img class="zoomed" src="${{src}}" /></div>
        <div class="mock-slot"><div class="mock-lbl">c<span>Receptor Face</span></div><img src="${{src}}" /></div>
        <div class="mock-slot"><div class="mock-lbl">d<span>Partner Face</span></div><img class="flipped" src="${{src}}" /></div>`,
    }}[state.layout] || "";
    screen.innerHTML = `<div class="mock-grid ${{state.layout}}">${{slotsHtml}}</div>`;
  }}

  // 底部 12 张真实多面板快切栏
  const strip = document.getElementById("suiteStrip");
  const keys = Object.keys(DATA.suite);
  strip.innerHTML = keys.map(k => {{
    const v = DATA.suite[k];
    const active = (state.ctype === v.ctype && state.layout === v.layout && state.selected === v.style);
    const sObj = DATA.styles.find(x => x.id === v.style);
    return `<button class="suite-chip ${{active?'active':''}}" data-k="${{k}}">
      <strong>${{typeLabel(v.ctype)}} · ${{v.layout.replace('_',' ')}}</strong>
      <small>${{sObj ? sName(sObj) : v.style}}</small>
    </button>`;
  }}).join("");
  strip.querySelectorAll(".suite-chip").forEach(btn => btn.onclick = () => {{
    const v = DATA.suite[btn.dataset.k];
    state.ctype = v.ctype;
    state.layout = v.layout;
    state.selected = v.style;
    renderAll();
  }});
}}

function renderGroupsAndTags() {{
  const gbar = document.getElementById("groupBar");
  gbar.innerHTML = T().groups.map(([k, l]) => `<button class="gtab ${{state.group===k?'active':''}}" data-g="${{k}}">${{l}}</button>`).join("");
  gbar.querySelectorAll("button").forEach(b => b.onclick = () => {{ state.group = b.dataset.g; renderGroupsAndTags(); renderGrid(); }});

  const bar = document.getElementById("tagBar");
  bar.innerHTML = Object.entries(T().tags).map(([k, l]) => `<button class="chip ${{state.tag===k?'active':''}}" data-tag="${{k}}">${{l}}</button>`).join("") +
    `<button class="compare-btn" id="openCmpBtn" ${{state.compare.size<2?'disabled':''}}>${{T().compareBtn(state.compare.size)}}</button>`;
  bar.querySelectorAll(".chip").forEach(b => b.onclick = () => {{ state.tag = b.dataset.tag; renderGroupsAndTags(); renderGrid(); }});
  document.getElementById("openCmpBtn").onclick = openCompare;
}}

function renderGrid() {{
  const q = state.q.trim().toLowerCase();
  const list = DATA.styles.filter(s => {{
    if (state.group !== "all" && s.group !== state.group) return false;
    if (state.tag !== "all" && !(s.category||[]).includes(state.tag)) return false;
    if (q && !`${{s.id}} ${{s.name_cn}} ${{s.name_en}} ${{s.reference}} ${{s.summary}} ${{s.summary_en}}`.toLowerCase().includes(q)) return false;
    return true;
  }});
  const grid = document.getElementById("styleGrid");
  grid.innerHTML = list.map(s => {{
    const res = ((DATA.results[state.ctype]||{{}})[s.id]) || {{}};
    const bgHex = (s.bg_color||"").toLowerCase();
    const cls = bgHex === "#090d16" ? "dark" : (bgHex === "#0d2b45" ? "cyano" : "");
    const badge = res.ok
      ? (res.electrostatics_fallback ? `<span class="badge-r warn">${{T().badgeEsp(res.elapsed_sec)}}</span>` : `<span class="badge-r">${{T().badgeOk(res.elapsed_sec)}}</span>`)
      : "";
    return `
      <div class="card ${{state.selected===s.id?'selected':''}}" data-id="${{s.id}}">
        <div class="thumb ${{cls}}">
          ${{res.image ? `<img src="${{res.image}}" alt="${{s.name_en}}" loading="lazy" />` : ""}}
          <span class="badge-l">#${{s.order}}</span>${{badge}}
        </div>
        <div class="cbody">
          <div style="display:flex;justify-content:space-between;align-items:baseline;gap:5px;">
            <h3 class="ctitle">${{sName(s)}}</h3>
            <span class="cid">${{s.id}}</span>
          </div>
          <div class="cref">${{s.reference}}</div>
          <p class="cdesc">${{sDesc(s)}}</p>
          <div class="cfoot">
            <button class="detail-link" data-det="${{s.id}}">${{T().detailBtn}}</button>
            <label style="display:inline-flex;align-items:center;gap:4px;color:var(--muted);cursor:pointer;" onclick="event.stopPropagation()">
              <input type="checkbox" class="cmp-cb" data-id="${{s.id}}" ${{state.compare.has(s.id)?'checked':''}} />
              ${{T().cmpLabel}}
            </label>
          </div>
        </div>
      </div>`;
  }}).join("");

  grid.querySelectorAll(".card").forEach(card => card.onclick = () => {{
    state.selected = card.dataset.id;
    const st = DATA.styles.find(x => x.id === state.selected);
    if (st) {{
      const allowed = new Set(T().ov.map(x => x[0]));
      state.overlays = new Set((st.default_overlays||[]).filter(x => allowed.has(x)));
      document.querySelectorAll("#ovGrid input").forEach(cb => cb.checked = state.overlays.has(cb.value));
    }}
    renderGrid(); updateSidebar(); renderStage();
  }});
  grid.querySelectorAll("[data-det]").forEach(btn => btn.onclick = e => {{ e.stopPropagation(); openDetail(btn.dataset.det); }});
  grid.querySelectorAll(".cmp-cb").forEach(cb => cb.onchange = () => {{
    if (cb.checked) {{
      if (state.compare.size >= 4) {{ cb.checked = false; showToast(T().toastMaxCmp); return; }}
      state.compare.add(cb.dataset.id);
    }} else state.compare.delete(cb.dataset.id);
    renderGroupsAndTags();
  }});
}}

function renderSwatches() {{
  const st = DATA.styles.find(s => s.id === state.selected);
  const pid = state.palette || (st ? st.default_palette : "baker_pastel");
  const p = DATA.palettes[pid];
  document.getElementById("swatchRow").innerHTML = p ? (p.series||[]).slice(0,8).map(hx => `<span class="swatch" style="background:${{hx}}" title="${{hx}}"></span>`).join("") : "";
}}

function updateSidebar() {{
  const st = DATA.styles.find(s => s.id === state.selected);
  if (!st) return;
  document.getElementById("selTitle").textContent = `#${{st.order}} ${{sName(st)}}`;
  document.getElementById("selSub").textContent = `${{st.id}} · ${{st.reference}}`;
  renderLayoutPills();
  renderSwatches();
  updatePrompt();
}}

function updatePrompt() {{
  const st = DATA.styles.find(s => s.id === state.selected);
  const pal = state.palette || (st ? st.default_palette : "baker_pastel");
  const ov = state.overlays.size ? Array.from(state.overlays).join(",") : "none";
  const bg = state.bg === "style_default" ? (st ? st.bg_color : "#FFFFFF") : state.bg;
  document.getElementById("promptBox").value = state.codeMode === "agent"
    ? (lang === "zh"
      ? `使用 pymol-complex-studio 渲染：\n风格: ${{state.selected}} | 配色: ${{pal}} | 类型: ${{state.ctype}} | 布局: ${{state.layout}} | 叠加: ${{ov}} | 标签: callout_outer | 背景: ${{bg}} | 导出: png+pse+pml, ${{state.dpi}}dpi`
      : `Render with pymol-complex-studio:\nstyle: ${{state.selected}} | palette: ${{pal}} | type: ${{state.ctype}} | layout: ${{state.layout}} | overlays: ${{ov}} | label_mode: callout_outer | bg: ${{bg}} | export: png+pse+pml, ${{state.dpi}}dpi`)
    : `$(python scripts/find_pymol.py) scripts/render_complex.py \\\n  --input YOUR_COMPLEX.pdb \\\n  --style ${{state.selected}} --palette ${{pal}} \\\n  --type ${{state.ctype}} --layout ${{state.layout}} \\\n  --overlays ${{ov}} --label-mode callout_outer \\\n  --bg "${{bg}}" --dpi ${{state.dpi}} --outdir ./pymol_output`;
}}

function renderSlider() {{
  const rL = (DATA.results[state.ctype]||{{}})[state.baL] || {{}};
  const rR = (DATA.results[state.ctype]||{{}})[state.baR] || {{}};
  const sL = DATA.styles.find(x => x.id === state.baL);
  const sR = DATA.styles.find(x => x.id === state.baR);
  document.getElementById("baImgL").src = rL.image || "";
  document.getElementById("baImgR").src = rR.image || "";
  document.getElementById("baTagL").textContent = sL ? sName(sL) : state.baL;
  document.getElementById("baTagR").textContent = sR ? sName(sR) : state.baR;
  document.getElementById("baTop").style.background = sL && (sL.bg_color||"").toLowerCase()==="#090d16" ? "#090d16" : (sL && (sL.bg_color||"").toLowerCase()==="#0d2b45" ? "#0d2b45" : "#fff");
  document.getElementById("baWrap").style.background = sR && (sR.bg_color||"").toLowerCase()==="#090d16" ? "#090d16" : (sR && (sR.bg_color||"").toLowerCase()==="#0d2b45" ? "#0d2b45" : "#fff");
}}

function openCompare() {{
  document.getElementById("cmpGrid").innerHTML = Array.from(state.compare).map(id => {{
    const s = DATA.styles.find(x => x.id === id);
    const res = (DATA.results[state.ctype]||{{}})[id] || {{}};
    return `<div class="cmp-col"><img src="${{res.image||''}}" /><div class="cap"><strong>#${{s.order}} ${{sName(s)}}</strong><br/><span style="color:var(--muted)">${{s.id}} · ${{s.reference}}</span></div></div>`;
  }}).join("");
  document.getElementById("cmpModal").classList.add("open");
}}

function openDetail(id) {{
  const s = DATA.styles.find(x => x.id === id);
  const res = (DATA.results[state.ctype]||{{}})[id] || {{}};
  document.getElementById("detTitle").textContent = `#${{s.order}} ${{sName(s)}} (${{s.id}})`;
  document.getElementById("detImg").src = res.image || "";
  document.getElementById("detRef").textContent = s.reference;
  document.getElementById("detDesc").textContent = sDesc(s);
  document.getElementById("detCfg").textContent = JSON.stringify({{ representation: s.representation, coloring_mode: s.coloring_mode, default_palette: s.default_palette, default_overlays: s.default_overlays, bg_color: s.bg_color, settings: s.settings }}, null, 2);
  document.getElementById("detailModal").classList.add("open");
}}

function openImageZoom(src, title) {{
  document.getElementById("detTitle").textContent = title;
  document.getElementById("detImg").src = src;
  document.getElementById("detRef").textContent = "PyMOL 3.0.3 Rendered Multi-Panel Figure";
  document.getElementById("detDesc").textContent = "";
  document.getElementById("detCfg").textContent = document.getElementById("promptBox").value;
  document.getElementById("detailModal").classList.add("open");
}}

function showToast(msg) {{ const t = document.getElementById("toast"); t.textContent = msg; t.classList.add("show"); setTimeout(() => t.classList.remove("show"), 2000); }}

(function initSlider() {{
  const wrap = document.getElementById("baWrap"), top = document.getElementById("baTop"), handle = document.getElementById("baHandle");
  let drag = false;
  function setPct(x) {{
    const r = wrap.getBoundingClientRect();
    const pct = Math.max(2, Math.min(98, ((x - r.left) / r.width) * 100));
    top.style.clipPath = `inset(0 ${{100-pct}}% 0 0)`;
    handle.style.left = pct + "%";
  }}
  wrap.addEventListener("pointerdown", e => {{ drag = true; wrap.setPointerCapture(e.pointerId); setPct(e.clientX); }});
  wrap.addEventListener("pointermove", e => {{ if (drag) setPct(e.clientX); }});
  wrap.addEventListener("pointerup", () => drag = false);
}})();

function renderAll() {{ renderStatic(); renderGroupsAndTags(); renderGrid(); updateSidebar(); renderStage(); renderSlider(); }}

document.getElementById("langBtn").onclick = () => {{ lang = lang === "zh" ? "en" : "zh"; localStorage.setItem("pcs_lang", lang); renderAll(); }};
document.getElementById("searchBox").oninput = e => {{ state.q = e.target.value; renderGrid(); }};
document.getElementById("dpiSel").onchange = e => {{ state.dpi = e.target.value; updatePrompt(); }};
document.getElementById("tabAgent").onclick = () => {{ state.codeMode = "agent"; document.getElementById("tabAgent").classList.add("active"); document.getElementById("tabCli").classList.remove("active"); document.getElementById("copyBtn").textContent = T().copyAgent; updatePrompt(); }};
document.getElementById("tabCli").onclick = () => {{ state.codeMode = "cli"; document.getElementById("tabCli").classList.add("active"); document.getElementById("tabAgent").classList.remove("active"); document.getElementById("copyBtn").textContent = T().copyCli; updatePrompt(); }};
document.getElementById("closeCmp").onclick = () => document.getElementById("cmpModal").classList.remove("open");
document.getElementById("closeDet").onclick = () => document.getElementById("detailModal").classList.remove("open");
document.getElementById("cmpModal").onclick = e => {{ if (e.target.id === "cmpModal") e.target.classList.remove("open"); }};
document.getElementById("detailModal").onclick = e => {{ if (e.target.id === "detailModal") e.target.classList.remove("open"); }};
document.getElementById("copyBtn").onclick = async () => {{
  const val = document.getElementById("promptBox").value;
  try {{ await navigator.clipboard.writeText(val); }} catch {{ document.getElementById("promptBox").select(); document.execCommand("copy"); }}
  showToast(T().toastCopied);
}};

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
    palettes_db = json.loads((SKILL_ROOT / "config" / "palettes.json").read_text(encoding="utf-8"))
    layouts_db = json.loads((SKILL_ROOT / "config" / "layouts.json").read_text(encoding="utf-8"))
    manifest = json.loads((GALLERY_SRC / "manifest.json").read_text(encoding="utf-8"))

    cnt, png_mb, webp_mb = _convert_gallery_webp(manifest)
    hg = _build_hero_grid(styles_db)
    hm = _build_hero_multipanel(manifest)
    idx = _build_bilingual_html(styles_db, palettes_db, layouts_db, manifest)

    print(f"WebP converted: {cnt} files | {png_mb} MB PNG -> {webp_mb} MB WebP")
    print(f"Hero grid (6x5): {hg} ({hg.stat().st_size // 1024} KB)")
    print(f"Hero multipanel (2x2): {hm} ({hm.stat().st_size // 1024} KB)")
    print(f"Showcase HTML: {idx} ({idx.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
