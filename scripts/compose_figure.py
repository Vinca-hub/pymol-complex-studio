# -*- coding: utf-8 -*-
"""
Pillow 多面板顶刊主图自动拼接引擎：
- 支持布局：single / global_inset / triad_openbook / quad_full
- 自动加载系统无衬线字体（Arial / Segoe UI / 微软雅黑）
- 自动适配浅底/深底文字与边框颜色
- 自动绘制面板标号（a, b, c, d）、子标题、Global->Inset 虚线引导框
- 自动绘制 APBS 静电势 / AlphaFold pLDDT / YRB 色标条与图例
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont
from smart_labels import annotate_image_with_callouts


def _hex_to_rgba(hex_str: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    if hex_str.lower() == "transparent":
        return (255, 255, 255, 0)
    h = hex_str.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def _is_dark(hex_str: str) -> bool:
    if hex_str.lower() == "transparent":
        return False
    r, g, b, _ = _hex_to_rgba(hex_str)
    return (0.299 * r + 0.587 * g + 0.114 * b) < 90


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\msyhbd.ttc",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\msyh.ttc",
        ]
    )
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _fit_paste(canvas: Image.Image, img_path: Path, box: Tuple[int, int, int, int], pad: int = 8) -> Tuple[Tuple[int, int, int, int], float, Tuple[int, int]]:
    """保持纵横比将 img 居中放入 box 内，返回 (绘制矩形, scale, (orig_w, orig_h))。"""
    x0, y0, x1, y1 = box
    bw = max(1, (x1 - x0) - pad * 2)
    bh = max(1, (y1 - y0) - pad * 2)
    im = Image.open(img_path).convert("RGBA")
    iw, ih = im.size
    scale = min(bw / iw, bh / ih)
    nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
    resized = im.resize((nw, nh), Image.LANCZOS)
    px = x0 + (x1 - x0 - nw) // 2
    py = y0 + (y1 - y0 - nh) // 2
    canvas.alpha_composite(resized, (px, py))
    return (px, py, px + nw, py + nh), scale, (iw, ih)


def _draw_dashed_rect(draw: ImageDraw.ImageDraw, rect: Tuple[int, int, int, int], color, width: int = 3, dash: int = 10, gap: int = 7):
    x0, y0, x1, y1 = rect
    # 上下边
    x = x0
    while x < x1:
        xe = min(x1, x + dash)
        draw.line([(x, y0), (xe, y0)], fill=color, width=width)
        draw.line([(x, y1), (xe, y1)], fill=color, width=width)
        x += dash + gap
    # 左右边
    y = y0
    while y < y1:
        ye = min(y1, y + dash)
        draw.line([(x0, y), (x0, ye)], fill=color, width=width)
        draw.line([(x1, y), (x1, ye)], fill=color, width=width)
        y += dash + gap


def _draw_legend_bar(
    canvas: Image.Image,
    coloring_mode: str,
    electrostatics_info: Optional[Dict],
    bg_dark: bool,
    bar_rect: Tuple[int, int, int, int],
):
    """在底部留白区绘制专业色标条（APBS/Vacuum、AlphaFold pLDDT、YRB）。"""
    draw = ImageDraw.Draw(canvas)
    x0, y0, x1, y1 = bar_rect
    fg = (240, 244, 248, 255) if bg_dark else (35, 39, 46, 255)
    f_lbl = _load_font(max(16, int((y1 - y0) * 0.28)), bold=False)
    f_b = _load_font(max(16, int((y1 - y0) * 0.30)), bold=True)
    cy = (y0 + y1) // 2

    if coloring_mode == "apbs":
        bar_w = min(460, int((x1 - x0) * 0.42))
        bar_h = max(14, int((y1 - y0) * 0.28))
        bx0 = (x0 + x1 - bar_w) // 2
        by0 = cy - bar_h // 2 - 4
        for i in range(bar_w):
            t = i / max(1, bar_w - 1)
            if t < 0.5:
                u = t * 2.0
                r = int(217 + (247 - 217) * u)
                g = int(46 + (247 - 46) * u)
                b = int(46 + (247 - 46) * u)
            else:
                u = (t - 0.5) * 2.0
                r = int(247 + (38 - 247) * u)
                g = int(247 + (97 - 247) * u)
                b = int(247 + (209 - 247) * u)
            draw.line([(bx0 + i, by0), (bx0 + i, by0 + bar_h)], fill=(r, g, b, 255))
        draw.rectangle([bx0, by0, bx0 + bar_w, by0 + bar_h], outline=fg, width=2)
        method = (electrostatics_info or {}).get("method", "apbs")
        if method == "apbs":
            lbl_left, lbl_right, lbl_title = "-5 kT/e", "+5 kT/e", "APBS Electrostatic Potential"
        elif method == "coulomb_pqr_fallback":
            lbl_left, lbl_right, lbl_title = "-6 kT/e", "+6 kT/e", "Coulombic ESP (AMBER PQR Fallback)"
        else:
            lbl_left, lbl_right, lbl_title = "Neg (−)", "Pos (+)", "Charge-Residue Fallback"
        draw.text((bx0, by0 + bar_h + 4), lbl_left, fill=fg, font=f_lbl)
        draw.text((bx0 + bar_w - 64, by0 + bar_h + 4), lbl_right, fill=fg, font=f_lbl)
        draw.text((bx0 + bar_w // 2 - 140, by0 - bar_h - 6), lbl_title, fill=fg, font=f_b)

    elif coloring_mode == "plddt":
        items = [
            ("#0053D6", "Very high (>90)"),
            ("#65CBF3", "Confident (70–90)"),
            ("#FFDB13", "Low (50–70)"),
            ("#FF7D45", "Very low (<50)"),
        ]
        total_w = min(x1 - x0 - 40, 880)
        step = total_w // len(items)
        sx = (x0 + x1 - total_w) // 2
        for idx, (hx, txt) in enumerate(items):
            px = sx + idx * step
            draw.rectangle([px, cy - 9, px + 22, cy + 9], fill=_hex_to_rgba(hx), outline=fg, width=1)
            draw.text((px + 30, cy - 11), txt, fill=fg, font=f_lbl)

    elif coloring_mode == "yrb":
        items = [
            ("#F2E500", "Hydrophobic (C)"),
            ("#D9362F", "Negative (D/E)"),
            ("#2B6CB0", "Positive (K/R)"),
            ("#F4F4F4", "Polar / Backbone"),
        ]
        total_w = min(x1 - x0 - 40, 880)
        step = total_w // len(items)
        sx = (x0 + x1 - total_w) // 2
        for idx, (hx, txt) in enumerate(items):
            px = sx + idx * step
            draw.rectangle([px, cy - 9, px + 22, cy + 9], fill=_hex_to_rgba(hx), outline=fg, width=1)
            draw.text((px + 30, cy - 11), txt, fill=fg, font=f_lbl)

    elif coloring_mode == "hydrophobicity":
        bar_w = min(460, int((x1 - x0) * 0.42))
        bar_h = max(14, int((y1 - y0) * 0.28))
        bx0 = (x0 + x1 - bar_w) // 2
        by0 = cy - bar_h // 2 - 4
        for i in range(bar_w):
            t = i / max(1, bar_w - 1)
            if t < 0.5:
                u = t * 2.0
                r = int(43 + (245 - 43) * u)
                g = int(123 + (245 - 123) * u)
                b = int(186 + (247 - 186) * u)
            else:
                u = (t - 0.5) * 2.0
                r = int(245 + (230 - 245) * u)
                g = int(245 + (126 - 245) * u)
                b = int(247 + (34 - 247) * u)
            draw.line([(bx0 + i, by0), (bx0 + i, by0 + bar_h)], fill=(r, g, b, 255))
        draw.rectangle([bx0, by0, bx0 + bar_w, by0 + bar_h], outline=fg, width=2)
        draw.text((bx0, by0 + bar_h + 4), "Hydrophilic", fill=fg, font=f_lbl)
        draw.text((bx0 + bar_w - 86, by0 + bar_h + 4), "Hydrophobic", fill=fg, font=f_lbl)
        draw.text((bx0 + bar_w // 2 - 120, by0 - bar_h - 6), "Eisenberg Hydrophobicity Scale", fill=fg, font=f_b)

    elif coloring_mode in ("putty_bfactor", "pastel_rainbow"):
        bar_w = min(420, int((x1 - x0) * 0.40))
        bar_h = max(14, int((y1 - y0) * 0.28))
        bx0 = (x0 + x1 - bar_w) // 2
        by0 = cy - bar_h // 2 - 4
        stops = (
            [(43, 91, 132), (77, 187, 213), (240, 210, 100), (217, 83, 79)]
            if coloring_mode == "putty_bfactor"
            else [(79, 109, 154), (108, 166, 193), (142, 197, 165), (233, 212, 138), (224, 122, 95)]
        )
        nseg = len(stops) - 1
        for i in range(bar_w):
            t = i / max(1, bar_w - 1) * nseg
            k = min(nseg - 1, int(t))
            u = t - k
            r = int(stops[k][0] + (stops[k + 1][0] - stops[k][0]) * u)
            g = int(stops[k][1] + (stops[k + 1][1] - stops[k][1]) * u)
            b = int(stops[k][2] + (stops[k + 1][2] - stops[k][2]) * u)
            draw.line([(bx0 + i, by0), (bx0 + i, by0 + bar_h)], fill=(r, g, b, 255))
        draw.rectangle([bx0, by0, bx0 + bar_w, by0 + bar_h], outline=fg, width=2)
        if coloring_mode == "putty_bfactor":
            draw.text((bx0, by0 + bar_h + 4), "Rigid / Low B", fill=fg, font=f_lbl)
            draw.text((bx0 + bar_w - 92, by0 + bar_h + 4), "Flex / High B", fill=fg, font=f_lbl)
        else:
            draw.text((bx0, by0 + bar_h + 4), "N-term", fill=fg, font=f_lbl)
            draw.text((bx0 + bar_w - 54, by0 + bar_h + 4), "C-term", fill=fg, font=f_lbl)


def compose_multi_panel(
    panel_paths: Dict[str, Path],
    layout_cfg: Dict,
    output_path: Path,
    bg_hex: str = "#FFFFFF",
    width_cm: Optional[float] = None,
    dpi: int = 300,
    title: Optional[str] = None,
    coloring_mode: str = "role",
    electrostatics_info: Optional[Dict] = None,
    panel_annotations: Optional[Dict[str, List[Dict]]] = None,
    label_accent_hex: Optional[str] = None,
    label_mode: str = "callout_outer",
    label_style: Optional[Dict] = None,
) -> Path:
    """将多个单视角 PyMOL PNG 拼合为符合顶刊排版的复合主图。"""
    w_cm = float(width_cm or layout_cfg.get("default_width_cm", 17.5))
    aspect = float(layout_cfg.get("aspect_ratio", 1.8))
    canvas_w = int(round(w_cm / 2.54 * dpi))
    header_h = int(canvas_w * 0.045) if title else 0
    legend_h = int(canvas_w * 0.055) if coloring_mode in ("apbs", "plddt", "yrb", "hydrophobicity", "putty_bfactor", "pastel_rainbow") else 0
    body_h = int(round(canvas_w / aspect))
    canvas_h = header_h + body_h + legend_h

    bg_rgba = _hex_to_rgba(bg_hex)
    bg_dark = _is_dark(bg_hex)
    canvas = Image.new("RGBA", (canvas_w, canvas_h), bg_rgba)
    draw = ImageDraw.Draw(canvas)

    fg_main = (242, 245, 250, 255) if bg_dark else (24, 28, 34, 255)
    fg_sub = (186, 196, 210, 255) if bg_dark else (88, 96, 108, 255)
    border_col = (60, 72, 92, 255) if bg_dark else (220, 224, 230, 255)

    # 顶部总标题
    if title:
        f_title = _load_font(max(22, int(canvas_w * 0.022)), bold=True)
        draw.text((int(canvas_w * 0.02), int(header_h * 0.25)), title, fill=fg_main, font=f_title)

    # 各个面板槽位
    f_lbl = _load_font(max(24, int(canvas_w * 0.026)), bold=True)
    f_sub = _load_font(max(16, int(canvas_w * 0.015)), bold=False)
    margin = int(canvas_w * 0.012)
    inner_w = canvas_w - margin * 2
    inner_h = body_h - margin * 2
    placed_rects: Dict[str, Tuple[int, int, int, int]] = {}

    for slot in layout_cfg.get("slots", []):
        sid = slot["id"]
        if sid not in panel_paths or not Path(panel_paths[sid]).exists():
            continue
        sx0 = margin + int(slot["x"] * inner_w)
        sy0 = header_h + margin + int(slot["y"] * inner_h)
        sx1 = margin + int((slot["x"] + slot["w"]) * inner_w)
        sy1 = header_h + margin + int((slot["y"] + slot["h"]) * inner_h)

        # 轻微面板边框（仅多面板时绘制）
        if len(layout_cfg.get("slots", [])) > 1:
            draw.rounded_rectangle([sx0, sy0, sx1, sy1], radius=12, outline=border_col, width=2)

        top_pad = int(canvas_w * 0.032) if (slot.get("label") or slot.get("title")) else 8
        img_rect, scale, _ = _fit_paste(canvas, Path(panel_paths[sid]), (sx0, sy0 + top_pad, sx1, sy1), pad=10)
        placed_rects[sid] = img_rect

        # 在拼图后的高分辨率槽位上直接绘制锐利无遮挡外环引线标签（绝不二次缩放发糊！）
        if panel_annotations and panel_annotations.get(sid):
            ix0, iy0, _, _ = img_rect
            mapped_anchors = [
                {
                    "text": a["text"],
                    "px": ix0 + float(a["px"]) * scale,
                    "py": iy0 + float(a["py"]) * scale,
                    "score": a.get("score", 0),
                }
                for a in panel_annotations[sid]
            ]
            slot_w = sx1 - sx0
            callout_fs = int(max(16, min(32, round(slot_w * 0.025))))
            annotate_image_with_callouts(
                canvas,
                anchors=mapped_anchors,
                bg_hex=bg_hex,
                rect=(sx0 + 4, sy0 + top_pad, sx1 - 4, sy1 - 4),
                font_size=callout_fs,
                accent_hex=label_accent_hex,
                mode=label_mode,
                label_style=label_style,
            )

        lbl = slot.get("label", "")
        stitle = slot.get("title", "")
        if lbl:
            draw.text((sx0 + 16, sy0 + 8), lbl, fill=fg_main, font=f_lbl)
        if stitle:
            off_x = 16 + (int(canvas_w * 0.024) if lbl else 0)
            draw.text((sx0 + off_x, sy0 + 14), stitle, fill=fg_sub, font=f_sub)

    # 若启用 Global -> Inset 虚线框标记（在 overview 中心偏向焦点区域绘制精致引导框）
    if layout_cfg.get("draw_inset_box") and "overview" in placed_rects:
        ox0, oy0, ox1, oy1 = placed_rects["overview"]
        bw, bh = ox1 - ox0, oy1 - oy0
        box = (
            ox0 + int(bw * 0.30),
            oy0 + int(bh * 0.25),
            ox0 + int(bw * 0.70),
            oy0 + int(bh * 0.65),
        )
        accent = (0, 229, 255, 220) if bg_dark else (224, 92, 62, 220)
        _draw_dashed_rect(draw, box, accent, width=max(2, canvas_w // 600), dash=12, gap=8)

    # 底部色标图例
    if legend_h > 0:
        _draw_legend_bar(
            canvas,
            coloring_mode=coloring_mode,
            electrostatics_info=electrostatics_info,
            bg_dark=bg_dark,
            bar_rect=(margin, header_h + body_h, canvas_w - margin, canvas_h),
        )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if bg_hex.lower() == "transparent":
        canvas.save(str(output_path), dpi=(dpi, dpi))
    else:
        canvas.convert("RGB").save(str(output_path), dpi=(dpi, dpi))
    return output_path
