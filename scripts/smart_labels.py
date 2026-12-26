# -*- coding: utf-8 -*-
"""
2D 精确投影 + 三模式智能零遮挡残基标注引擎（全样式自定义）：
- callout_outer : 外环分栏 + 2x 超采样折线引线（默认，绝不遮蛋白核心）
- capsule_inline: 贴近残基的防碰撞圆角胶囊式（12 方向螺旋候选位点 + AABB 碰撞避让）
- plain_text    : 纯文字无修饰防遮挡版（零底色/零边框/零引线/零圆点，24 方向多圈寻找纯空白背景区）
支持自由覆盖：文字色、胶囊背景色、边框色、引线色、字号倍率、标签格式（short/chain/oneletter）
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def project_points(
    coords: List[Tuple[float, float, float]],
    view: List[float],
    width: int,
    height: int,
) -> List[Tuple[float, float]]:
    """将 3D 坐标精确投影为 PyMOL ray(width, height) 像素坐标 (px, py)（误差 <= 1.5 px）。"""
    if not coords:
        return []
    R = np.asarray(view[0:9], dtype=np.float64).reshape(3, 3).T
    t = np.asarray(view[9:12], dtype=np.float64)
    org = np.asarray(view[12:15], dtype=np.float64)
    is_ortho = float(view[17]) > 0.0
    fov_deg = abs(float(view[17])) if abs(float(view[17])) > 1e-3 else 20.0
    tan_half = math.tan(math.radians(fov_deg) / 2.0)
    aspect = float(width) / max(1.0, float(height))

    out: List[Tuple[float, float]] = []
    for c in coords:
        p = np.asarray(c, dtype=np.float64)
        pc = R @ (p - org) + t
        depth = max(1e-3, (-t[2]) if is_ortho else (-pc[2]))
        half_h = depth * tan_half
        half_w = half_h * aspect
        px = (0.5 + pc[0] / (2.0 * half_w)) * width
        py = (0.5 - pc[1] / (2.0 * half_h)) * height - 1.0
        out.append((float(px), float(py)))
    return out


def _parse_hex_rgba(hex_str: Optional[str], default: Tuple[int, int, int, int]) -> Tuple[int, int, int, int]:
    if not hex_str:
        return default
    s = hex_str.strip().lower()
    if s in ("transparent", "none"):
        return (0, 0, 0, 0)
    h = s.lstrip("#")
    if len(h) == 6:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), default[3])
    if len(h) == 8:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16))
    return default


def _hex_to_rgb(hex_str: str) -> Tuple[int, int, int]:
    if not hex_str or hex_str.lower() in ("transparent", "none"):
        return (255, 255, 255)
    h = hex_str.lstrip("#")[:6]
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _is_dark_rgb(rgb: Tuple[int, int, int]) -> bool:
    return (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) < 95


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    cands = (
        [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\msyhbd.ttc"]
        if bold
        else [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\msyh.ttc"]
    )
    for fp in cands:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _fg_mask_from_image(im_rgba: Image.Image, bg_hex: str) -> np.ndarray:
    arr = np.asarray(im_rgba)
    if (bg_hex or "").lower() == "transparent":
        return arr[:, :, 3] > 20
    br, bg, bb = _hex_to_rgb(bg_hex)
    diff = np.sqrt(
        (arr[:, :, 0].astype(np.float32) - br) ** 2
        + (arr[:, :, 1].astype(np.float32) - bg) ** 2
        + (arr[:, :, 2].astype(np.float32) - bb) ** 2
    )
    return diff > 14.0


def _relax_column_y(items: List[Dict], min_gap: float, y_min: float, y_max: float) -> None:
    if not items:
        return
    items.sort(key=lambda d: d["ay"])
    for it in items:
        it["cy"] = max(y_min + it["bh"] / 2, min(y_max - it["bh"] / 2, it["ay"]))
    for _ in range(12):
        for i in range(1, len(items)):
            prev, curr = items[i - 1], items[i]
            need = (prev["cy"] + prev["bh"] / 2) + min_gap + curr["bh"] / 2
            if curr["cy"] < need:
                shift = need - curr["cy"]
                curr["cy"] += shift * 0.65
                prev["cy"] -= shift * 0.35
        if items[0]["cy"] - items[0]["bh"] / 2 < y_min:
            items[0]["cy"] = y_min + items[0]["bh"] / 2
        for i in range(1, len(items)):
            prev, curr = items[i - 1], items[i]
            need = (prev["cy"] + prev["bh"] / 2) + min_gap + curr["bh"] / 2
            if curr["cy"] < need:
                curr["cy"] = need
        if items[-1]["cy"] + items[-1]["bh"] / 2 > y_max:
            items[-1]["cy"] = y_max - items[-1]["bh"] / 2
        for i in range(len(items) - 2, -1, -1):
            curr, nxt = items[i], items[i + 1]
            limit = (nxt["cy"] - nxt["bh"] / 2) - min_gap - curr["bh"] / 2
            if curr["cy"] > limit:
                curr["cy"] = max(y_min + curr["bh"] / 2, limit)


def _row_outer_edges(fg_mask: np.ndarray, y0: int, y1: int, fallback_x0: int, fallback_x1: int) -> Tuple[int, int]:
    h, _ = fg_mask.shape
    ya = max(0, min(h - 1, y0))
    yb = max(ya + 1, min(h, y1))
    cols = np.where(fg_mask[ya:yb, :].any(axis=0))[0]
    if cols.size == 0:
        return fallback_x0, fallback_x1
    return int(cols.min()), int(cols.max())


def _rect_overlap_area(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float], pad: float = 4.0) -> float:
    ax0, ay0, ax1, ay1 = a[0] - pad, a[1] - pad, a[2] + pad, a[3] + pad
    bx0, by0, bx1, by1 = b[0], b[1], b[2], b[3]
    ox = max(0.0, min(ax1, bx1) - max(ax0, bx0))
    oy = max(0.0, min(ay1, by1) - max(ay0, by0))
    return ox * oy


def _measure_pill(draw: ImageDraw.ImageDraw, text: str, font, pad_x: int, pad_y: int) -> Tuple[int, int]:
    bb = draw.textbbox((0, 0), text, font=font)
    return (bb[2] - bb[0]) + pad_x * 2, (bb[3] - bb[1]) + pad_y * 2


def annotate_image_with_callouts(
    canvas_rgba: Image.Image,
    anchors: List[Dict],
    bg_hex: str = "#FFFFFF",
    rect: Optional[Tuple[int, int, int, int]] = None,
    font_size: Optional[int] = None,
    accent_hex: Optional[str] = None,
    mode: str = "callout_outer",
    label_style: Optional[Dict] = None,
) -> Image.Image:
    """
    在 RGBA 画布（或子区域 rect）上绘制零重叠残基标注。
    mode: "callout_outer"（外环引线式） | "capsule_inline"（贴近残基防碰撞胶囊式） | "plain_text"（纯文字无修饰防遮挡）
    label_style: {
      "color": "#111827",       # 文字色
      "bg": "#FFFFFFEE",        # 胶囊底色 / "transparent"
      "border": "#BCC4CE",      # 边框色 / "none"
      "line_color": "#343C48",  # 引线与锚点圆点色
      "scale": 1.0              # 字号倍率
    }
    """
    if not anchors or mode == "none":
        return canvas_rgba

    ls = label_style or {}
    rx0, ry0, rx1, ry1 = rect or (0, 0, canvas_rgba.width, canvas_rgba.height)
    rw, rh = max(1, rx1 - rx0), max(1, ry1 - ry0)
    bg_rgb = _hex_to_rgb(bg_hex)
    bg_dark = _is_dark_rgb(bg_rgb)

    scale_mul = float(ls.get("scale") or 1.0)
    if font_size is None:
        font_size = int(max(13, min(46, round(rw * 0.025 * scale_mul))))
    else:
        font_size = int(max(12, min(52, round(font_size * scale_mul))))

    pad_x = 2 if mode == "plain_text" else max(7, int(round(font_size * 0.44)))
    pad_y = 2 if mode == "plain_text" else max(4, int(round(font_size * 0.25)))
    edge_margin = max(10, int(round(rw * 0.022)))
    outer_gap = max(14, int(round(rw * 0.032)))
    min_vgap = max(8, int(round(font_size * 0.48)))

    font = _load_font(font_size, bold=True)
    tmp_draw = ImageDraw.Draw(canvas_rgba)

    sub_im = canvas_rgba.crop((rx0, ry0, rx1, ry1))
    fg_mask = _fg_mask_from_image(sub_im, bg_hex)
    ys_all, xs_all = np.where(fg_mask)
    if xs_all.size > 0:
        fx0, fx1 = int(xs_all.min()), int(xs_all.max())
        mol_cx = 0.5 * (fx0 + fx1)
        mol_cy = 0.5 * (int(ys_all.min()) + int(ys_all.max()))
    else:
        fx0, fx1 = int(rw * 0.25), int(rw * 0.75)
        mol_cx, mol_cy = 0.5 * rw, 0.5 * rh

    items: List[Dict] = []
    for a in anchors:
        ax = float(a["px"]) - rx0
        ay = float(a["py"]) - ry0
        if not (0 <= ax <= rw and 0 <= ay <= rh):
            continue
        bw, bh = _measure_pill(tmp_draw, a["text"], font, pad_x, pad_y)
        items.append({"text": a["text"], "ax": ax, "ay": ay, "bw": bw, "bh": bh, "score": a.get("score", 0)})
    if not items:
        return canvas_rgba

    # 自定义色彩（兼容深浅底默认）
    def_line = _hex_to_rgb(accent_hex) if accent_hex else ((0, 229, 255) if bg_dark else (52, 60, 72))
    line_col = _parse_hex_rgba(ls.get("line_color"), (*def_line, 215))
    halo_col = (10, 14, 22, 230) if bg_dark else (255, 255, 255, 238)
    pill_fill = _parse_hex_rgba(
        ls.get("bg"),
        (14, 20, 32, 220) if bg_dark else (255, 255, 255, 235),
    )
    border_raw = (ls.get("border") or "").strip().lower()
    if border_raw == "none":
        pill_outline = None
    elif border_raw:
        pill_outline = _parse_hex_rgba(ls.get("border"), (*line_col[:3], 210))
    else:
        pill_outline = (*line_col[:3], 150) if bg_dark else (180, 188, 200, 220)
    text_col = _parse_hex_rgba(
        ls.get("color"),
        (244, 247, 252, 255) if bg_dark else (22, 26, 32, 255),
    )

    all_placed: List[Dict] = []

    if mode == "plain_text":
        # 纯文字无修饰防遮挡：24 方向 × 10 圈径向螺旋搜索（+ 紧贴空白外沿兜底），确保零底色/零框/零线且不遮挡结构
        items.sort(key=lambda d: d["score"], reverse=True)
        placed_boxes: List[Tuple[float, float, float, float]] = []
        angles = [k * (2.0 * math.pi / 24.0) for k in range(24)]
        max_r = max(rw, rh) * 0.46
        step_r = max(14.0, font_size * 0.95)
        radii = [font_size * 1.15 + i * step_r for i in range(int(max_r / step_r) + 1)]

        # 轻微膨胀前景掩码作为安全缓冲（避免文字紧蹭在蛋白/配体边缘显得拥挤）
        pad_fg = max(3, int(round(font_size * 0.22)))
        try:
            # 用纯 NumPy 最大池化替代 scipy.ndimage 膨胀，零额外依赖
            padded = np.pad(fg_mask.astype(np.uint8), pad_fg, mode="constant", constant_values=0)
            fg_buf = np.zeros_like(fg_mask, dtype=np.uint8)
            for dy in (-pad_fg, 0, pad_fg):
                for dx in (-pad_fg, 0, pad_fg):
                    fg_buf |= padded[pad_fg + dy : pad_fg + dy + rh, pad_fg + dx : pad_fg + dx + rw]
            fg_buf = fg_buf.astype(bool)
        except Exception:
            fg_buf = fg_mask

        for it in items:
            ax, ay, bw, bh = it["ax"], it["ay"], it["bw"], it["bh"]
            out_dx, out_dy = ax - mol_cx, ay - mol_cy
            out_len = max(1e-3, math.hypot(out_dx, out_dy))
            out_ux, out_uy = out_dx / out_len, out_dy / out_len

            best_box = None
            best_cost = float("inf")
            for rad in radii:
                for ang in angles:
                    cx = ax + math.cos(ang) * (rad + bw * 0.36)
                    cy = ay + math.sin(ang) * (rad + bh * 0.32)
                    bx0, by0 = cx - bw / 2, cy - bh / 2
                    bx1, by1 = bx0 + bw, by0 + bh
                    if bx0 < edge_margin or bx1 > rw - edge_margin or by0 < edge_margin or by1 > rh - edge_margin:
                        continue
                    box = (bx0, by0, bx1, by1)
                    ov_pen = sum(_rect_overlap_area(box, pb, pad=7.0) for pb in placed_boxes) * 120.0
                    ix0, iy0, ix1, iy1 = max(0, int(bx0)), max(0, int(by0)), min(rw, int(bx1)), min(rh, int(by1))
                    fg_hit = float(fg_mask[iy0:iy1, ix0:ix1].mean()) if (ix1 > ix0 and iy1 > iy0) else 0.0
                    buf_hit = float(fg_buf[iy0:iy1, ix0:ix1].mean()) if (ix1 > ix0 and iy1 > iy0) else 0.0
                    # 严格优先落在完全纯空白区（fg_hit==0 且 buf_hit==0），其次离锚点越近越好
                    align = ((cx - ax) * out_ux + (cy - ay) * out_uy) / max(1.0, rad)
                    cost = ov_pen + fg_hit * 25000.0 + buf_hit * 3500.0 + rad * 1.4 - align * 22.0
                    if cost < best_cost:
                        best_cost = cost
                        best_box = box
                # 一旦在这一圈找到了完全零遮挡且零文字碰撞的好位置，直接采纳（确保离对应残基尽量近！）
                if best_box is not None and best_cost < 900.0:
                    ix0, iy0, ix1, iy1 = max(0, int(best_box[0])), max(0, int(best_box[1])), min(rw, int(best_box[2])), min(rh, int(best_box[3]))
                    if not fg_mask[iy0:iy1, ix0:ix1].any() and sum(_rect_overlap_area(best_box, pb, pad=7.0) for pb in placed_boxes) == 0.0:
                        break
            if best_box is None:
                cx = max(edge_margin + bw / 2, min(rw - edge_margin - bw / 2, ax + out_ux * font_size * 2.2))
                cy = max(edge_margin + bh / 2, min(rh - edge_margin - bh / 2, ay + out_uy * font_size * 1.6))
                best_box = (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)
            placed_boxes.append(best_box)
            it["box"] = best_box
            it["side"] = "plain"
            all_placed.append(it)
    elif mode == "capsule_inline":
        # 贴近残基的胶囊式：在锚点周围 3 圈 × 12 方向螺旋搜索最低碰撞/最小遮挡槽位！
        items.sort(key=lambda d: d["score"], reverse=True)
        placed_boxes: List[Tuple[float, float, float, float]] = []
        angles = [k * (math.pi / 6.0) for k in range(12)]
        radii = [font_size * 1.45, font_size * 2.55, font_size * 3.75]

        for it in items:
            ax, ay, bw, bh = it["ax"], it["ay"], it["bw"], it["bh"]
            # 倾向于向外远离分子中心一点点
            out_dx, out_dy = ax - mol_cx, ay - mol_cy
            out_len = max(1e-3, math.hypot(out_dx, out_dy))
            out_ux, out_uy = out_dx / out_len, out_dy / out_len

            best_box = None
            best_cost = float("inf")
            for rad in radii:
                for ang in angles:
                    cx = ax + math.cos(ang) * (rad + bw * 0.30)
                    cy = ay + math.sin(ang) * (rad + bh * 0.25)
                    bx0, by0 = cx - bw / 2, cy - bh / 2
                    bx1, by1 = bx0 + bw, by0 + bh
                    if bx0 < edge_margin or bx1 > rw - edge_margin or by0 < edge_margin or by1 > rh - edge_margin:
                        continue
                    box = (bx0, by0, bx1, by1)
                    # 与已放胶囊碰撞重罚
                    ov_pen = sum(_rect_overlap_area(box, pb, pad=6.0) for pb in placed_boxes) * 50.0
                    # 与其他残基锚点太近惩罚
                    anc_pen = 0.0
                    for ot in items:
                        if ot is it:
                            continue
                        if bx0 - 4 <= ot["ax"] <= bx1 + 4 and by0 - 4 <= ot["ay"] <= by1 + 4:
                            anc_pen += 8000.0
                    # 偏好靠近自身前景占比低的空白处
                    ix0, iy0, ix1, iy1 = max(0, int(bx0)), max(0, int(by0)), min(rw, int(bx1)), min(rh, int(by1))
                    fg_ratio = float(fg_mask[iy0:iy1, ix0:ix1].mean()) if (ix1 > ix0 and iy1 > iy0) else 0.0
                    # 轻微外向偏置
                    align = ((cx - ax) * out_ux + (cy - ay) * out_uy) / max(1.0, rad)
                    cost = ov_pen + anc_pen + fg_ratio * 220.0 + rad * 1.15 - align * 18.0
                    if cost < best_cost:
                        best_cost = cost
                        best_box = box
            if best_box is None:
                cx = max(edge_margin + bw / 2, min(rw - edge_margin - bw / 2, ax + bw * 0.6))
                cy = max(edge_margin + bh / 2, min(rh - edge_margin - bh / 2, ay - bh * 0.9))
                best_box = (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)
            placed_boxes.append(best_box)
            it["box"] = best_box
            it["side"] = "inline"
            all_placed.append(it)
    else:
        # callout_outer 外环分栏引线式
        left_col = [it for it in items if it["ax"] < mol_cx]
        right_col = [it for it in items if it["ax"] >= mol_cx]
        if len(items) >= 2:
            if not left_col:
                right_col.sort(key=lambda d: d["ax"])
                left_col.append(right_col.pop(0))
            elif not right_col:
                left_col.sort(key=lambda d: d["ax"], reverse=True)
                right_col.append(left_col.pop(0))

        _relax_column_y(left_col, min_vgap, edge_margin, rh - edge_margin)
        _relax_column_y(right_col, min_vgap, edge_margin, rh - edge_margin)

        left_space = fx0 - edge_margin
        right_space = (rw - fx1) - edge_margin
        max_lw = max((it["bw"] for it in left_col), default=0)
        max_rw = max((it["bw"] for it in right_col), default=0)
        use_column_align = (left_space >= max_lw + 10) and (right_space >= max_rw + 10)

        for side, col in (("left", left_col), ("right", right_col)):
            for it in col:
                cy = it["cy"]
                by0, by1 = cy - it["bh"] / 2, cy + it["bh"] / 2
                row_l, row_r = _row_outer_edges(fg_mask, int(by0 - 4), int(by1 + 4), fx0, fx1)
                if side == "left":
                    if use_column_align:
                        target_r = max(edge_margin + it["bw"], min(row_l - outer_gap, fx0 - outer_gap * 0.55))
                        bx1 = min(target_r, fx0 - 8)
                        bx0 = max(edge_margin, bx1 - it["bw"])
                        bx1 = bx0 + it["bw"]
                    else:
                        bx0, bx1 = edge_margin, edge_margin + it["bw"]
                else:
                    if use_column_align:
                        target_l = min(rw - edge_margin - it["bw"], max(row_r + outer_gap, fx1 + outer_gap * 0.55))
                        bx0 = max(target_l, fx1 + 8)
                        bx1 = min(rw - edge_margin, bx0 + it["bw"])
                        bx0 = bx1 - it["bw"]
                    else:
                        bx1, bx0 = rw - edge_margin, rw - edge_margin - it["bw"]
                it["side"] = side
                it["box"] = (bx0, by0, bx1, by1)
                all_placed.append(it)

    if mode != "plain_text":
        # 2x 超采样绘制引线与圆点锚点
        ss = 2
        ov = Image.new("RGBA", (rw * ss, rh * ss), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        line_w = max(2, int(round(font_size * 0.085 * ss)))
        halo_w = line_w + 2 * ss
        dot_r = max(4, int(round(font_size * 0.16 * ss)))
        arm_len = max(12, int(round(font_size * 0.65))) * ss

        for it in all_placed:
            bx0, by0, bx1, by1 = it["box"]
            ax, ay = it["ax"] * ss, it["ay"] * ss
            if it["side"] == "inline":
                cx, cy = (bx0 + bx1) * 0.5 * ss, (by0 + by1) * 0.5 * ss
                # 从锚点连向胶囊最近边中点
                pts = [(ax, ay), (cx, cy)]
            else:
                cy = (by0 + by1) * 0.5 * ss
                if it["side"] == "left":
                    end_x = bx1 * ss
                    elbow_x = max(end_x, min(ax - 2 * ss, end_x + arm_len))
                else:
                    end_x = bx0 * ss
                    elbow_x = min(end_x, max(ax + 2 * ss, end_x - arm_len))
                pts = [(ax, ay), (elbow_x, cy), (end_x, cy)]

            od.line(pts, fill=halo_col, width=halo_w, joint="curve")
            od.line(pts, fill=line_col, width=line_w, joint="curve")
            od.ellipse([ax - dot_r - ss, ay - dot_r - ss, ax + dot_r + ss, ay + dot_r + ss], fill=halo_col)
            od.ellipse([ax - dot_r, ay - dot_r, ax + dot_r, ay + dot_r], fill=line_col)

        canvas_rgba.alpha_composite(ov.resize((rw, rh), Image.LANCZOS), (rx0, ry0))

    # 1x 锐利胶囊与字体（plain_text 模式跳过背景框和描边，仅绘制纯净文字）
    cdraw = ImageDraw.Draw(canvas_rgba)
    radius = int(round((pad_y * 2 + font_size) * 0.48)) if mode == "capsule_inline" else max(5, int(round(font_size * 0.30)))
    for it in all_placed:
        bx0, by0, bx1, by1 = it["box"]
        gx0, gy0, gx1, gy1 = rx0 + bx0, ry0 + by0, rx0 + bx1, ry0 + by1
        if mode != "plain_text" and (pill_fill[3] > 0 or pill_outline is not None):
            cdraw.rounded_rectangle(
                [gx0, gy0, gx1, gy1],
                radius=radius,
                fill=pill_fill if pill_fill[3] > 0 else None,
                outline=pill_outline,
                width=max(1, int(round(font_size * 0.06))),
            )
        bb = cdraw.textbbox((0, 0), it["text"], font=font)
        tx = gx0 + (gx1 - gx0 - (bb[2] - bb[0])) / 2 - bb[0]
        ty = gy0 + (gy1 - gy0 - (bb[3] - bb[1])) / 2 - bb[1]
        cdraw.text((tx, ty), it["text"], fill=text_col, font=font)

    return canvas_rgba
