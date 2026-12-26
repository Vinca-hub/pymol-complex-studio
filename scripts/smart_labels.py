# -*- coding: utf-8 -*-
"""
2D 精确投影 + 外环引线式（callout_outer）零遮挡残基标注引擎：
1. 根据实测校验过的 PyMOL get_view() 矩阵（正交/透视误差 <= 1.5 px），
   将候选关键残基 CA 3D 坐标精确投影到 2D 像素坐标 (px, py)；
2. 提取分子前景掩码（支持纯色背景与透明背景），自动沿左右外环留白区分布，
   按 Y 坐标单调排序避免引导线交叉，并做纵向最小间距松弛防重叠；
3. 若遇到满屏特写（外环留白不足），自动为标签加半透明柔光底衬胶囊并避让核心区；
4. 采用 2x 超采样绘制折线引导线（elbow leader）与描边圆点锚点，锐利无锯齿。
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
    """
    将 3D 世界坐标精确投影为 PyMOL ray(width, height) 图像像素坐标 (px, py)。
    经本地 PyMOL 3.0.3 实测验证：
      - view[17] > 0 为 orthoscopic=1（正交），深度统一取 -t[2]
      - view[17] < 0 为 orthoscopic=0（透视），深度逐点取 -pc[2]
      - 旋转矩阵需转置：pc = R.T @ (p - origin) + t
    """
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


def _hex_to_rgb(hex_str: str) -> Tuple[int, int, int]:
    if not hex_str or hex_str.lower() == "transparent":
        return (255, 255, 255)
    h = hex_str.lstrip("#")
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
    """保证同列标签垂直单调不重叠且不超出画布边界（原地修改 item['box_y']）。"""
    if not items:
        return
    items.sort(key=lambda d: d["ay"])
    for it in items:
        it["cy"] = max(y_min + it["bh"] / 2, min(y_max - it["bh"] / 2, it["ay"]))

    # 多轮双向松弛
    for _ in range(12):
        # 向下推开
        for i in range(1, len(items)):
            prev, curr = items[i - 1], items[i]
            need = (prev["cy"] + prev["bh"] / 2) + min_gap + curr["bh"] / 2
            if curr["cy"] < need:
                shift = need - curr["cy"]
                curr["cy"] += shift * 0.65
                prev["cy"] -= shift * 0.35
        # 边界钳位（从上往回压）
        if items[0]["cy"] - items[0]["bh"] / 2 < y_min:
            items[0]["cy"] = y_min + items[0]["bh"] / 2
        for i in range(1, len(items)):
            prev, curr = items[i - 1], items[i]
            need = (prev["cy"] + prev["bh"] / 2) + min_gap + curr["bh"] / 2
            if curr["cy"] < need:
                curr["cy"] = need
        # 底部钳位并反向推回
        if items[-1]["cy"] + items[-1]["bh"] / 2 > y_max:
            items[-1]["cy"] = y_max - items[-1]["bh"] / 2
        for i in range(len(items) - 2, -1, -1):
            curr, nxt = items[i], items[i + 1]
            limit = (nxt["cy"] - nxt["bh"] / 2) - min_gap - curr["bh"] / 2
            if curr["cy"] > limit:
                curr["cy"] = max(y_min + curr["bh"] / 2, limit)


def _row_outer_edges(fg_mask: np.ndarray, y0: int, y1: int, fallback_x0: int, fallback_x1: int) -> Tuple[int, int]:
    """返回指定垂直高度带 [y0, y1] 内分子的真实最左、最右前景像素 x。"""
    h, w = fg_mask.shape
    ya = max(0, min(h - 1, y0))
    yb = max(ya + 1, min(h, y1))
    band = fg_mask[ya:yb, :]
    cols = np.where(band.any(axis=0))[0]
    if cols.size == 0:
        return fallback_x0, fallback_x1
    return int(cols.min()), int(cols.max())


def _measure_pill(draw: ImageDraw.ImageDraw, text: str, font, pad_x: int, pad_y: int) -> Tuple[int, int]:
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    return tw + pad_x * 2, th + pad_y * 2


def annotate_image_with_callouts(
    canvas_rgba: Image.Image,
    anchors: List[Dict],
    bg_hex: str = "#FFFFFF",
    rect: Optional[Tuple[int, int, int, int]] = None,
    font_size: Optional[int] = None,
    accent_hex: Optional[str] = None,
) -> Image.Image:
    """
    在给定的 RGBA 图像（或其子区域 rect=(x0,y0,x1,y1)）上绘制外环引线式零遮挡残基标签。
    anchors: [{"text": "Leu54", "px": 320.5, "py": 210.2, "score": 25}, ...]
             其中 px, py 已映射到 canvas_rgba 坐标系（或 rect 内相对坐标系? 约定为 canvas_rgba 全局坐标！）
    """
    if not anchors:
        return canvas_rgba

    rx0, ry0, rx1, ry1 = rect or (0, 0, canvas_rgba.width, canvas_rgba.height)
    rw, rh = max(1, rx1 - rx0), max(1, ry1 - ry0)
    bg_rgb = _hex_to_rgb(bg_hex)
    bg_dark = _is_dark_rgb(bg_rgb)

    if font_size is None:
        font_size = int(max(15, min(38, round(rw * 0.025))))
    pad_x = max(7, int(round(font_size * 0.42)))
    pad_y = max(4, int(round(font_size * 0.24)))
    edge_margin = max(10, int(round(rw * 0.022)))
    outer_gap = max(14, int(round(rw * 0.032)))
    min_vgap = max(8, int(round(font_size * 0.48)))

    font = _load_font(font_size, bold=True)
    tmp_draw = ImageDraw.Draw(canvas_rgba)

    # 提取当前面板区域的前景掩码
    sub_im = canvas_rgba.crop((rx0, ry0, rx1, ry1))
    fg_mask = _fg_mask_from_image(sub_im, bg_hex)
    ys_all, xs_all = np.where(fg_mask)
    if xs_all.size > 0:
        fx0, fx1 = int(xs_all.min()), int(xs_all.max())
        fy0, fy1 = int(ys_all.min()), int(ys_all.max())
        mol_cx = 0.5 * (fx0 + fx1)
    else:
        fx0, fx1 = int(rw * 0.25), int(rw * 0.75)
        fy0, fy1 = int(rh * 0.2), int(rh * 0.8)
        mol_cx = 0.5 * rw

    # 构建待排布标签列表（过滤跑到子框外的点）
    items: List[Dict] = []
    for a in anchors:
        ax = float(a["px"]) - rx0
        ay = float(a["py"]) - ry0
        if not (0 <= ax <= rw and 0 <= ay <= rh):
            continue
        bw, bh = _measure_pill(tmp_draw, a["text"], font, pad_x, pad_y)
        items.append({
            "text": a["text"],
            "ax": ax,
            "ay": ay,
            "bw": bw,
            "bh": bh,
            "score": a.get("score", 0),
        })

    if not items:
        return canvas_rgba

    # 左右分栏：按相对分子水平中心分左右，并平衡防止全堆一侧
    left_col: List[Dict] = []
    right_col: List[Dict] = []
    for it in items:
        if it["ax"] < mol_cx:
            left_col.append(it)
        else:
            right_col.append(it)

    if len(items) >= 2:
        if len(left_col) == 0:
            right_col.sort(key=lambda d: d["ax"])
            left_col.append(right_col.pop(0))
        elif len(right_col) == 0:
            left_col.sort(key=lambda d: d["ax"], reverse=True)
            right_col.append(left_col.pop(0))

    # 纵向松弛防重叠（同列按 ay 排序，引导线绝不交叉）
    y_min = edge_margin
    y_max = rh - edge_margin
    _relax_column_y(left_col, min_vgap, y_min, y_max)
    _relax_column_y(right_col, min_vgap, y_min, y_max)

    # 判断外环是否有充足空白（按全图最小/最大留白与标签宽比较）
    left_space = fx0 - edge_margin
    right_space = (rw - fx1) - edge_margin
    max_lw = max((it["bw"] for it in left_col), default=0)
    max_rw = max((it["bw"] for it in right_col), default=0)
    use_column_align = (left_space >= max_lw + 10) and (right_space >= max_rw + 10)

    # 为每个标签计算精确外环矩形框 (bx0, by0, bx1, by1) 和引线折点
    for side, col in (("left", left_col), ("right", right_col)):
        for it in col:
            cy = it["cy"]
            by0 = cy - it["bh"] / 2
            by1 = cy + it["bh"] / 2
            # 读取该高度带上的分子真实外缘，使标签紧跟轮廓形成优美外环！
            row_l, row_r = _row_outer_edges(fg_mask, int(by0 - 4), int(by1 + 4), fx0, fx1)
            if side == "left":
                if use_column_align:
                    # 留白充足：右对齐到统一外列，如 Nature 精修图般工整！
                    target_right = max(edge_margin + it["bw"], min(row_l - outer_gap, fx0 - outer_gap * 0.55))
                    bx1 = min(target_right, fx0 - 8)
                    bx0 = bx1 - it["bw"]
                    if bx0 < edge_margin:
                        bx0 = edge_margin
                        bx1 = bx0 + it["bw"]
                else:
                    # 满屏特写：紧贴左边安全留白，绝不乱飘到中间压配体
                    bx0 = edge_margin
                    bx1 = bx0 + it["bw"]
            else:
                if use_column_align:
                    target_left = min(rw - edge_margin - it["bw"], max(row_r + outer_gap, fx1 + outer_gap * 0.55))
                    bx0 = max(target_left, fx1 + 8)
                    bx1 = bx0 + it["bw"]
                    if bx1 > rw - edge_margin:
                        bx1 = rw - edge_margin
                        bx0 = bx1 - it["bw"]
                else:
                    bx1 = rw - edge_margin
                    bx0 = bx1 - it["bw"]
            it["side"] = side
            it["box"] = (bx0, by0, bx1, by1)

    # 2x 超采样绘制优雅折线引导线、小圆点锚点与柔光胶囊底衬
    ss = 2
    ov = Image.new("RGBA", (rw * ss, rh * ss), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    line_rgb = _hex_to_rgb(accent_hex) if accent_hex else ((0, 229, 255) if bg_dark else (52, 60, 72))
    line_col = (*line_rgb, 215)
    halo_col = (10, 14, 22, 230) if bg_dark else (255, 255, 255, 240)
    pill_fill = (14, 20, 32, 215) if bg_dark else (255, 255, 255, 232)
    pill_outline = (*line_rgb, 145) if bg_dark else (188, 196, 206, 220)
    text_col = (244, 247, 252, 255) if bg_dark else (22, 26, 32, 255)

    line_w = max(2, int(round(font_size * 0.085 * ss)))
    halo_w = line_w + 2 * ss
    dot_r = max(4, int(round(font_size * 0.17 * ss)))
    arm_len = max(12, int(round(font_size * 0.65))) * ss

    all_placed = left_col + right_col

    # 先画全部引线和锚点圆点（确保胶囊和文字压在引线上面，更干净）
    for it in all_placed:
        bx0, by0, bx1, by1 = it["box"]
        ax, ay = it["ax"] * ss, it["ay"] * ss
        cy = (by0 + by1) * 0.5 * ss
        if it["side"] == "left":
            end_x = bx1 * ss
            elbow_x = min(ax - 2 * ss, end_x + arm_len)
            if elbow_x < end_x:
                elbow_x = end_x
        else:
            end_x = bx0 * ss
            elbow_x = max(ax + 2 * ss, end_x - arm_len)
            if elbow_x > end_x:
                elbow_x = end_x

        pts = [(ax, ay), (elbow_x, cy), (end_x, cy)]
        # 外晕描边（穿越深浅蛋白面时始终清晰！）
        od.line(pts, fill=halo_col, width=halo_w, joint="curve")
        od.line(pts, fill=line_col, width=line_w, joint="curve")
        # 锚点小圆点（白圈 + 实心芯）
        od.ellipse([ax - dot_r - ss, ay - dot_r - ss, ax + dot_r + ss, ay + dot_r + ss], fill=halo_col)
        od.ellipse([ax - dot_r, ay - dot_r, ax + dot_r, ay + dot_r], fill=line_col)

    # 缩放回 1x 合成引线层
    ov_1x = ov.resize((rw, rh), Image.LANCZOS)
    canvas_rgba.alpha_composite(ov_1x, (rx0, ry0))

    # 再在 1x 上直接画超锐利圆角胶囊和字体（避免字体二次缩放发糊！）
    cdraw = ImageDraw.Draw(canvas_rgba)
    radius = max(5, int(round(font_size * 0.30)))
    for it in all_placed:
        bx0, by0, bx1, by1 = it["box"]
        gx0, gy0, gx1, gy1 = rx0 + bx0, ry0 + by0, rx0 + bx1, ry0 + by1
        cdraw.rounded_rectangle([gx0, gy0, gx1, gy1], radius=radius, fill=pill_fill, outline=pill_outline, width=1)
        bb = cdraw.textbbox((0, 0), it["text"], font=font)
        tx = gx0 + (gx1 - gx0 - (bb[2] - bb[0])) / 2 - bb[0]
        ty = gy0 + (gy1 - gy0 - (bb[3] - bb[1])) / 2 - bb[1]
        cdraw.text((tx, ty), it["text"], fill=text_col, font=font)

    return canvas_rgba
