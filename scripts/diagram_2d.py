# -*- coding: utf-8 -*-
"""
顶刊多风格 2D 相互作用图引擎（零外部 RDKit / Matplotlib 依赖！）：
双输出：无损可编辑矢量 .svg + 2x 超采样抗锯齿高清 .png
覆盖全部 4 类复合物：
  - ligand（蛋白-小分子）：类 LigPlot+ / Maestro 2D 展开图
      PCA 最大方差展开 + 轻量力导向去重叠 + 环键/元素标注 + 外环彩色残基圆角胶囊 + 氢键距离/盐桥/π-π/疏水弧
  - peptide / ppi / antibody：类 PDBsum / DimPlot 左右对向二分交互网络图
      左列受体/CDR 残基 ↔ 三次贝塞尔分类彩色连线 ↔ 右列多肽/伴侣/抗原残基
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import html
import json
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HYDROPHOBIC_AA = {"ALA", "VAL", "LEU", "ILE", "MET", "PRO", "GLY", "CYS"}
AROMATIC_AA = {"PHE", "TYR", "TRP", "HIS"}
ACIDIC_AA = {"ASP", "GLU"}
BASIC_AA = {"LYS", "ARG"}
AROMATIC_RING_ATOMS = {
    "PHE": ["CG", "CD1", "CD2", "CE1", "CE2", "CZ"],
    "TYR": ["CG", "CD1", "CD2", "CE1", "CE2", "CZ"],
    "TRP": ["CD2", "CE2", "CE3", "CZ2", "CZ3", "CH2"],
    "HIS": ["CG", "ND1", "CD2", "CE1", "NE2"],
}
ONE_LETTER = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C", "GLN": "Q", "GLU": "E",
    "GLY": "G", "HIS": "H", "ILE": "I", "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F",
    "PRO": "P", "SER": "S", "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V",
}
ELEM_COLORS_LIGHT = {"N": "#1D4ED8", "O": "#DC2626", "S": "#CA8A04", "P": "#EA580C", "F": "#15803D", "CL": "#15803D", "BR": "#991B1B", "I": "#6D28D9"}
ELEM_COLORS_DARK = {"N": "#60A5FA", "O": "#F87171", "S": "#FACC15", "P": "#FB923C", "F": "#4ADE80", "CL": "#4ADE80", "BR": "#F87171", "I": "#C084FC"}


def _hex_rgb(hx: str) -> Tuple[int, int, int]:
    h = hx.lstrip("#")[:6]
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _is_dark(hx: str) -> bool:
    r, g, b = _hex_rgb(hx)
    return (0.299 * r + 0.587 * g + 0.114 * b) < 95


def _fmt_res(resn: str, resi: str, chain: str = "", fmt: str = "short") -> str:
    rn = resn.upper()
    if fmt == "oneletter":
        base = f"{ONE_LETTER.get(rn, rn[:1])}{resi}"
    else:
        base = f"{rn.capitalize()}{resi}"
    if fmt == "chain" and chain and chain != "_":
        return f"{base}({chain})"
    return base


def _aa_colors(resn: str, st: Dict) -> Tuple[str, str]:
    rn = resn.upper()
    if rn in ACIDIC_AA:
        return st["aa_acidic"], st["aa_acidic_stroke"]
    if rn in BASIC_AA:
        return st["aa_basic"], st["aa_basic_stroke"]
    if rn in AROMATIC_AA:
        return st["aa_aromatic"], st["aa_aromatic_stroke"]
    if rn in HYDROPHOBIC_AA:
        return st["aa_hydrophobic"], st["aa_hydrophobic_stroke"]
    return st["aa_polar"], st["aa_polar_stroke"]


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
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


def _dist(a, b) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _extract_interactions_data(cmd, rec_sel: str, par_sel: str, is_ligand: bool) -> Dict:
    """精确提取跨界面残基对的氢键、盐桥、π-π 堆积与疏水接触（附最短距离 Å）。"""
    m_rec = cmd.get_model(rec_sel)
    m_par = cmd.get_model(par_sel)
    rec_atoms = [a for a in m_rec.atom if (getattr(a, "symbol", "") or "").upper() != "H"]
    par_atoms = [a for a in m_par.atom if (getattr(a, "symbol", "") or "").upper() != "H"]

    # 预筛距对方 5.6 Å 内的原子加速配对
    par_near_coords = np.array([a.coord for a in par_atoms], dtype=np.float32) if par_atoms else np.zeros((0, 3), dtype=np.float32)
    rec_near_coords = np.array([a.coord for a in rec_atoms], dtype=np.float32) if rec_atoms else np.zeros((0, 3), dtype=np.float32)
    if len(par_near_coords) == 0 or len(rec_near_coords) == 0:
        return {"edges": [], "rec_nodes": {}, "par_nodes": {}}

    rec_keep = [a for i, a in enumerate(rec_atoms) if np.min(np.sum((par_near_coords - rec_near_coords[i]) ** 2, axis=1)) <= 32.0]
    par_keep = [a for j, a in enumerate(par_atoms) if np.min(np.sum((rec_near_coords - par_near_coords[j]) ** 2, axis=1)) <= 32.0]

    edges_map: Dict[Tuple[str, str, str], Dict] = {}  # (rkey, pkey, kind) -> info
    rec_nodes: Dict[str, Dict] = {}
    par_nodes: Dict[str, Dict] = {}

    def add_edge(rk, rmeta, pk, pmeta, kind, d, ratom_idx=None, patom_idx=None):
        rec_nodes.setdefault(rk, rmeta)
        par_nodes.setdefault(pk, pmeta)
        k = (rk, pk, kind)
        if k not in edges_map or d < edges_map[k]["dist"]:
            edges_map[k] = {"rec": rk, "par": pk, "kind": kind, "dist": round(float(d), 1), "patom_coord": pmeta.get("coord")}

    acid_names = {"OD1", "OD2", "OE1", "OE2"}
    base_names = {"NZ", "NE", "NH1", "NH2"}

    for ra in rec_keep:
        rsym = (getattr(ra, "symbol", "") or "").upper()
        rkey = f"{ra.chain}:{ra.resn}:{ra.resi}"
        rmeta = {"chain": ra.chain or "_", "resn": ra.resn, "resi": str(ra.resi), "coord": tuple(ra.coord)}
        for pa in par_keep:
            d = _dist(ra.coord, pa.coord)
            if d > 4.2:
                continue
            psym = (getattr(pa, "symbol", "") or "").upper()
            pkey = "LIG" if is_ligand else f"{pa.chain}:{pa.resn}:{pa.resi}"
            pmeta = {"chain": pa.chain or "_", "resn": pa.resn, "resi": str(pa.resi), "coord": tuple(pa.coord), "atom_name": pa.name}
            # 1. 盐桥
            r_acid = ra.resn.upper() in ACIDIC_AA and ra.name in acid_names
            r_base = ra.resn.upper() in BASIC_AA and ra.name in base_names
            p_acid = (pa.resn.upper() in ACIDIC_AA and pa.name in acid_names) or (is_ligand and psym == "O")
            p_base = (pa.resn.upper() in BASIC_AA and pa.name in base_names) or (is_ligand and psym == "N")
            if d <= 4.0 and ((r_acid and p_base) or (r_base and p_acid)):
                add_edge(rkey, rmeta, pkey, pmeta, "saltbridge", d)
                continue
            # 2. 氢键
            if d <= 3.5 and rsym in ("N", "O") and psym in ("N", "O"):
                add_edge(rkey, rmeta, pkey, pmeta, "hbond", d)
                continue
            # 3. 疏水接触
            if d <= 3.9 and rsym == "C" and psym == "C":
                add_edge(rkey, rmeta, pkey, pmeta, "hydrophobic", d)

    # 4. π-π 堆积（芳香环心）
    def ring_centers(atoms, is_lig_flag=False):
        if not is_lig_flag:
            grp = {}
            for a in atoms:
                rn = a.resn.upper()
                if rn in AROMATIC_RING_ATOMS and a.name in AROMATIC_RING_ATOMS[rn]:
                    grp.setdefault(f"{a.chain}:{a.resn}:{a.resi}", []).append(a)
            out = []
            for k, al in grp.items():
                if len(al) >= 5:
                    c = tuple(np.mean([x.coord for x in al], axis=0))
                    out.append((k, {"chain": al[0].chain or "_", "resn": al[0].resn, "resi": str(al[0].resi), "coord": c}, c))
            return out
        # 小分子 5/6 元芳香环粗略检测
        cn_atoms = [a for a in atoms if (getattr(a, "symbol", "") or "").upper() in ("C", "N")]
        coords = [tuple(a.coord) for a in cn_atoms]
        n = len(coords)
        adj = [set() for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                if 1.22 <= _dist(coords[i], coords[j]) <= 1.54:
                    adj[i].add(j)
                    adj[j].add(i)
        found, rings = set(), []
        for s in range(n):
            stack = [(s, [s])]
            while stack:
                cur, path = stack.pop()
                if len(path) >= 5 and s in adj[cur]:
                    key = tuple(sorted(path))
                    if key not in found:
                        found.add(key)
                        rc = np.array([coords[k] for k in path])
                        ctr = tuple(np.mean(rc, axis=0))
                        if max(_dist(p, ctr) for p in rc) <= 1.62:
                            rings.append(("LIG", {"chain": "_", "resn": cn_atoms[0].resn, "resi": "1", "coord": ctr}, ctr))
                    if len(path) == 6:
                        continue
                if len(path) < 6:
                    for nxt in adj[cur]:
                        if nxt > s and nxt not in path:
                            stack.append((nxt, path + [nxt]))
        return rings

    rr = ring_centers(rec_keep, False)
    pr = ring_centers(par_keep, is_ligand)
    for rk, rm, rc in rr:
        for pk, pm, pc in pr:
            d = _dist(rc, pc)
            if 2.8 <= d <= 5.6:
                add_edge(rk, rm, pk, pm, "pi_stack", d)

    return {"edges": list(edges_map.values()), "rec_nodes": rec_nodes, "par_nodes": par_nodes, "lig_atoms": par_atoms if is_ligand else []}


def _layout_ligand_2d(lig_atoms: list) -> Tuple[np.ndarray, List[Tuple[int, int]]]:
    """用 PCA 最大方差投影 + 轻量斥力松弛将小分子 3D 重原子优雅展开到 2D 单位框 [-1, 1]。"""
    coords = np.array([a.coord for a in lig_atoms], dtype=np.float64)
    n = len(coords)
    # 建共价键边
    bonds: List[Tuple[int, int]] = []
    for i in range(n):
        si = (getattr(lig_atoms[i], "symbol", "") or "").upper()
        for j in range(i + 1, n):
            sj = (getattr(lig_atoms[j], "symbol", "") or "").upper()
            cutoff = 2.05 if ("S" in (si, sj) or "P" in (si, sj)) else 1.82
            if 0.9 <= _dist(coords[i], coords[j]) <= cutoff:
                bonds.append((i, j))

    # PCA 2D 初始化
    centered = coords - coords.mean(axis=0, keepdims=True)
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    pts = centered @ vt[:2].T

    # 归一化尺度后跑轻量斥力松弛避免个别原子重叠
    span = max(1e-3, float(np.max(np.abs(pts))))
    pts = pts / span
    ideal_bond = 0.24 if n > 25 else 0.30
    for _ in range(35):
        forces = np.zeros_like(pts)
        # 原子间短程排斥
        for i in range(n):
            for j in range(i + 1, n):
                diff = pts[i] - pts[j]
                d = math.hypot(diff[0], diff[1]) + 1e-4
                if d < ideal_bond * 0.85:
                    f = (ideal_bond * 0.85 - d) * 0.25
                    forces[i] += (diff / d) * f
                    forces[j] -= (diff / d) * f
        # 成键轻微弹簧拉力
        for i, j in bonds:
            diff = pts[j] - pts[i]
            d = math.hypot(diff[0], diff[1]) + 1e-4
            f = (d - ideal_bond) * 0.08
            forces[i] += (diff / d) * f
            forces[j] -= (diff / d) * f
        pts += np.clip(forces, -0.05, 0.05)

    # 再次居中归一化到 [-1, 1] 并保持长宽比
    pts -= pts.mean(axis=0, keepdims=True)
    mx = max(1e-3, float(np.max(np.abs(pts))))
    pts /= mx
    return pts, bonds


class _SvgBuilder:
    def __init__(self, w: int, h: int, bg: str):
        self.w, self.h = w, h
        self.parts: List[str] = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
            f'<rect width="{w}" height="{h}" fill="{bg}" rx="12"/>',
        ]

    def rect(self, x, y, w, h, fill="none", stroke="none", sw=1.5, rx=10):
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:.1f}"/>')

    def line(self, x1, y1, x2, y2, stroke="#111", sw=2.0, dash=""):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{sw:.1f}" stroke-linecap="round"{da}/>')

    def cubic(self, x1, y1, cx1, cy1, cx2, cy2, x2, y2, stroke="#111", sw=2.0, dash=""):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<path d="M {x1:.1f} {y1:.1f} C {cx1:.1f} {cy1:.1f}, {cx2:.1f} {cy2:.1f}, {x2:.1f} {y2:.1f}" fill="none" stroke="{stroke}" stroke-width="{sw:.1f}" stroke-linecap="round"{da}/>')

    def circle(self, cx, cy, r, fill="#fff", stroke="none", sw=1.0):
        self.parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:.1f}"/>')

    def text(self, x, y, txt, fill="#111", size=14, weight="normal", anchor="middle"):
        esc = html.escape(str(txt))
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}" font-family="Arial, Segoe UI, Microsoft YaHei, sans-serif" font-size="{size:.1f}" font-weight="{weight}" text-anchor="{anchor}" dominant-baseline="central">{esc}</text>')

    def finish(self) -> str:
        return "\n".join(self.parts + ["</svg>"])


def _cubic_pts(p0, p1, p2, p3, steps=28):
    pts = []
    for k in range(steps + 1):
        t = k / steps
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def _draw_dashed_polyline(draw: ImageDraw.ImageDraw, pts, color, width=3, dash=12, gap=8):
    acc = 0.0
    drawing = True
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg < 1e-4:
            continue
        pos = 0.0
        while pos < seg:
            rem = (dash if drawing else gap) - acc
            take = min(rem, seg - pos)
            if drawing:
                t0, t1 = pos / seg, (pos + take) / seg
                draw.line([(x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0), (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1)], fill=color, width=width)
            pos += take
            acc += take
            if acc >= (dash if drawing else gap) - 1e-5:
                acc = 0.0
                drawing = not drawing


def _draw_legend_row(svg: _SvgBuilder, draw: ImageDraw.ImageDraw, st: Dict, W: int, H: int, ss: int):
    ly = H - 34
    items = [
        ("H-bond", st["hbond_color"], "solid"),
        ("Salt bridge", st["saltbridge_color"], "thick_dash"),
        ("π–π stacking", st["pi_stack_color"], "dash"),
        ("Hydrophobic", st["hydrophobic_color"], "dot"),
    ]
    total_w = min(W - 80, 760)
    step = total_w / len(items)
    sx = (W - total_w) / 2
    f_lg = _load_font(15 * ss, bold=False)
    for idx, (lbl, col, kind) in enumerate(items):
        px = sx + idx * step
        lx1, lx2 = px, px + 34
        dash_svg = "" if kind == "solid" else ("8,4" if kind == "thick_dash" else ("5,5" if kind == "dash" else "2,5"))
        sw_svg = 3.2 if kind == "thick_dash" else 2.2
        svg.line(lx1, ly, lx2, ly, stroke=col, sw=sw_svg, dash=dash_svg)
        svg.text(lx2 + 10, ly, lbl, fill=st["subtitle_color"], size=13, anchor="start")
        rgb = (*_hex_rgb(col), 255)
        if kind == "solid":
            draw.line([(lx1 * ss, ly * ss), (lx2 * ss, ly * ss)], fill=rgb, width=int(2.4 * ss))
        else:
            dlen = (9 if kind == "thick_dash" else (6 if kind == "dash" else 3)) * ss
            glen = 5 * ss
            _draw_dashed_polyline(draw, [(lx1 * ss, ly * ss), (lx2 * ss, ly * ss)], rgb, width=int(sw_svg * ss), dash=dlen, gap=glen)
        draw.text(((lx2 + 10) * ss, (ly - 8) * ss), lbl, fill=(*_hex_rgb(st["subtitle_color"]), 255), font=f_lg)


def _render_ligand_2d(data: Dict, st: Dict, title: str, label_fmt: str, W: int, H: int, out_png: Path, out_svg: Path) -> Dict:
    ss = 2
    bg_dark = _is_dark(st["bg"])
    elem_map = ELEM_COLORS_DARK if bg_dark else ELEM_COLORS_LIGHT
    im = Image.new("RGBA", (W * ss, H * ss), (*_hex_rgb(st["bg"]), 255))
    dr = ImageDraw.Draw(im)
    svg = _SvgBuilder(W, H, st["bg"])

    # 边框与标题
    svg.rect(8, 8, W - 16, H - 16, fill="none", stroke=st["panel_border"], sw=1.5, rx=14)
    dr.rounded_rectangle([8 * ss, 8 * ss, (W - 8) * ss, (H - 8) * ss], radius=14 * ss, outline=(*_hex_rgb(st["panel_border"]), 255), width=int(1.5 * ss))
    svg.text(W / 2, 34, title, fill=st["title_color"], size=18, weight="bold")
    f_t = _load_font(19 * ss, bold=True)
    bb = dr.textbbox((0, 0), title, font=f_t)
    dr.text(((W * ss - (bb[2] - bb[0])) / 2, 22 * ss), title, fill=(*_hex_rgb(st["title_color"]), 255), font=f_t)

    lig_atoms = data["lig_atoms"]
    pts_n, bonds = _layout_ligand_2d(lig_atoms)
    cx, cy = W / 2, H / 2 - 4
    scale_x, scale_y = W * 0.25, H * 0.22
    lig_xy = [(cx + p[0] * scale_x, cy + p[1] * scale_y) for p in pts_n]

    # 按交互优先级筛选关键受体残基（最多 10 个避免环绕拥挤！）
    priority = {"saltbridge": 4, "hbond": 3, "pi_stack": 2, "hydrophobic": 1}
    rec_best: Dict[str, Dict] = {}
    for e in data["edges"]:
        rk = e["rec"]
        cur = rec_best.get(rk)
        if cur is None or priority[e["kind"]] > priority[cur["kind"]] or (priority[e["kind"]] == priority[cur["kind"]] and e["dist"] < cur["dist"]):
            rec_best[rk] = e
    ranked_rec = sorted(rec_best.values(), key=lambda e: (priority[e["kind"]], -e["dist"]), reverse=True)[:10]

    # 为每个选中残基找真正参与作用的小分子重原子作为 2D 连线锚点
    lig_coord_arr = np.array([a.coord for a in lig_atoms], dtype=np.float64)
    placed_res = []
    for e in ranked_rec:
        rm = data["rec_nodes"][e["rec"]]
        target_c = np.array(e.get("patom_coord") or rm["coord"], dtype=np.float64)
        idx_near = int(np.argmin(np.sum((lig_coord_arr - target_c) ** 2, axis=1)))
        ax, ay = lig_xy[idx_near]
        ang = math.atan2(ay - cy, ax - cx)
        placed_res.append({"key": e["rec"], "edge": e, "meta": rm, "idx_near": idx_near, "ang": ang, "ax": ax, "ay": ay})

    # 按角度均匀松弛外环位置，彻底避免胶囊碰撞
    placed_res.sort(key=lambda d: d["ang"])
    n_r = len(placed_res)
    if n_r > 0:
        min_d_ang = (2 * math.pi / max(8, n_r)) * 0.88
        for _ in range(10):
            for i in range(n_r):
                j = (i + 1) % n_r
                diff = placed_res[j]["ang"] - placed_res[i]["ang"]
                if j == 0:
                    diff += 2 * math.pi
                if diff < min_d_ang:
                    push = (min_d_ang - diff) * 0.45
                    placed_res[i]["ang"] -= push
                    placed_res[j]["ang"] += push
        rad_x, rad_y = W * 0.39, H * 0.36
        for pr in placed_res:
            pr["nx"] = cx + math.cos(pr["ang"]) * rad_x
            pr["ny"] = cy + math.sin(pr["ang"]) * rad_y

    # 1. 先画相互作用虚线 + 收集氢键/盐桥距离徽章（使用实际作用原子而非随机最近碳原子！）
    f_dist = _load_font(11 * ss, bold=True)
    placed_badges = []
    for pr in placed_res:
        e = pr["edge"]
        kind = e["kind"]
        col = st[f"{kind}_color"]
        dash_svg = "" if kind == "solid" else ("7,4" if kind == "saltbridge" else ("5,5" if kind == "pi_stack" else "2,5"))
        sw_svg = 2.6 if kind == "saltbridge" else (2.1 if kind == "hbond" else 1.8)
        svg.line(pr["ax"], pr["ay"], pr["nx"], pr["ny"], stroke=col, sw=sw_svg, dash=dash_svg)
        rgb = (*_hex_rgb(col), 255)
        dlen = (8 if kind == "saltbridge" else (6 if kind == "hbond" else 3)) * ss
        glen = 5 * ss
        _draw_dashed_polyline(dr, [(pr["ax"] * ss, pr["ay"] * ss), (pr["nx"] * ss, pr["ny"] * ss)], rgb, width=int(sw_svg * ss), dash=dlen, gap=glen)
        if kind in ("hbond", "saltbridge"):
            placed_badges.append(((pr["ax"] + pr["nx"]) / 2, (pr["ay"] + pr["ny"]) / 2, f"{e['dist']:.1f} Å", col, rgb))

    for mx, my, dt, col, rgb in placed_badges:
        svg.rect(mx - 22, my - 10, 44, 20, fill=st["badge_bg"], stroke=col, sw=1.0, rx=6)
        svg.text(mx, my, dt, fill=col, size=10.5, weight="bold")
        dr.rounded_rectangle([(mx - 22) * ss, (my - 10) * ss, (mx + 22) * ss, (my + 10) * ss], radius=6 * ss, fill=(*_hex_rgb(st["badge_bg"]), 255), outline=rgb, width=ss)
        dbb = dr.textbbox((0, 0), dt, font=f_dist)
        dr.text((mx * ss - (dbb[2] - dbb[0]) / 2, my * ss - (dbb[3] - dbb[1]) / 2 - ss), dt, fill=rgb, font=f_dist)

    # 2. 绘制小分子骨架共价键
    b_rgb = (*_hex_rgb(st["bond_color"]), 255)
    for i, j in bonds:
        x1, y1 = lig_xy[i]
        x2, y2 = lig_xy[j]
        svg.line(x1, y1, x2, y2, stroke=st["bond_color"], sw=2.6)
        dr.line([(x1 * ss, y1 * ss), (x2 * ss, y2 * ss)], fill=b_rgb, width=int(2.6 * ss))

    # 3. 绘制杂原子圆底徽标与元素字母
    f_atom = _load_font(13 * ss, bold=True)
    for i, at in enumerate(lig_atoms):
        sym = (getattr(at, "symbol", "") or "C").upper()
        if sym == "C":
            continue
        x, y = lig_xy[i]
        col = elem_map.get(sym, st["bond_color"])
        svg.circle(x, y, 10.5, fill=st["bg"], stroke="none")
        svg.text(x, y, sym.capitalize(), fill=col, size=12.5, weight="bold")
        dr.ellipse([(x - 10.5) * ss, (y - 10.5) * ss, (x + 10.5) * ss, (y + 10.5) * ss], fill=(*_hex_rgb(st["bg"]), 255))
        abb = dr.textbbox((0, 0), sym.capitalize(), font=f_atom)
        dr.text((x * ss - (abb[2] - abb[0]) / 2, y * ss - (abb[3] - abb[1]) / 2 - ss), sym.capitalize(), fill=(*_hex_rgb(col), 255), font=f_atom)

    # 4. 绘制外环彩色圆角残基胶囊（可选疏水睫毛弧 eyelash！）
    f_res = _load_font(13 * ss, bold=True)
    for pr in placed_res:
        rm = pr["meta"]
        lbl = _fmt_res(rm["resn"], rm["resi"], rm["chain"], label_fmt)
        fill_h, stroke_h = _aa_colors(rm["resn"], st)
        pw = max(72, len(lbl) * 9.5 + 22)
        ph = 30
        nx, ny = pr["nx"], pr["ny"]
        # 疏水睫毛弧（朝向配体一侧）
        if pr["edge"]["kind"] == "hydrophobic" and st.get("eyelash", True):
            base_ang = pr["ang"] + math.pi
            for k in range(-3, 4):
                a_t = base_ang + k * 0.22
                r_in = 22
                r_out = 28
                tx1, ty1 = nx + math.cos(a_t) * r_in, ny + math.sin(a_t) * r_in
                tx2, ty2 = nx + math.cos(a_t) * r_out, ny + math.sin(a_t) * r_out
                svg.line(tx1, ty1, tx2, ty2, stroke=stroke_h, sw=1.5)
                dr.line([(tx1 * ss, ty1 * ss), (tx2 * ss, ty2 * ss)], fill=(*_hex_rgb(stroke_h), 255), width=int(1.5 * ss))
        svg.rect(nx - pw / 2, ny - ph / 2, pw, ph, fill=fill_h, stroke=stroke_h, sw=1.8, rx=15)
        svg.text(nx, ny, lbl, fill=st["node_text"], size=12.5, weight="bold")
        dr.rounded_rectangle([(nx - pw / 2) * ss, (ny - ph / 2) * ss, (nx + pw / 2) * ss, (ny + ph / 2) * ss], radius=15 * ss, fill=(*_hex_rgb(fill_h), 255), outline=(*_hex_rgb(stroke_h), 255), width=int(1.8 * ss))
        rbb = dr.textbbox((0, 0), lbl, font=f_res)
        dr.text((nx * ss - (rbb[2] - rbb[0]) / 2, ny * ss - (rbb[3] - rbb[1]) / 2 - ss), lbl, fill=(*_hex_rgb(st["node_text"]), 255), font=f_res)

    _draw_legend_row(svg, dr, st, W, H, ss)
    out_svg.write_text(svg.finish(), encoding="utf-8")
    im.resize((W, H), Image.LANCZOS).convert("RGB").save(str(out_png), dpi=(300, 300))
    return {"mode": "ligand_2d", "residues": len(placed_res), "bonds": len(bonds), "edges": len(data["edges"])}


def _render_bipartite_2d(data: Dict, st: Dict, title: str, left_title: str, right_title: str, label_fmt: str, W: int, H: int, out_png: Path, out_svg: Path) -> Dict:
    ss = 2
    im = Image.new("RGBA", (W * ss, H * ss), (*_hex_rgb(st["bg"]), 255))
    dr = ImageDraw.Draw(im)
    svg = _SvgBuilder(W, H, st["bg"])

    svg.rect(8, 8, W - 16, H - 16, fill="none", stroke=st["panel_border"], sw=1.5, rx=14)
    dr.rounded_rectangle([8 * ss, 8 * ss, (W - 8) * ss, (H - 8) * ss], radius=14 * ss, outline=(*_hex_rgb(st["panel_border"]), 255), width=int(1.5 * ss))

    f_t = _load_font(19 * ss, bold=True)
    f_sub = _load_font(14 * ss, bold=True)
    f_res = _load_font(13 * ss, bold=True)
    f_dist = _load_font(10 * ss, bold=True)

    svg.text(W / 2, 34, title, fill=st["title_color"], size=18, weight="bold")
    bb = dr.textbbox((0, 0), title, font=f_t)
    dr.text(((W * ss - (bb[2] - bb[0])) / 2, 22 * ss), title, fill=(*_hex_rgb(st["title_color"]), 255), font=f_t)

    # 筛选最有信息量的 Top 接触边（优先盐桥/氢键/π-π，再补疏水）
    priority = {"saltbridge": 4, "hbond": 3, "pi_stack": 2, "hydrophobic": 1}
    rec_score: Dict[str, int] = {}
    par_score: Dict[str, int] = {}
    for e in data["edges"]:
        w = priority[e["kind"]]
        rec_score[e["rec"]] = rec_score.get(e["rec"], 0) + w
        par_score[e["par"]] = par_score.get(e["par"], 0) + w

    top_rec = [k for k, _ in sorted(rec_score.items(), key=lambda kv: kv[1], reverse=True)[:9]]
    top_par = [k for k, _ in sorted(par_score.items(), key=lambda kv: kv[1], reverse=True)[:9]]
    # 排布时按残基序号排序更易阅读
    top_rec.sort(key=lambda k: int("".join(c for c in data["rec_nodes"][k]["resi"] if c.isdigit()) or "0"))
    top_par.sort(key=lambda k: int("".join(c for c in data["par_nodes"][k]["resi"] if c.isdigit()) or "0"))

    lx, rx = W * 0.20, W * 0.80
    top_y, bot_y = 104, H - 82

    # 副标题
    svg.text(lx, 74, left_title, fill=st["subtitle_color"], size=14, weight="bold")
    svg.text(rx, 74, right_title, fill=st["subtitle_color"], size=14, weight="bold")
    for x, t in ((lx, left_title), (rx, right_title)):
        sbb = dr.textbbox((0, 0), t, font=f_sub)
        dr.text((x * ss - (sbb[2] - sbb[0]) / 2, 65 * ss), t, fill=(*_hex_rgb(st["subtitle_color"]), 255), font=f_sub)

    rec_pos = {}
    for idx, k in enumerate(top_rec):
        y = (top_y + bot_y) / 2 if len(top_rec) == 1 else top_y + (bot_y - top_y) * idx / (len(top_rec) - 1)
        rec_pos[k] = (lx, y)
    par_pos = {}
    for idx, k in enumerate(top_par):
        y = (top_y + bot_y) / 2 if len(top_par) == 1 else top_y + (bot_y - top_y) * idx / (len(top_par) - 1)
        par_pos[k] = (rx, y)

    pw, ph = 112, 34
    active_edges = [e for e in data["edges"] if e["rec"] in rec_pos and e["par"] in par_pos]
    # 同一对残基多重相互作用做轻微偏移避免完全重合
    pair_cnt: Dict[Tuple[str, str], int] = {}
    pair_idx: Dict[Tuple[str, str], int] = {}
    for e in active_edges:
        pk = (e["rec"], e["par"])
        pair_cnt[pk] = pair_cnt.get(pk, 0) + 1

    # 1. 画贝塞尔连线，并收集距离小徽章进行水平错位防重叠！
    b_badges = []
    for e_idx, e in enumerate(active_edges):
        pk = (e["rec"], e["par"])
        i = pair_idx.get(pk, 0)
        pair_idx[pk] = i + 1
        off = (i - (pair_cnt[pk] - 1) / 2) * 10
        x1, y1 = rec_pos[e["rec"]][0] + pw / 2, rec_pos[e["rec"]][1] + off
        x2, y2 = par_pos[e["par"]][0] - pw / 2, par_pos[e["par"]][1] + off
        cx1, cx2 = x1 + (x2 - x1) * 0.42, x2 - (x2 - x1) * 0.42
        kind = e["kind"]
        col = st[f"{kind}_color"]
        dash_svg = "" if kind == "hbond" else ("8,4" if kind == "saltbridge" else ("5,5" if kind == "pi_stack" else "2,5"))
        sw_svg = 3.0 if kind == "saltbridge" else (2.4 if kind == "hbond" else 1.9)
        svg.cubic(x1, y1, cx1, y1, cx2, y2, x2, y2, stroke=col, sw=sw_svg, dash=dash_svg)
        pts = _cubic_pts((x1 * ss, y1 * ss), (cx1 * ss, y1 * ss), (cx2 * ss, y2 * ss), (x2 * ss, y2 * ss))
        rgb = (*_hex_rgb(col), 255)
        if kind == "hbond":
            dr.line(pts, fill=rgb, width=int(sw_svg * ss))
        else:
            _draw_dashed_polyline(dr, pts, rgb, width=int(sw_svg * ss), dash=(8 if kind == "saltbridge" else 5) * ss, gap=5 * ss)
        if kind in ("hbond", "saltbridge"):
            # t 在 0.34 / 0.50 / 0.66 三档轮换，从几何上错开中线堆积！
            t_pick = (0.34, 0.50, 0.66)[len(b_badges) % 3]
            idx_p = min(len(pts) - 1, int(round(t_pick * (len(pts) - 1))))
            mx, my = pts[idx_p][0] / ss, pts[idx_p][1] / ss
            b_badges.append([mx, my, f"{e['dist']:.1f}", col, rgb])

    # 同水平列内纵距防重叠松弛（至少 20 px）
    for _ in range(8):
        for a_i in range(len(b_badges)):
            for b_i in range(a_i + 1, len(b_badges)):
                dx = abs(b_badges[a_i][0] - b_badges[b_i][0])
                dy = b_badges[b_i][1] - b_badges[a_i][1]
                if dx < 36 and abs(dy) < 20:
                    push = (20 - abs(dy)) * 0.55 * (1 if dy >= 0 else -1)
                    b_badges[a_i][1] -= push
                    b_badges[b_i][1] += push

    for mx, my, dt, col, rgb in b_badges:
        svg.rect(mx - 16, my - 8.5, 32, 17, fill=st["badge_bg"], stroke=col, sw=0.9, rx=5)
        svg.text(mx, my, dt, fill=col, size=9.5, weight="bold")
        dr.rounded_rectangle([(mx - 16) * ss, (my - 8.5) * ss, (mx + 16) * ss, (my + 8.5) * ss], radius=5 * ss, fill=(*_hex_rgb(st["badge_bg"]), 255), outline=rgb, width=ss)
        dbb = dr.textbbox((0, 0), dt, font=f_dist)
        dr.text((mx * ss - (dbb[2] - dbb[0]) / 2, my * ss - (dbb[3] - dbb[1]) / 2 - ss), dt, fill=rgb, font=f_dist)

    # 2. 画左右两列残基胶囊节点
    for k, (x, y) in rec_pos.items():
        rm = data["rec_nodes"][k]
        lbl = _fmt_res(rm["resn"], rm["resi"], rm["chain"], label_fmt)
        fill_h, stroke_h = _aa_colors(rm["resn"], st)
        svg.rect(x - pw / 2, y - ph / 2, pw, ph, fill=fill_h, stroke=stroke_h, sw=1.8, rx=17)
        svg.text(x, y, lbl, fill=st["node_text"], size=13, weight="bold")
        dr.rounded_rectangle([(x - pw / 2) * ss, (y - ph / 2) * ss, (x + pw / 2) * ss, (y + ph / 2) * ss], radius=17 * ss, fill=(*_hex_rgb(fill_h), 255), outline=(*_hex_rgb(stroke_h), 255), width=int(1.8 * ss))
        rbb = dr.textbbox((0, 0), lbl, font=f_res)
        dr.text((x * ss - (rbb[2] - rbb[0]) / 2, y * ss - (rbb[3] - rbb[1]) / 2 - ss), lbl, fill=(*_hex_rgb(st["node_text"]), 255), font=f_res)

    for k, (x, y) in par_pos.items():
        pm = data["par_nodes"][k]
        lbl = _fmt_res(pm["resn"], pm["resi"], pm["chain"], label_fmt)
        fill_h, stroke_h = _aa_colors(pm["resn"], st)
        svg.rect(x - pw / 2, y - ph / 2, pw, ph, fill=fill_h, stroke=stroke_h, sw=1.8, rx=17)
        svg.text(x, y, lbl, fill=st["node_text"], size=13, weight="bold")
        dr.rounded_rectangle([(x - pw / 2) * ss, (y - ph / 2) * ss, (x + pw / 2) * ss, (y + ph / 2) * ss], radius=17 * ss, fill=(*_hex_rgb(fill_h), 255), outline=(*_hex_rgb(stroke_h), 255), width=int(1.8 * ss))
        rbb = dr.textbbox((0, 0), lbl, font=f_res)
        dr.text((x * ss - (rbb[2] - rbb[0]) / 2, y * ss - (rbb[3] - rbb[1]) / 2 - ss), lbl, fill=(*_hex_rgb(st["node_text"]), 255), font=f_res)

    _draw_legend_row(svg, dr, st, W, H, ss)
    out_svg.write_text(svg.finish(), encoding="utf-8")
    im.resize((W, H), Image.LANCZOS).convert("RGB").save(str(out_png), dpi=(300, 300))
    return {"mode": "bipartite_2d", "rec_nodes": len(rec_pos), "par_nodes": len(par_pos), "edges": len(active_edges)}


def generate_2d_diagram(
    cmd,
    complex_info: Dict,
    out_png: Path,
    out_svg: Optional[Path] = None,
    style_2d_id: str = "nature_crisp_2d",
    styles_2d_path: Optional[Path] = None,
    title: Optional[str] = None,
    label_format: str = "short",
    width: int = 960,
    height: int = 720,
) -> Dict:
    """统一入口：自动根据 complex_type 生成小分子 LigPlot+ 2D 图或双蛋白/肽/抗体二分交互网络图。"""
    s2d_p = styles_2d_path or (Path(__file__).resolve().parent.parent / "config" / "styles_2d.json")
    s2d_db = json.loads(s2d_p.read_text(encoding="utf-8"))
    st = s2d_db["styles"].get(style_2d_id) or next(iter(s2d_db["styles"].values()))

    ctype = complex_info["complex_type"]
    rec_sel = complex_info["receptor_sel"]
    par_sel = complex_info["partner_sel"]
    out_png = Path(out_png)
    out_svg = Path(out_svg) if out_svg else out_png.with_suffix(".svg")
    out_png.parent.mkdir(parents=True, exist_ok=True)

    data = _extract_interactions_data(cmd, rec_sel, par_sel, is_ligand=(ctype == "ligand"))
    if ctype == "ligand":
        ttl = title or "2D Protein–Ligand Interaction Map"
        res = _render_ligand_2d(data, st, ttl, label_format, width, height, out_png, out_svg)
    else:
        lt_map = {"peptide": ("Receptor", "Peptide"), "antibody": ("Antibody (H/L)", "Antigen"), "ppi": ("Partner A", "Partner B")}
        lt, rt = lt_map.get(ctype, ("Receptor", "Partner"))
        ttl = title or f"2D {lt}–{rt} Interface Map"
        res = _render_bipartite_2d(data, st, ttl, lt, rt, label_format, width, height, out_png, out_svg)

    res["style_2d"] = style_2d_id
    res["png"] = str(out_png)
    res["svg"] = str(out_svg)
    return res
