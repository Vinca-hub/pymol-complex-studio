# -*- coding: utf-8 -*-
"""
GitHub 开源展台一键构建脚本：
1. 生成 docs/hero_grid.png         — 15 种招牌风格 3x5 对比总览海报（供 README 首屏）
2. 生成 docs/hero_multipanel.png   — 双联 + 三联 + 四联多面板主图拼合展示图
3. 生成 docs/gallery/**/*.webp     — 全部 60 张画廊图 + 3 张 Demo 轻量 WebP 缩略图
4. 生成 docs/index.html            — 中英双语静态交互展台（GitHub Pages 直接托管）
   支持：EN/中文切换、复合物切换、标签筛选、搜索、并排对比、Before/After 拖动滑块、
        详情弹窗（含关键 PyMOL 参数）、Agent 口令 / CLI 命令双模式一键复制！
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
PAGES_URL = "https://vinca-hub.github.io/pymol-complex-studio/"

# 英文摘要补充（确保切换到 EN 模式时 100% 英文专业表达）
EN_SUMMARIES: Dict[str, str] = {
    "nature_crisp": "Pure white background, balanced shading, crisp dark outlines, and subtle shadows for general manuscript figures.",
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
    "alphafold_plddt": "Official four-band AlphaFold pLDDT confidence colors (auto-detects 0-100 / 0-1 or falls back to B-factor gradient).",
    "spotlight_cutaway": "Slab cutaway surface with solid interior capping exposing deeply buried binding cavities and ligands.",
    "ink_blueprint": "Pure monochrome black-and-white silhouette sketch (ray_trace_mode=2) ideal for schematics and vector tracing.",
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
}

EN_LAYOUT_LABELS: Dict[str, str] = {
    "single": "Single High-Res",
    "global_inset": "2-Panel · Global + Inset",
    "triad_openbook": "3-Panel · Overview + Open-book",
    "quad_full": "4-Panel · Full Manuscript Figure",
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


def _convert_gallery_webp() -> Tuple[int, float, float]:
    """将 assets/gallery 下的展示 PNG 转为 docs/gallery 轻量 WebP，返回 (count, png_mb, webp_mb)。"""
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
            im = Image.open(fp).convert("RGB")
            im.save(str(out_fp), "WEBP", quality=85, method=6)
            src_bytes += fp.stat().st_size
            dst_bytes += out_fp.stat().st_size
            count += 1

    # Demo 仅转换最终合成主图（不重复打包分面板中间图）
    ddemo = GALLERY_OUT / "_demos"
    ddemo.mkdir(parents=True, exist_ok=True)
    for name in (
        "demo_global_inset_panel_global_inset.png",
        "demo_triad_openbook_panel_triad_openbook.png",
        "demo_quad_full_panel_quad_full.png",
    ):
        fp = GALLERY_SRC / "_demos" / name
        if fp.exists():
            out_fp = ddemo / (fp.stem + ".webp")
            Image.open(fp).convert("RGB").save(str(out_fp), "WEBP", quality=88, method=6)
            src_bytes += fp.stat().st_size
            dst_bytes += out_fp.stat().st_size
            count += 1

    return count, round(src_bytes / (1024 * 1024), 2), round(dst_bytes / (1024 * 1024), 2)


def _build_hero_grid(styles_db: Dict) -> Path:
    """生成 3x5（15 种风格）对比总览大海报（使用极具表现力的 1YCR + 1T46 混搭或纯 1YCR）。"""
    # 展示 15 种风格（多数使用蛋白-多肽 1YCR，药化口袋展示最具代表性的 1T46！）
    cols, rows = 5, 3
    cw, ch = 460, 390
    gap = 20
    pad = 36
    header_h = 112
    foot_h = 44
    W = pad * 2 + cols * cw + (cols - 1) * gap
    H = header_h + rows * ch + (rows - 1) * gap + pad + foot_h

    canvas = Image.new("RGB", (W, H), (245, 247, 250))
    draw = ImageDraw.Draw(canvas)

    # 顶部横幅
    f_h1 = _load_font(42, bold=True)
    f_sub = _load_font(20, bold=False)
    f_card_t = _load_font(18, bold=True)
    f_card_id = _load_font(13, bold=False)
    f_badge = _load_font(13, bold=True)
    f_foot = _load_font(15, bold=False)

    draw.text((pad, 24), "pymol-complex-studio  ·  15 Publication-Ready PyMOL Styles", fill=(18, 24, 34), font=f_h1)
    draw.text(
        (pad, 78),
        "Verified on PyMOL 3.0.3  ·  Peptide (1YCR)  |  Small-Molecule (1T46)  |  Antibody-Antigen (1VFB)  |  PPI (1BRS)  ·  Zero-Overlap Callout Labels",
        fill=(88, 98, 112),
        font=f_sub,
    )

    ordered = sorted(styles_db["styles"].items(), key=lambda kv: kv[1]["order"])
    for idx, (sid, cfg) in enumerate(ordered[:15]):
        r, c = divmod(idx, cols)
        x0 = pad + c * (cw + gap)
        y0 = header_h + r * (ch + gap)
        x1, y1 = x0 + cw, y0 + ch

        # 白底阴影卡片
        draw.rounded_rectangle([x0 + 2, y0 + 3, x1 + 2, y1 + 3], radius=16, fill=(224, 229, 236))
        draw.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=(255, 255, 255), outline=(218, 224, 232), width=1)

        # JMC 风格用小分子 1T46 展示最惊艳，YRB 用 PPI 1BRS，其余用 1YCR 保持统一可比性！
        ctype = "ligand" if sid == "jmc_medchem_pocket" else ("ppi" if sid == "yrb_interface" else "peptide")
        img_p = GALLERY_SRC / ctype / f"{sid}.png"
        is_dark = (cfg.get("bg_color", "#FFFFFF").lower() == "#090d16")
        img_bg = (9, 13, 22) if is_dark else (255, 255, 255)
        img_h = ch - 68
        draw.rounded_rectangle([x0 + 10, y0 + 10, x1 - 10, y0 + img_h], radius=10, fill=img_bg)

        if img_p.exists():
            im = Image.open(img_p).convert("RGB")
            iw, ih = im.size
            avail_w, avail_h = (cw - 24), (img_h - 14)
            scale = min(avail_w / iw, avail_h / ih)
            nw, nh = int(iw * scale), int(ih * scale)
            resized = im.resize((nw, nh), Image.LANCZOS)
            px = x0 + (cw - nw) // 2
            py = y0 + 10 + (img_h - 10 - nh) // 2
            canvas.paste(resized, (px, py))

        # 序号与来源徽章
        badge_txt = f"#{cfg['order']}"
        draw.rounded_rectangle([x0 + 18, y0 + 18, x0 + 58, y0 + 40], radius=11, fill=(22, 27, 34))
        draw.text((x0 + 27, y0 + 20), badge_txt, fill=(255, 255, 255), font=f_badge)

        if ctype != "peptide":
            tag_t = "1T46 Ligand" if ctype == "ligand" else "1BRS PPI"
            tw = 114 if ctype == "ligand" else 92
            draw.rounded_rectangle([x1 - tw - 18, y0 + 18, x1 - 18, y0 + 40], radius=11, fill=(11, 107, 203))
            draw.text((x1 - tw - 8, y0 + 20), tag_t, fill=(255, 255, 255), font=f_badge)

        # 底部文字
        draw.text((x0 + 14, y0 + img_h + 10), cfg["name_en"], fill=(20, 25, 32), font=f_card_t)
        draw.text((x0 + 14, y0 + img_h + 36), f"{sid}  ·  {cfg['name_cn']}", fill=(98, 108, 122), font=f_card_id)

    draw.text(
        (pad, H - foot_h + 10),
        "Note: apbs_electrostatic uses AMBER PQR Coulombic ESP fallback when APBS lacks MSVCR120.dll.  All figures include reproducible .pml & editable .pse exports.",
        fill=(108, 118, 132),
        font=f_foot,
    )

    out_path = DOCS_DIR / "hero_grid.png"
    canvas.save(str(out_path), optimize=True)
    return out_path


def _build_hero_multipanel() -> Path:
    """将 3 个多面板主图拼合为 README 专用的宽屏展示条。"""
    W = 2200
    pad = 28
    gap = 24
    header_h = 84
    items = [
        ("2-Panel · Global + Inset (1T46 · JMC MedChem)", GALLERY_SRC / "_demos" / "demo_global_inset_panel_global_inset.png"),
        ("3-Panel · Overview + Open-book (1YCR · Baker Cutout)", GALLERY_SRC / "_demos" / "demo_triad_openbook_panel_triad_openbook.png"),
        ("4-Panel · Full Manuscript Figure (1BRS · YRB Interface)", GALLERY_SRC / "_demos" / "demo_quad_full_panel_quad_full.png"),
    ]
    # 上排左右并排 2+3，下排整宽居中放 4-panel
    top_w = (W - pad * 2 - gap) // 2
    top_h = 560
    bot_h = 1020
    H = header_h + top_h + gap + bot_h + pad
    canvas = Image.new("RGB", (W, H), (245, 247, 250))
    draw = ImageDraw.Draw(canvas)

    f_h = _load_font(34, bold=True)
    f_c = _load_font(20, bold=True)
    draw.text((pad, 24), "Automated Multi-Panel Composition  ·  PNG + Editable .pse + Reproducible .pml", fill=(18, 24, 34), font=f_h)

    boxes = [
        (pad, header_h, pad + top_w, header_h + top_h),
        (pad + top_w + gap, header_h, W - pad, header_h + top_h),
        (pad, header_h + top_h + gap, W - pad, header_h + top_h + gap + bot_h),
    ]
    for (cap, fp), (x0, y0, x1, y1) in zip(items, boxes):
        draw.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=(255, 255, 255), outline=(218, 224, 232), width=2)
        draw.text((x0 + 20, y0 + 14), cap, fill=(38, 46, 58), font=f_c)
        if fp.exists():
            im = Image.open(fp).convert("RGB")
            iw, ih = im.size
            avail_w, avail_h = (x1 - x0 - 32), (y1 - y0 - 66)
            scale = min(avail_w / iw, avail_h / ih)
            nw, nh = int(iw * scale), int(ih * scale)
            resized = im.resize((nw, nh), Image.LANCZOS)
            px = x0 + (x1 - x0 - nw) // 2
            py = y0 + 52 + (avail_h - nh) // 2
            canvas.paste(resized, (px, py))

    out_path = DOCS_DIR / "hero_multipanel.png"
    canvas.save(str(out_path), optimize=True)
    return out_path


def _build_bilingual_html(styles_db: Dict, palettes_db: Dict, layouts_db: Dict, manifest: Dict) -> Path:
    styles_list = []
    for sid, cfg in sorted(styles_db["styles"].items(), key=lambda kv: kv[1]["order"]):
        styles_list.append({
            "id": sid,
            **cfg,
            "summary_en": EN_SUMMARIES.get(sid, cfg.get("summary", "")),
        })

    # 将 manifest 图片路径改成 docs/gallery/...webp
    results_web = {}
    for ct, smap in manifest.get("results", {}).items():
        results_web[ct] = {}
        for sid, info in smap.items():
            c = dict(info)
            if c.get("image"):
                c["image"] = c["image"].replace(".png", ".webp")
            results_web[ct][sid] = c

    demos_web = {}
    for lid, info in manifest.get("multipanel_demos", {}).items():
        c = dict(info)
        if c.get("final_figure"):
            fn = Path(c["final_figure"]).stem + ".webp"
            c["image"] = f"gallery/_demos/{fn}"
        demos_web[lid] = c

    payload = {
        "repo_url": REPO_URL,
        "styles": styles_list,
        "palettes": {
            k: {**v, "label_en": EN_PALETTE_LABELS.get(k, v.get("label", k))}
            for k, v in palettes_db["palettes"].items()
        },
        "layouts": {
            k: {**v, "label_en": EN_LAYOUT_LABELS.get(k, v.get("label", k))}
            for k, v in layouts_db["layouts"].items()
        },
        "results": results_web,
        "demos": demos_web,
    }
    data_json = json.dumps(payload, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>pymol-complex-studio · Publication-Ready PyMOL Style Gallery</title>
<style>
  :root {{
    --bg: #f4f6fa;
    --card: #ffffff;
    --ink: #141923;
    --muted: #5a6577;
    --border: #dce2ea;
    --accent: #0b6bcb;
    --accent-soft: #e8f1fb;
    --ok: #137333;
    --ok-bg: #e6f4ea;
    --warn: #a05a00;
    --warn-bg: #fef7e0;
    --radius: 14px;
    --shadow: 0 2px 10px rgba(20,25,35,0.06);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    background: var(--bg);
    color: var(--ink);
  }}
  a {{ color: var(--accent); text-decoration: none; }}
  header {{
    position: sticky; top: 0; z-index: 30;
    background: rgba(255,255,255,0.92); backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border);
    padding: 12px 22px;
    display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between;
  }}
  .brand h1 {{ margin: 0; font-size: 18px; font-weight: 800; letter-spacing: -0.02em; }}
  .brand p {{ margin: 2px 0 0; font-size: 12px; color: var(--muted); }}
  .top-actions {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .seg {{ display: inline-flex; background: #eaeff5; padding: 3px; border-radius: 10px; gap: 2px; }}
  .seg button {{
    border: 0; background: transparent; padding: 6px 11px; border-radius: 7px;
    font-size: 12.5px; color: var(--muted); cursor: pointer; font-weight: 600;
  }}
  .seg button.active {{ background: #fff; color: var(--ink); box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
  .lang-btn, .gh-btn {{
    border: 1px solid var(--border); background: #fff; color: var(--ink);
    padding: 6px 12px; border-radius: 9px; font-size: 12.5px; font-weight: 600; cursor: pointer;
  }}
  .gh-btn {{ background: #141923; color: #fff; border-color: #141923; }}
  input[type="search"] {{
    border: 1px solid var(--border); border-radius: 9px; padding: 6px 11px;
    font-size: 12.5px; background: #fff; min-width: 170px; outline: none;
  }}
  input[type="search"]:focus {{ border-color: var(--accent); }}
  .workspace {{
    display: grid; grid-template-columns: 1fr 365px; gap: 20px;
    padding: 20px 22px 48px; max-width: 1680px; margin: 0 auto; align-items: start;
  }}
  @media (max-width: 1140px) {{ .workspace {{ grid-template-columns: 1fr; }} .sidebar {{ position: static !important; }} }}
  .tags-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; align-items: center; }}
  .chip {{
    border: 1px solid var(--border); background: #fff; color: var(--muted);
    border-radius: 999px; padding: 5px 11px; font-size: 12px; cursor: pointer;
  }}
  .chip.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .compare-btn {{
    margin-left: auto; border: 1px solid var(--accent); background: var(--accent-soft);
    color: var(--accent); padding: 6px 13px; border-radius: 999px; font-size: 12px; font-weight: 600; cursor: pointer;
  }}
  .compare-btn:disabled {{ opacity: 0.4; cursor: not-allowed; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }}
  .card {{
    background: var(--card); border: 2px solid transparent; border-radius: var(--radius);
    overflow: hidden; box-shadow: var(--shadow); cursor: pointer;
    display: flex; flex-direction: column; transition: transform 0.15s, border-color 0.15s, box-shadow 0.15s;
  }}
  .card:hover {{ transform: translateY(-2px); box-shadow: 0 8px 22px rgba(20,25,35,0.10); }}
  .card.selected {{ border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }}
  .thumb {{ position: relative; aspect-ratio: 4/3; background: #fff; overflow: hidden; }}
  .thumb.dark {{ background: #090d16; }}
  .thumb img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
  .badge-l, .badge-r {{
    position: absolute; top: 8px; font-size: 11px; font-weight: 700;
    padding: 2px 8px; border-radius: 999px;
  }}
  .badge-l {{ left: 8px; background: rgba(20,25,35,0.78); color: #fff; }}
  .badge-r {{ right: 8px; background: var(--ok-bg); color: var(--ok); }}
  .badge-r.warn {{ background: var(--warn-bg); color: var(--warn); }}
  .cbody {{ padding: 12px 14px 13px; display: flex; flex-direction: column; gap: 5px; flex: 1; }}
  .ctitle {{ font-size: 14.5px; font-weight: 700; margin: 0; }}
  .cid {{ font-size: 11px; color: var(--muted); font-family: ui-monospace, Consolas, monospace; }}
  .cref {{ font-size: 11.5px; color: var(--accent); font-weight: 500; }}
  .cdesc {{ font-size: 12px; color: var(--muted); line-height: 1.48; flex: 1; margin: 2px 0; }}
  .cfoot {{
    display: flex; justify-content: space-between; align-items: center;
    border-top: 1px solid #eef1f5; padding-top: 8px; font-size: 12px;
  }}
  .detail-link {{ color: var(--accent); font-size: 11.5px; font-weight: 600; cursor: pointer; background: none; border: 0; padding: 0; }}
  /* 侧栏 */
  .sidebar {{
    position: sticky; top: 76px; background: var(--card); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 16px; box-shadow: var(--shadow);
  }}
  .sidebar h2 {{ margin: 0 0 3px; font-size: 15.5px; }}
  .sidebar .sub {{ margin: 0 0 12px; font-size: 12px; color: var(--muted); }}
  .field {{ margin-bottom: 12px; }}
  .field label {{ display: block; font-size: 12px; font-weight: 600; margin-bottom: 4px; }}
  .field select {{ width: 100%; padding: 7px 9px; border-radius: 8px; border: 1px solid var(--border); background: #fff; font-size: 12.5px; }}
  .swatches {{ display: flex; gap: 4px; margin-top: 5px; flex-wrap: wrap; }}
  .swatch {{ width: 17px; height: 17px; border-radius: 4px; border: 1px solid rgba(0,0,0,0.12); }}
  .ov-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }}
  .ov-item {{ display: flex; align-items: center; gap: 5px; font-size: 12px; padding: 5px 7px; border: 1px solid var(--border); border-radius: 7px; cursor: pointer; }}
  .code-tabs {{ display: flex; gap: 4px; margin-bottom: 6px; }}
  .code-tabs button {{
    flex: 1; padding: 5px 8px; font-size: 12px; border: 1px solid var(--border);
    background: #f5f7fa; border-radius: 7px; cursor: pointer; font-weight: 600; color: var(--muted);
  }}
  .code-tabs button.active {{ background: var(--accent-soft); color: var(--accent); border-color: var(--accent); }}
  .prompt-box {{
    width: 100%; min-height: 104px; padding: 9px;
    font-family: ui-monospace, Consolas, monospace; font-size: 11.5px; line-height: 1.48;
    border: 1px solid var(--border); border-radius: 9px; background: #f8fafc; color: #141923; resize: vertical;
  }}
  .copy-btn {{
    margin-top: 8px; width: 100%; padding: 10px; border: 0; border-radius: 10px;
    background: var(--accent); color: #fff; font-size: 13px; font-weight: 700; cursor: pointer;
  }}
  .copy-btn:hover {{ background: #0959a8; }}
  /* Before / After 拖动滑块 */
  .section-box {{
    margin-top: 24px; background: #fff; border: 1px solid var(--border);
    border-radius: var(--radius); padding: 18px; box-shadow: var(--shadow);
  }}
  .section-box h3 {{ margin: 0 0 12px; font-size: 15.5px; display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between; }}
  .ba-wrap {{
    position: relative; width: 100%; max-width: 780px; aspect-ratio: 4/3;
    margin: 0 auto; overflow: hidden; border-radius: 12px; border: 1px solid var(--border); background: #fff;
    user-select: none;
  }}
  .ba-wrap img {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; pointer-events: none; }}
  .ba-top {{ position: absolute; inset: 0; overflow: hidden; clip-path: inset(0 50% 0 0); background: #fff; }}
  .ba-handle {{
    position: absolute; top: 0; bottom: 0; left: 50%; width: 3px; background: var(--accent);
    pointer-events: none;
  }}
  .ba-knob {{
    position: absolute; top: 50%; left: 50%; transform: translate(-50%,-50%);
    width: 34px; height: 34px; border-radius: 50%; background: var(--accent); color: #fff;
    display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 700;
    box-shadow: 0 2px 8px rgba(0,0,0,0.25);
  }}
  .ba-tag {{
    position: absolute; top: 10px; background: rgba(20,25,35,0.72); color: #fff;
    padding: 3px 10px; border-radius: 999px; font-size: 11.5px; font-weight: 600;
  }}
  .ba-tag.l {{ left: 10px; }} .ba-tag.r {{ right: 10px; }}
  .demo-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }}
  .demo-card {{ border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }}
  .demo-card img {{ width: 100%; display: block; background: #fff; cursor: zoom-in; }}
  .demo-card .dcap {{ padding: 8px 11px; font-size: 12px; color: var(--muted); }}
  /* 弹窗 */
  .modal-bg {{
    position: fixed; inset: 0; background: rgba(10,14,20,0.72);
    display: none; align-items: center; justify-content: center; z-index: 60; padding: 20px;
  }}
  .modal-bg.open {{ display: flex; }}
  .modal {{ background: #fff; border-radius: 16px; max-width: 1260px; width: 100%; max-height: 90vh; overflow: auto; padding: 18px 20px; }}
  .modal-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }}
  .close-btn {{ border: 0; background: #edf0f4; border-radius: 8px; padding: 6px 12px; cursor: pointer; font-weight: 600; }}
  .detail-layout {{ display: grid; grid-template-columns: 1.3fr 1fr; gap: 18px; align-items: start; }}
  @media (max-width: 900px) {{ .detail-layout {{ grid-template-columns: 1fr; }} }}
  .detail-img {{ width: 100%; border-radius: 12px; border: 1px solid var(--border); background: #f8fafc; }}
  pre.cfg-box {{ background: #0f172a; color: #e2e8f0; padding: 12px; border-radius: 10px; font-size: 11.5px; overflow: auto; max-height: 360px; }}
  .cmp-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }}
  .cmp-col {{ border: 1px solid var(--border); border-radius: 11px; overflow: hidden; }}
  .cmp-col img {{ width: 100%; aspect-ratio: 4/3; object-fit: contain; background: #f4f6f9; display: block; }}
  .cmp-col .cap {{ padding: 9px 11px; font-size: 12px; }}
  .toast {{
    position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%);
    background: #141923; color: #fff; padding: 10px 20px; border-radius: 999px;
    font-size: 13px; opacity: 0; pointer-events: none; transition: opacity 0.2s; z-index: 80;
  }}
  .toast.show {{ opacity: 1; }}
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>pymol-complex-studio</h1>
    <p id="subTitle">15 种顶刊实测 PyMOL 风格 × 4 类复合物 · 外环引线零遮挡标注</p>
  </div>
  <div class="top-actions">
    <div class="seg" id="typeSeg"></div>
    <input type="search" id="searchBox" placeholder="Search / 搜索风格..." />
    <button class="lang-btn" id="langBtn">EN / 中文</button>
    <a class="gh-btn" id="ghLink" href="{REPO_URL}" target="_blank" rel="noopener">GitHub</a>
  </div>
</header>

<div class="workspace">
  <main>
    <div class="tags-row" id="tagBar"></div>
    <div class="grid" id="styleGrid"></div>

    <section class="section-box">
      <h3>
        <span id="baTitle">Before / After 风格对比滑块</span>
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

    <section class="section-box" id="demoSection">
      <h3 id="demoTitle">自动多面板主图实测样例（Global+Inset / Open-book / Quad Full）</h3>
      <div class="demo-grid" id="demoGrid"></div>
    </section>
  </main>

  <aside class="sidebar">
    <h2 id="selTitle"></h2>
    <p class="sub" id="selSub"></p>

    <div class="field">
      <label id="lblPalette"></label>
      <select id="paletteSel"></select>
      <div class="swatches" id="swatchRow"></div>
    </div>

    <div class="field">
      <label id="lblLayout"></label>
      <select id="layoutSel"></select>
    </div>

    <div class="field">
      <label id="lblBgDpi"></label>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
        <select id="bgSel"></select>
        <select id="dpiSel">
          <option value="300">300 DPI</option>
          <option value="600">600 DPI</option>
        </select>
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

<div class="modal-bg" id="cmpModal">
  <div class="modal">
    <div class="modal-head"><h3 id="cmpTitle"></h3><button class="close-btn" id="closeCmp">×</button></div>
    <div class="cmp-grid" id="cmpGrid"></div>
  </div>
</div>

<div class="modal-bg" id="detailModal">
  <div class="modal">
    <div class="modal-head"><h3 id="detTitle"></h3><button class="close-btn" id="closeDet">×</button></div>
    <div class="detail-layout">
      <img class="detail-img" id="detImg" />
      <div>
        <p id="detRef" style="color:var(--accent);font-weight:600;margin:0 0 6px;font-size:13px;"></p>
        <p id="detDesc" style="color:var(--muted);font-size:13px;line-height:1.55;margin:0 0 12px;"></p>
        <div style="font-size:12px;font-weight:700;margin-bottom:6px;" id="detCfgLbl">PyMOL Settings JSON</div>
        <pre class="cfg-box" id="detCfg"></pre>
      </div>
    </div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
const DATA = {data_json};
const I18N = {{
  zh: {{
    subTitle: "15 种顶刊实测 PyMOL 风格 × 4 类复合物 · 外环引线零遮挡标注",
    types: [["peptide","蛋白-多肽 (1YCR)"],["ligand","小分子 (1T46)"],["antibody","抗体-抗原 (1VFB)"],["ppi","蛋白-蛋白 (1BRS)"]],
    tags: {{all:"全部 (15)",outline:"描边",matte:"哑光",ao:"AO 柔光",glossy:"光泽",dark:"暗黑封面",surface:"功能表面",functional:"属性映射",transparent:"透明透视",cutaway:"剖面切面",minimal:"极简",illustration:"插画",sketch:"线稿"}},
    ov: [["hbonds","氢键虚线"],["saltbridge","盐桥虚线"],["pi_stack","π-π 堆积"],["hydrophobic","疏水接触"],["hotspots","热点残基"],["labels","外环引线标签"]],
    bg: [["style_default","跟随风格默认"],["#FFFFFF","纯白背景"],["transparent","透明背景"],["#090D16","暗黑封面底"]],
    lblPalette: "配色板（覆盖风格默认）",
    lblLayout: "构图与多面板拼图",
    lblBgDpi: "背景与分辨率",
    lblOverlays: "相互作用与标签叠加层",
    tabAgent: "Agent 口令",
    tabCli: "CLI 命令",
    copyAgent: "复制 Agent 定制口令",
    copyCli: "复制 CLI 终端命令",
    compareBtn: n => `并排对比 (${{n}}/4)`,
    cmpTitle: "风格并排对比",
    cmpLabel: "对比",
    detailBtn: "参数详情",
    baTitle: "Before / After 拖动对比滑块",
    demoTitle: "自动多面板主图实测样例（Global+Inset / Open-book / Quad Full）",
    badgeOk: s => `实测通过 · ${{s}}s`,
    badgeEsp: s => `库仑ESP · ${{s}}s`,
    toastCopied: "已复制到剪贴板！",
    toastMaxCmp: "最多同时对比 4 个风格",
    defaultPal: "跟随风格默认",
    cbStar: " ★色盲友好",
    detCfgLbl: "核心 PyMOL 参数（styles.json）",
    demos: {{
      global_inset: "双联 · Global + Inset（1T46 · JMC 药化风）",
      triad_openbook: "三联 · 总览 + Open-book 翻书双面（1YCR · Baker 风）",
      quad_full: "四联 · 顶刊完整主图（1BRS · YRB 界面风）"
    }}
  }},
  en: {{
    subTitle: "15 Verified Publication-Ready PyMOL Styles × 4 Complex Types · Zero-Overlap Callout Labels",
    types: [["peptide","Peptide (1YCR)"],["ligand","Ligand (1T46)"],["antibody","Antibody (1VFB)"],["ppi","PPI (1BRS)"]],
    tags: {{all:"All (15)",outline:"Outline",matte:"Matte",ao:"AO Soft",glossy:"Glossy",dark:"Dark Cover",surface:"Surface",functional:"Property Map",transparent:"Glass",cutaway:"Cutaway",minimal:"Minimal",illustration:"Illustration",sketch:"Sketch"}},
    ov: [["hbonds","H-bonds"],["saltbridge","Salt bridges"],["pi_stack","π-π stacking"],["hydrophobic","Hydrophobic"],["hotspots","Hotspots"],["labels","Callout labels"]],
    bg: [["style_default","Style default"],["#FFFFFF","Pure white"],["transparent","Transparent"],["#090D16","Dark cover"]],
    lblPalette: "Color Palette (override default)",
    lblLayout: "Layout & Multi-Panel Composition",
    lblBgDpi: "Background & DPI",
    lblOverlays: "Interaction & Label Overlays",
    tabAgent: "Agent Prompt",
    tabCli: "CLI Command",
    copyAgent: "Copy Agent Prompt",
    copyCli: "Copy CLI Command",
    compareBtn: n => `Compare (${{n}}/4)`,
    cmpTitle: "Side-by-Side Comparison",
    cmpLabel: "Compare",
    detailBtn: "Details",
    baTitle: "Before / After Style Slider",
    demoTitle: "Automated Multi-Panel Composition Demos (PNG + .pse + .pml)",
    badgeOk: s => `Verified · ${{s}}s`,
    badgeEsp: s => `Coulomb ESP · ${{s}}s`,
    toastCopied: "Copied to clipboard!",
    toastMaxCmp: "Compare up to 4 styles at once",
    defaultPal: "Style default",
    cbStar: " ★CB-safe",
    detCfgLbl: "PyMOL Settings (styles.json)",
    demos: {{
      global_inset: "2-Panel · Global + Inset (1T46 · JMC MedChem)",
      triad_openbook: "3-Panel · Overview + Open-book (1YCR · Baker Cutout)",
      quad_full: "4-Panel · Full Manuscript Figure (1BRS · YRB Interface)"
    }}
  }}
}};

let lang = localStorage.getItem("pcs_lang") || (navigator.language.startsWith("zh") ? "zh" : "en");
let state = {{
  ctype: "peptide",
  tag: "all",
  q: "",
  selected: "baker_rfd",
  compare: new Set(),
  palette: "",
  layout: "global_inset",
  bg: "style_default",
  dpi: "300",
  overlays: new Set(["hbonds", "hotspots", "labels"]),
  codeMode: "agent",
  baL: "nature_crisp",
  baR: "dark_cover_glow"
}};

const T = () => I18N[lang];
const styleName = s => lang === "zh" ? s.name_cn : s.name_en;
const styleDesc = s => lang === "zh" ? s.summary : s.summary_en;

function renderStaticText() {{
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
  document.getElementById("demoTitle").textContent = T().demoTitle;
  document.getElementById("detCfgLbl").textContent = T().detCfgLbl;

  // Type seg
  const ts = document.getElementById("typeSeg");
  ts.innerHTML = T().types.map(([k, l]) => `<button data-type="${{k}}" class="${{state.ctype===k?'active':''}}">${{l}}</button>`).join("");
  ts.querySelectorAll("button").forEach(b => b.onclick = () => {{ state.ctype = b.dataset.type; renderAll(); }});

  // Palette select
  const pSel = document.getElementById("paletteSel");
  pSel.innerHTML = `<option value="">${{T().defaultPal}}</option>` + Object.entries(DATA.palettes).map(([id, p]) =>
    `<option value="${{id}}" ${{state.palette===id?'selected':''}}>${{lang==='zh'?p.label:p.label_en}}${{p.colorblind_safe?T().cbStar:''}}</option>`
  ).join("");
  pSel.onchange = () => {{ state.palette = pSel.value; renderSwatches(); updatePrompt(); }};

  // Layout select
  const lSel = document.getElementById("layoutSel");
  lSel.innerHTML = Object.entries(DATA.layouts).map(([id, l]) =>
    `<option value="${{id}}" ${{state.layout===id?'selected':''}}>${{lang==='zh'?l.label:l.label_en}}</option>`
  ).join("");
  lSel.onchange = () => {{ state.layout = lSel.value; updatePrompt(); }};

  // Bg select
  const bSel = document.getElementById("bgSel");
  bSel.innerHTML = T().bg.map(([k, l]) => `<option value="${{k}}" ${{state.bg===k?'selected':''}}>${{l}}</option>`).join("");
  bSel.onchange = () => {{ state.bg = bSel.value; updatePrompt(); }};

  // Overlays
  const ovG = document.getElementById("ovGrid");
  ovG.innerHTML = T().ov.map(([id, l]) => `
    <label class="ov-item"><input type="checkbox" value="${{id}}" ${{state.overlays.has(id)?'checked':''}} /><span>${{l}}</span></label>
  `).join("");
  ovG.querySelectorAll("input").forEach(cb => cb.onchange = () => {{
    cb.checked ? state.overlays.add(cb.value) : state.overlays.delete(cb.value);
    updatePrompt();
  }});

  // BA selects
  ["baLeft","baRight"].forEach((id, i) => {{
    const el = document.getElementById(id);
    const cur = i === 0 ? state.baL : state.baR;
    el.innerHTML = DATA.styles.map(s => `<option value="${{s.id}}" ${{s.id===cur?'selected':''}}>${{styleName(s)}}</option>`).join("");
    el.onchange = () => {{ if (i===0) state.baL = el.value; else state.baR = el.value; renderSlider(); }};
  }});
}}

function renderTags() {{
  const bar = document.getElementById("tagBar");
  bar.innerHTML = Object.entries(T().tags).map(([k, l]) =>
    `<button class="chip ${{state.tag===k?'active':''}}" data-tag="${{k}}">${{l}}</button>`
  ).join("") + `<button class="compare-btn" id="openCmpBtn" ${{state.compare.size<2?'disabled':''}}>${{T().compareBtn(state.compare.size)}}</button>`;
  bar.querySelectorAll(".chip").forEach(b => b.onclick = () => {{ state.tag = b.dataset.tag; renderTags(); renderGrid(); }});
  document.getElementById("openCmpBtn").onclick = openCompare;
}}

function renderGrid() {{
  const q = state.q.trim().toLowerCase();
  const list = DATA.styles.filter(s => {{
    if (state.tag !== "all" && !(s.category||[]).includes(state.tag)) return false;
    if (q && !`${{s.id}} ${{s.name_cn}} ${{s.name_en}} ${{s.reference}} ${{s.summary}} ${{s.summary_en}}`.toLowerCase().includes(q)) return false;
    return true;
  }});
  const grid = document.getElementById("styleGrid");
  grid.innerHTML = list.map(s => {{
    const res = ((DATA.results[state.ctype]||{{}})[s.id]) || {{}};
    const dark = (s.bg_color||"").toLowerCase() === "#090d16";
    const badge = res.ok
      ? (res.electrostatics_fallback ? `<span class="badge-r warn">${{T().badgeEsp(res.elapsed_sec)}}</span>` : `<span class="badge-r">${{T().badgeOk(res.elapsed_sec)}}</span>`)
      : "";
    return `
      <div class="card ${{state.selected===s.id?'selected':''}}" data-id="${{s.id}}">
        <div class="thumb ${{dark?'dark':''}}">
          ${{res.image ? `<img src="${{res.image}}" alt="${{s.name_en}}" loading="lazy" />` : ""}}
          <span class="badge-l">#${{s.order}}</span>${{badge}}
        </div>
        <div class="cbody">
          <div style="display:flex;justify-content:space-between;align-items:baseline;gap:6px;">
            <h3 class="ctitle">${{styleName(s)}}</h3>
            <span class="cid">${{s.id}}</span>
          </div>
          <div class="cref">${{s.reference}}</div>
          <p class="cdesc">${{styleDesc(s)}}</p>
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
    renderGrid(); updateSidebar();
  }});
  grid.querySelectorAll("[data-det]").forEach(btn => btn.onclick = e => {{
    e.stopPropagation(); openDetail(btn.dataset.det);
  }});
  grid.querySelectorAll(".cmp-cb").forEach(cb => cb.onchange = () => {{
    if (cb.checked) {{
      if (state.compare.size >= 4) {{ cb.checked = false; showToast(T().toastMaxCmp); return; }}
      state.compare.add(cb.dataset.id);
    }} else state.compare.delete(cb.dataset.id);
    renderTags();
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
  document.getElementById("selTitle").textContent = `#${{st.order}} ${{styleName(st)}}`;
  document.getElementById("selSub").textContent = `${{st.id}} · ${{st.reference}}`;
  renderSwatches();
  updatePrompt();
}}

function updatePrompt() {{
  const st = DATA.styles.find(s => s.id === state.selected);
  const pal = state.palette || (st ? st.default_palette : "baker_pastel");
  const ov = state.overlays.size ? Array.from(state.overlays).join(",") : "none";
  const bg = state.bg === "style_default" ? (st ? st.bg_color : "#FFFFFF") : state.bg;
  let txt = "";
  if (state.codeMode === "agent") {{
    txt = lang === "zh"
      ? `使用 pymol-complex-studio 渲染：\n风格: ${{state.selected}} | 配色: ${{pal}} | 类型: ${{state.ctype}} | 布局: ${{state.layout}} | 叠加: ${{ov}} | 标签: callout_outer | 背景: ${{bg}} | 导出: png+pse+pml, ${{state.dpi}}dpi`
      : `Render with pymol-complex-studio:\nstyle: ${{state.selected}} | palette: ${{pal}} | type: ${{state.ctype}} | layout: ${{state.layout}} | overlays: ${{ov}} | label_mode: callout_outer | bg: ${{bg}} | export: png+pse+pml, ${{state.dpi}}dpi`;
  }} else {{
    txt = `$(python scripts/find_pymol.py) scripts/render_complex.py \\\n  --input YOUR_COMPLEX.pdb \\\n  --style ${{state.selected}} --palette ${{pal}} \\\n  --type ${{state.ctype}} --layout ${{state.layout}} \\\n  --overlays ${{ov}} --label-mode callout_outer \\\n  --bg "${{bg}}" --dpi ${{state.dpi}} --outdir ./pymol_output`;
  }}
  document.getElementById("promptBox").value = txt;
}}

function renderSlider() {{
  const rL = (DATA.results[state.ctype]||{{}})[state.baL] || {{}};
  const rR = (DATA.results[state.ctype]||{{}})[state.baR] || {{}};
  const sL = DATA.styles.find(x => x.id === state.baL);
  const sR = DATA.styles.find(x => x.id === state.baR);
  document.getElementById("baImgL").src = rL.image || "";
  document.getElementById("baImgR").src = rR.image || "";
  document.getElementById("baTagL").textContent = sL ? styleName(sL) : state.baL;
  document.getElementById("baTagR").textContent = sR ? styleName(sR) : state.baR;
  document.getElementById("baTop").style.background = (sL && (sL.bg_color||"").toLowerCase()==="#090d16") ? "#090d16" : "#fff";
  document.getElementById("baWrap").style.background = (sR && (sR.bg_color||"").toLowerCase()==="#090d16") ? "#090d16" : "#fff";
}}

function renderDemos() {{
  const grid = document.getElementById("demoGrid");
  const entries = Object.entries(DATA.demos || {{}}).filter(([, v]) => v && v.image);
  grid.innerHTML = entries.map(([lid, v]) => `
    <div class="demo-card">
      <img src="${{v.image}}" alt="${{lid}}" loading="lazy" onclick="window.open('${{v.image}}','_blank')" />
      <div class="dcap"><strong>${{T().demos[lid] || lid}}</strong></div>
    </div>
  `).join("");
}}

function openCompare() {{
  const grid = document.getElementById("cmpGrid");
  grid.innerHTML = Array.from(state.compare).map(id => {{
    const s = DATA.styles.find(x => x.id === id);
    const res = (DATA.results[state.ctype]||{{}})[id] || {{}};
    return `<div class="cmp-col"><img src="${{res.image||''}}" /><div class="cap"><strong>#${{s.order}} ${{styleName(s)}}</strong><br/><span style="color:var(--muted)">${{s.id}} · ${{s.reference}}</span></div></div>`;
  }}).join("");
  document.getElementById("cmpModal").classList.add("open");
}}

function openDetail(id) {{
  const s = DATA.styles.find(x => x.id === id);
  const res = (DATA.results[state.ctype]||{{}})[id] || {{}};
  document.getElementById("detTitle").textContent = `#${{s.order}} ${{styleName(s)}} (${{s.id}})`;
  document.getElementById("detImg").src = res.image || "";
  document.getElementById("detRef").textContent = s.reference;
  document.getElementById("detDesc").textContent = styleDesc(s);
  document.getElementById("detCfg").textContent = JSON.stringify({{
    representation: s.representation,
    coloring_mode: s.coloring_mode,
    default_palette: s.default_palette,
    default_overlays: s.default_overlays,
    bg_color: s.bg_color,
    settings: s.settings
  }}, null, 2);
  document.getElementById("detailModal").classList.add("open");
}}

function showToast(msg) {{
  const t = document.getElementById("toast"); t.textContent = msg; t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2000);
}}

// 拖动滑块交互
(function initSlider() {{
  const wrap = document.getElementById("baWrap");
  const top = document.getElementById("baTop");
  const handle = document.getElementById("baHandle");
  let drag = false;
  function setPct(clientX) {{
    const r = wrap.getBoundingClientRect();
    const pct = Math.max(2, Math.min(98, ((clientX - r.left) / r.width) * 100));
    top.style.clipPath = `inset(0 ${{100-pct}}% 0 0)`;
    handle.style.left = pct + "%";
  }}
  wrap.addEventListener("pointerdown", e => {{ drag = true; wrap.setPointerCapture(e.pointerId); setPct(e.clientX); }});
  wrap.addEventListener("pointermove", e => {{ if (drag) setPct(e.clientX); }});
  wrap.addEventListener("pointerup", () => {{ drag = false; }});
}})();

function renderAll() {{
  renderStaticText(); renderTags(); renderGrid(); updateSidebar(); renderSlider(); renderDemos();
}}

document.getElementById("langBtn").onclick = () => {{ lang = lang === "zh" ? "en" : "zh"; localStorage.setItem("pcs_lang", lang); renderAll(); }};
document.getElementById("searchBox").oninput = e => {{ state.q = e.target.value; renderGrid(); }};
document.getElementById("dpiSel").onchange = e => {{ state.dpi = e.target.value; updatePrompt(); }};
document.getElementById("tabAgent").onclick = () => {{
  state.codeMode = "agent";
  document.getElementById("tabAgent").classList.add("active");
  document.getElementById("tabCli").classList.remove("active");
  document.getElementById("copyBtn").textContent = T().copyAgent;
  updatePrompt();
}};
document.getElementById("tabCli").onclick = () => {{
  state.codeMode = "cli";
  document.getElementById("tabCli").classList.add("active");
  document.getElementById("tabAgent").classList.remove("active");
  document.getElementById("copyBtn").textContent = T().copyCli;
  updatePrompt();
}};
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

    cnt, png_mb, webp_mb = _convert_gallery_webp()
    hg = _build_hero_grid(styles_db)
    hm = _build_hero_multipanel()
    idx = _build_bilingual_html(styles_db, palettes_db, layouts_db, manifest)

    print(f"WebP converted: {cnt} files | {png_mb} MB PNG -> {webp_mb} MB WebP")
    print(f"Hero grid: {hg} ({hg.stat().st_size // 1024} KB)")
    print(f"Hero multipanel: {hm} ({hm.stat().st_size // 1024} KB)")
    print(f"Showcase HTML: {idx} ({idx.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
