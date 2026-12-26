# -*- coding: utf-8 -*-
"""
pymol-complex-studio 出版级 2D 相互作用图引擎（v2.1）：
全面接入 RDKit 标准二维化学结构描绘，彻底取代粗糙 PCA 扁平线和左右流程图。
双输出：无损矢量 .svg + 2× 超采样抗锯齿高清 .png

支持 5 种学术级视图（--mode-2d）：
  - maestro     （小分子默认）：RDKit 精确 2D 化学式 + Schrödinger Maestro 分色口袋轮廓色带 + 水滴残基珠 + 精准原子级连线
  - ligplot     （小分子可选）：RDKit 精确 2D 化学式 + 经典 LigPlot+ 红色辐射睫毛疏水弧
  - contact_map （抗体/PPI 默认）：Nature/Cell 级界面接触矩阵热图 + 多重作用角标 + 顶部/右侧 Hotspot 边缘柱条
  - chord       （大分子可选）：环形弦图（Circular Chord Diagram）+ 链/性质双色外环 + 放射状标签 + 透明彩弧
  - chem_res    （多肽默认）：RDKit 真实氨基酸 2D 化学结构对向展开图（类 LigPlot+/DimPlot）+ 虚线界面线 + 贴原子疏水弧
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import html
import io
import json
import math
import re
import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    from rdkit import Chem
    from rdkit.Chem import AllChem
    from rdkit.Chem.Draw import rdMolDraw2D
    HAS_RDKIT = True
except Exception:
    HAS_RDKIT = False

HYDROPHOBIC_AA = {"ALA", "VAL", "LEU", "ILE", "MET", "PRO", "CYS"}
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
# 20 种天然氨基酸侧链代表性 2D 化学结构（用甲基封端主链酰胺片段，呈现清晰真实的官能团与环系）
AA_CHEM_SMILES = {
    "ALA": ("CC", "C"),
    "VAL": ("CC(C)C", "C"),
    "LEU": ("CC(C)CC", "C"),
    "ILE": ("CCC(C)C", "C"),
    "MET": ("CCSCC", "S"),
    "PRO": ("C1CCNC1", "N"),
    "GLY": ("NCC=O", "N"),
    "PHE": ("Cc1ccccc1", "RING"),
    "TYR": ("Cc1ccc(O)cc1", "O"),
    "TRP": ("Cc1c[nH]c2ccccc12", "RING"),
    "HIS": ("Cc1cnc[nH]1", "N"),
    "SER": ("CCO", "O"),
    "THR": ("CC(C)O", "O"),
    "CYS": ("CCS", "S"),
    "ASN": ("CC(=O)N", "O"),
    "GLN": ("CCC(=O)N", "O"),
    "ASP": ("CC(=O)[O-]", "O"),
    "GLU": ("CCC(=O)[O-]", "O"),
    "LYS": ("CCCC[NH3+]", "N"),
    "ARG": ("CCCNC(=[NH2+])N", "N"),
}
ELEM_HEX_LIGHT = {6: (0.12, 0.16, 0.23), 7: (0.11, 0.31, 0.85), 8: (0.86, 0.15, 0.15), 16: (0.79, 0.54, 0.02), 15: (0.92, 0.35, 0.05), 9: (0.08, 0.50, 0.24), 17: (0.08, 0.50, 0.24), 35: (0.60, 0.11, 0.11), 53: (0.43, 0.16, 0.85)}
ELEM_HEX_DARK = {6: (0.89, 0.91, 0.94), 7: (0.38, 0.65, 0.98), 8: (0.97, 0.44, 0.44), 16: (0.98, 0.80, 0.08), 15: (0.98, 0.57, 0.24), 9: (0.29, 0.87, 0.50), 17: (0.29, 0.87, 0.50), 35: (0.97, 0.44, 0.44), 53: (0.75, 0.52, 0.99)}
ELEM_HEX_MONO = {k: (0.05, 0.05, 0.05) for k in ELEM_HEX_LIGHT}
ELEM_HEX_CYANO = {k: (0.94, 0.98, 1.0) for k in ELEM_HEX_LIGHT}

PRIORITY_ORDER = {"saltbridge": 4, "pi_stack": 3, "hbond": 2, "hydrophobic": 1}


def _hex_rgb(hx: str) -> Tuple[int, int, int]:
    h = hx.lstrip("#")[:6]
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _hex_rgba(hx: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    r, g, b = _hex_rgb(hx)
    return (r, g, b, alpha)


def _blend_hex(c1: str, c2: str, t: float) -> str:
    r1, g1, b1 = _hex_rgb(c1)
    r2, g2, b2 = _hex_rgb(c2)
    r = int(round(r1 * (1 - t) + r2 * t))
    g = int(round(g1 * (1 - t) + g2 * t))
    b = int(round(b1 * (1 - t) + b2 * t))
    return f"#{r:02X}{g:02X}{b:02X}"


def _aa_class(resn: str) -> str:
    rn = resn.upper()
    if rn in ACIDIC_AA:
        return "acidic"
    if rn in BASIC_AA:
        return "basic"
    if rn in AROMATIC_AA:
        return "aromatic"
    if rn == "GLY":
        return "gly"
    if rn in HYDROPHOBIC_AA:
        return "hydrophobic"
    return "polar"


def _pocket_colors(resn: str, st: Dict) -> Tuple[str, str]:
    cls = _aa_class(resn)
    return st[f"pocket_{cls}"], st[f"pocket_{cls}_edge"]


def _fmt_res(resn: str, resi: str, chain: str = "", fmt: str = "short") -> str:
    rn = resn.upper()
    base = f"{ONE_LETTER.get(rn, rn[:1])}{resi}" if fmt == "oneletter" else f"{rn.capitalize()}{resi}"
    if fmt == "chain" and chain and chain != "_":
        return f"{chain}:{base}"
    return base


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    cands = (
        [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\msyhbd.ttc"]
        if bold
        else [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\msyh.ttc"]
    )
    for fp in cands:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=max(8, int(size)))
            except Exception:
                continue
    return ImageFont.load_default()


def _dist(a, b) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _int_resi(s: str) -> int:
    m = re.search(r"-?\d+", str(s))
    return int(m.group(0)) if m else 999999


def _kind_color(kind: str, st: Dict) -> str:
    return st[f"{kind}_color"]


def _rdkit_palette(style_id: str, st: Dict) -> Dict[int, Tuple[float, float, float]]:
    if style_id == "monochrome_ink_2d":
        return ELEM_HEX_MONO
    if style_id == "blueprint_cyanotype_2d":
        return ELEM_HEX_CYANO
    if st.get("is_dark"):
        return ELEM_HEX_DARK
    return ELEM_HEX_LIGHT


def _extract_svg_inner(svg_text: str) -> str:
    """提取 RDKit MolDraw2DSVG 的内部绘图元素以便无缝嵌入外层 SVG。"""
    m = re.search(r"<svg[^>]*>([\s\S]*?)</svg>", svg_text)
    if not m:
        return ""
    inner = m.group(1)
    # 去掉 RDKit 可能写入的全画布背景 rect
    inner = re.sub(r"<rect[^>]*opacity='1\.0'[^>]*/>", "", inner)
    return inner


class _SvgCanvas:
    def __init__(self, w: int, h: int, bg: str, border: str = ""):
        self.w, self.h = w, h
        self.parts: List[str] = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
            f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" fill="{bg}" stroke="{border or bg}" stroke-width="1.5" rx="14"/>',
        ]

    def raw(self, snippet: str):
        if snippet:
            self.parts.append(snippet)

    def rect(self, x, y, w, h, fill="none", stroke="none", sw=1.2, rx=6, opacity=1.0):
        op = f' opacity="{opacity:.2f}"' if opacity < 0.999 else ""
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:.1f}"{op}/>')

    def circle(self, cx, cy, r, fill="none", stroke="none", sw=1.5, opacity=1.0):
        op = f' opacity="{opacity:.2f}"' if opacity < 0.999 else ""
        self.parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:.1f}"{op}/>')

    def polygon(self, pts, fill="none", stroke="none", sw=1.5, opacity=1.0):
        ps = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        op = f' opacity="{opacity:.2f}"' if opacity < 0.999 else ""
        self.parts.append(f'<polygon points="{ps}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:.1f}" stroke-linejoin="round"{op}/>')

    def line(self, x1, y1, x2, y2, stroke="#111", sw=1.8, dash="", opacity=1.0):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        op = f' opacity="{opacity:.2f}"' if opacity < 0.999 else ""
        self.parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{sw:.1f}" stroke-linecap="round"{da}{op}/>')

    def path(self, d: str, fill="none", stroke="none", sw=2.0, dash="", opacity=1.0, linecap="round"):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        op = f' opacity="{opacity:.2f}"' if opacity < 0.999 else ""
        self.parts.append(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:.1f}" stroke-linecap="{linecap}" stroke-linejoin="round"{da}{op}/>')

    def text(self, x, y, txt, fill="#111", size=13, weight="normal", anchor="middle", rotate=None):
        esc = html.escape(str(txt))
        tr = f' transform="rotate({rotate:.1f} {x:.1f} {y:.1f})"' if rotate is not None else ""
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}" font-family="Arial, Segoe UI, Microsoft YaHei, sans-serif" font-size="{size:.1f}" font-weight="{weight}" text-anchor="{anchor}" dominant-baseline="central"{tr}>{esc}</text>')

    def finish(self) -> str:
        return "\n".join(self.parts + ["</svg>"])


def _draw_dashed_poly(draw: ImageDraw.ImageDraw, pts, rgba, width=3, dash=12, gap=7):
    acc, drawing = 0.0, True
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
                draw.line([(x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0), (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1)], fill=rgba, width=width)
            pos += take
            acc += take
            if acc >= (dash if drawing else gap) - 1e-5:
                acc = 0.0
                drawing = not drawing


def _draw_arrow_head(draw: ImageDraw.ImageDraw, svg: _SvgCanvas, x1, y1, x2, y2, color_hex: str, ss: int, size=8.0):
    ang = math.atan2(y2 - y1, x2 - x1)
    p1 = (x2, y2)
    p2 = (x2 - size * math.cos(ang - 0.42), y2 - size * math.sin(ang - 0.42))
    p3 = (x2 - size * math.cos(ang + 0.42), y2 - size * math.sin(ang + 0.42))
    svg.polygon([p1, p2, p3], fill=color_hex)
    draw.polygon([(p[0] * ss, p[1] * ss) for p in (p1, p2, p3)], fill=_hex_rgba(color_hex))


def _draw_halo_text(draw: ImageDraw.ImageDraw, svg: _SvgCanvas, x, y, txt: str, fg: str, bg: str, ss: int, size=11, bold=True):
    f = _load_font(int(size * ss), bold=bold)
    bb = draw.textbbox((0, 0), txt, font=f)
    tw, th = (bb[2] - bb[0]) / ss, (bb[3] - bb[1]) / ss
    pad_x, pad_y = 4.0, 2.2
    svg.rect(x - tw / 2 - pad_x, y - th / 2 - pad_y, tw + pad_x * 2, th + pad_y * 2, fill=bg, stroke="none", rx=4, opacity=0.92)
    draw.rounded_rectangle(
        [(x - tw / 2 - pad_x) * ss, (y - th / 2 - pad_y) * ss, (x + tw / 2 + pad_x) * ss, (y + th / 2 + pad_y) * ss],
        radius=4 * ss,
        fill=_hex_rgba(bg, 235),
    )
    svg.text(x, y, txt, fill=fg, size=size, weight=("bold" if bold else "normal"))
    draw.text((x * ss - (bb[2] - bb[0]) / 2 - bb[0], y * ss - (bb[3] - bb[1]) / 2 - bb[1]), txt, fill=_hex_rgba(fg), font=f)


def _draw_eyelash_arc(draw: ImageDraw.ImageDraw, svg: _SvgCanvas, cx, cy, r, ang_center_deg: float, span_deg: float, color_hex: str, ss: int, spikes=7, spike_len=8.5):
    """经典 LigPlot+ 红色辐射睫毛疏水弧。"""
    a0 = math.radians(ang_center_deg - span_deg / 2)
    a1 = math.radians(ang_center_deg + span_deg / 2)
    steps = 18
    arc_pts = [(cx + r * math.cos(a0 + (a1 - a0) * k / steps), cy + r * math.sin(a0 + (a1 - a0) * k / steps)) for k in range(steps + 1)]
    d_str = "M " + " L ".join(f"{p[0]:.1f} {p[1]:.1f}" for p in arc_pts)
    svg.path(d_str, stroke=color_hex, sw=1.8)
    draw.line([(p[0] * ss, p[1] * ss) for p in arc_pts], fill=_hex_rgba(color_hex), width=int(1.8 * ss))
    for k in range(spikes):
        ang = a0 + (a1 - a0) * (k + 0.5) / spikes
        p_in = (cx + r * math.cos(ang), cy + r * math.sin(ang))
        p_out = (cx + (r + spike_len) * math.cos(ang), cy + (r + spike_len) * math.sin(ang))
        svg.line(p_in[0], p_in[1], p_out[0], p_out[1], stroke=color_hex, sw=1.3)
        draw.line([(p_in[0] * ss, p_in[1] * ss), (p_out[0] * ss, p_out[1] * ss)], fill=_hex_rgba(color_hex), width=int(1.3 * ss))


def _teardrop_polygon(cx, cy, target_x, target_y, rx=34.0, ry=23.0) -> List[Tuple[float, float]]:
    """生成指向配体/界面中心圆润优雅的 Maestro 水滴形残基徽章。"""
    base_ang = math.atan2(target_y - cy, target_x - cx)
    pts = []
    n = 28
    for k in range(n):
        t = 2 * math.pi * k / n
        # 在朝向目标 (t≈0) 的方向轻轻收窄拉尖一点点，其余部分为柔和椭圆
        pinch = 1.0 + 0.20 * math.exp(-((t if t <= math.pi else 2 * math.pi - t) / 0.65) ** 2)
        lx = math.cos(t) * rx * pinch
        ly = math.sin(t) * ry * (1.0 - 0.14 * max(0.0, math.cos(t)))
        px = cx + lx * math.cos(base_ang) - ly * math.sin(base_ang)
        py = cy + lx * math.sin(base_ang) + ly * math.cos(base_ang)
        pts.append((px, py))
    return pts


def _extract_interactions_data(cmd, rec_sel: str, par_sel: str, is_ligand: bool) -> Dict:
    """精确提取跨界面残基对的氢键、盐桥、π-π 堆积与疏水接触（含双方原子坐标与环心）。"""
    m_rec = cmd.get_model(rec_sel)
    m_par = cmd.get_model(par_sel)
    rec_atoms = [a for a in m_rec.atom if (getattr(a, "symbol", "") or "").upper() != "H"]
    par_atoms = [a for a in m_par.atom if (getattr(a, "symbol", "") or "").upper() != "H"]

    par_coords = np.array([a.coord for a in par_atoms], dtype=np.float32) if par_atoms else np.zeros((0, 3), dtype=np.float32)
    rec_coords = np.array([a.coord for a in rec_atoms], dtype=np.float32) if rec_atoms else np.zeros((0, 3), dtype=np.float32)
    if len(par_coords) == 0 or len(rec_coords) == 0:
        return {"edges": [], "rec_nodes": {}, "par_nodes": {}, "lig_atoms": []}

    rec_keep = [a for i, a in enumerate(rec_atoms) if np.min(np.sum((par_coords - rec_coords[i]) ** 2, axis=1)) <= 32.0]
    par_keep = [a for j, a in enumerate(par_atoms) if np.min(np.sum((rec_coords - par_coords[j]) ** 2, axis=1)) <= 32.0]

    edges_map: Dict[Tuple[str, str, str], Dict] = {}
    rec_nodes: Dict[str, Dict] = {}
    par_nodes: Dict[str, Dict] = {}

    def add_edge(rk, rmeta, pk, pmeta, kind, d, patom_coord, ratom_name="", patom_name=""):
        rec_nodes.setdefault(rk, rmeta)
        par_nodes.setdefault(pk, pmeta)
        k = (rk, pk, kind)
        if k not in edges_map or d < edges_map[k]["dist"]:
            edges_map[k] = {
                "rec": rk,
                "par": pk,
                "kind": kind,
                "dist": round(float(d), 1),
                "patom_coord": tuple(patom_coord),
                "ratom_name": ratom_name,
                "patom_name": patom_name,
            }

    acid_names = {"OD1", "OD2", "OE1", "OE2"}
    base_names = {"NZ", "NE", "NH1", "NH2"}

    for ra in rec_keep:
        rsym = (getattr(ra, "symbol", "") or "").upper()
        rkey = f"{ra.chain or '_'}:{ra.resn}:{ra.resi}"
        rmeta = {"chain": ra.chain or "_", "resn": ra.resn, "resi": str(ra.resi), "coord": tuple(ra.coord)}
        for pa in par_keep:
            d = _dist(ra.coord, pa.coord)
            if d > 4.2:
                continue
            psym = (getattr(pa, "symbol", "") or "").upper()
            pkey = "LIG" if is_ligand else f"{pa.chain or '_'}:{pa.resn}:{pa.resi}"
            pmeta = {"chain": pa.chain or "_", "resn": pa.resn, "resi": str(pa.resi), "coord": tuple(pa.coord)}
            r_acid = ra.resn.upper() in ACIDIC_AA and ra.name in acid_names
            r_base = ra.resn.upper() in BASIC_AA and ra.name in base_names
            p_acid = (pa.resn.upper() in ACIDIC_AA and pa.name in acid_names) or (is_ligand and psym == "O")
            p_base = (pa.resn.upper() in BASIC_AA and pa.name in base_names) or (is_ligand and psym == "N")
            if d <= 4.0 and ((r_acid and p_base) or (r_base and p_acid)):
                add_edge(rkey, rmeta, pkey, pmeta, "saltbridge", d, pa.coord, ra.name, pa.name)
                continue
            if d <= 3.5 and rsym in ("N", "O") and psym in ("N", "O"):
                add_edge(rkey, rmeta, pkey, pmeta, "hbond", d, pa.coord, ra.name, pa.name)
                continue
            if d <= 3.9 and rsym == "C" and psym == "C":
                add_edge(rkey, rmeta, pkey, pmeta, "hydrophobic", d, pa.coord, ra.name, pa.name)

    def ring_centers(atoms, is_lig_flag=False):
        if not is_lig_flag:
            grp = {}
            for a in atoms:
                rn = a.resn.upper()
                if rn in AROMATIC_RING_ATOMS and a.name in AROMATIC_RING_ATOMS[rn]:
                    grp.setdefault(f"{a.chain or '_'}:{a.resn}:{a.resi}", []).append(a)
            out = []
            for k, al in grp.items():
                if len(al) >= 5:
                    c = tuple(np.mean([x.coord for x in al], axis=0))
                    out.append((k, {"chain": al[0].chain or "_", "resn": al[0].resn, "resi": str(al[0].resi), "coord": c}, c))
            return out
        # 小分子直接通过 RDKit 环检测在调用端映射，这里也返回近似 3D 环心用于发现 π-π 对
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
                add_edge(rk, rm, pk, pm, "pi_stack", d, pc, "RING", "RING")

    return {"edges": list(edges_map.values()), "rec_nodes": rec_nodes, "par_nodes": par_nodes, "lig_atoms": par_atoms if is_ligand else []}


def _load_rdkit_ligand_mol(cmd, par_sel: str):
    """从 PyMOL 导出 SDF 并用 RDKit 规范化（保留 3D 原坐标用于精准匹配）。"""
    if not HAS_RDKIT:
        return None, None
    sdf = cmd.get_str("sdf", par_sel)
    mol = Chem.MolFromMolBlock(sdf, sanitize=True, removeHs=True)
    if mol is None:
        mol = Chem.MolFromMolBlock(sdf, sanitize=False, removeHs=True)
        if mol is not None:
            try:
                mol.UpdatePropertyCache(strict=False)
                Chem.SanitizeMol(mol, sanitizeOps=Chem.SANITIZE_ALL ^ Chem.SANITIZE_PROPERTIES)
            except Exception:
                pass
    if mol is None or mol.GetNumAtoms() == 0:
        return None, None
    conf3d = mol.GetConformer()
    coords3d = np.array([[conf3d.GetAtomPosition(i).x, conf3d.GetAtomPosition(i).y, conf3d.GetAtomPosition(i).z] for i in range(mol.GetNumAtoms())], dtype=np.float64)
    # 生成标准二维化学平面坐标
    mol2d = Chem.Mol(mol)
    AllChem.Compute2DCoords(mol2d)
    try:
        Chem.Kekulize(mol2d, clearAromaticFlags=False)
    except Exception:
        pass
    return mol2d, coords3d


def _draw_ligand_pocket_2d(cmd, par_sel: str, data: Dict, style_id: str, st: Dict, mode: str, title: str, label_fmt: str, W: int, H: int, out_png: Path, out_svg: Path) -> Dict:
    """RDKit 标准 2D 化学式 + Schrödinger Maestro 分色口袋色带 / LigPlot+ 红睫毛疏水弧。"""
    ss = 2
    mol2d, coords3d = _load_rdkit_ligand_mol(cmd, par_sel)
    if mol2d is None:
        raise RuntimeError("当前环境缺少 RDKit 或无法解析小分子 SDF；请使用内置 rdkit 的 PyMOL Python 环境。")

    # 将 RDKit 绘图区域放在中央留出宽裕口袋边缘（四周给残基水滴留空间）
    mol_w, mol_h = int(W * 0.62), int(H * 0.56)
    mol_ox, mol_oy = int((W - mol_w) / 2), int((H - mol_h) / 2) + 8

    pal = _rdkit_palette(style_id, st)

    # 1. Cairo 2× 超采样透明分子层
    cd = rdMolDraw2D.MolDraw2DCairo(mol_w * ss, mol_h * ss)
    co = cd.drawOptions()
    co.clearBackground = False
    co.bondLineWidth = 2.6
    co.multipleBondOffset = 0.17
    co.padding = 0.08
    co.minFontSize = 20
    co.maxFontSize = 30
    co.updateAtomPalette(pal)
    cd.DrawMolecule(mol2d)
    cd.FinishDrawing()
    mol_img = Image.open(io.BytesIO(cd.GetDrawingText())).convert("RGBA")

    # 2. SVG 矢量分子层（与 Cairo 完全一致坐标）
    sd = rdMolDraw2D.MolDraw2DSVG(mol_w, mol_h)
    so = sd.drawOptions()
    so.clearBackground = False
    so.bondLineWidth = 2.1
    so.multipleBondOffset = 0.17
    so.padding = 0.08
    so.minFontSize = 11
    so.maxFontSize = 16
    so.updateAtomPalette(pal)
    sd.DrawMolecule(mol2d)
    sd.FinishDrawing()
    mol_svg_inner = _extract_svg_inner(sd.GetDrawingText())

    # 每个原子的全画布 2D 坐标
    atom_xy = []
    for i in range(mol2d.GetNumAtoms()):
        pt = sd.GetDrawCoords(i)
        atom_xy.append((mol_ox + float(pt.x), mol_oy + float(pt.y)))
    atom_xy_arr = np.array(atom_xy, dtype=np.float64)
    lig_cx, lig_cy = float(atom_xy_arr[:, 0].mean()), float(atom_xy_arr[:, 1].mean())

    # 芳香环 3D -> 2D 环心
    ring_centers = []
    for ring in mol2d.GetRingInfo().AtomRings():
        if len(ring) in (5, 6):
            c3 = coords3d[list(ring)].mean(axis=0)
            c2 = atom_xy_arr[list(ring)].mean(axis=0)
            ring_centers.append((c3, (float(c2[0]), float(c2[1]))))

    def map_anchor_2d(patom_coord, kind: str) -> Tuple[float, float, int]:
        pc = np.array(patom_coord, dtype=np.float64)
        if kind == "pi_stack" and ring_centers:
            best = min(ring_centers, key=lambda rc: float(np.linalg.norm(rc[0] - pc)))
            return best[1][0], best[1][1], -1
        dists = np.linalg.norm(coords3d - pc, axis=1)
        idx = int(np.argmin(dists))
        return atom_xy[idx][0], atom_xy[idx][1], idx

    # 按残基聚合交互，筛选最重要的 ≤ 16 个残基并保留最强作用锚点
    by_rec: Dict[str, List[Dict]] = {}
    for e in data["edges"]:
        by_rec.setdefault(e["rec"], []).append(e)

    rec_items = []
    for rk, el in by_rec.items():
        el_sorted = sorted(el, key=lambda x: (-PRIORITY_ORDER[x["kind"]], x["dist"]))
        primary = el_sorted[0]
        ax, ay, aidx = map_anchor_2d(primary["patom_coord"], primary["kind"])
        ang = math.atan2(ay - lig_cy, ax - lig_cx)
        rmeta = data["rec_nodes"][rk]
        # 记录该残基所有非疏水（或全部）作用
        rec_items.append({
            "rk": rk,
            "meta": rmeta,
            "edges": el_sorted,
            "primary": primary,
            "score": PRIORITY_ORDER[primary["kind"]] * 10 - primary["dist"] + len(el) * 0.5,
            "ax": ax,
            "ay": ay,
            "aidx": aidx,
            "ang": ang,
        })
    rec_items.sort(key=lambda x: -x["score"])
    rec_items = rec_items[:15]

    # 角度排序并做圆周最小角间距防重叠排布
    rec_items.sort(key=lambda x: x["ang"])
    n_res = len(rec_items)
    if n_res > 0:
        angs = [it["ang"] for it in rec_items]
        min_gap = min(0.46, 2 * math.pi / max(n_res, 1) * 0.88)
        for _ in range(18):
            for i in range(n_res):
                j = (i + 1) % n_res
                diff = angs[j] - angs[i]
                if j == 0:
                    diff += 2 * math.pi
                if diff < min_gap:
                    push = (min_gap - diff) * 0.45
                    angs[i] -= push
                    angs[j] += push
        for it, a in zip(rec_items, angs):
            it["place_ang"] = a

    # 计算每个残基水滴放置位置（沿着 place_ang 找到分子包络外扩后的安全距离）
    for it in rec_items:
        ux, uy = math.cos(it["place_ang"]), math.sin(it["place_ang"])
        # 投影全部配体原子到射线方向，取最远原子距离确保零重叠
        projs = [(x - lig_cx) * ux + (y - lig_cy) * uy for x, y in atom_xy]
        perps = [abs(-(x - lig_cx) * uy + (y - lig_cy) * ux) for x, y in atom_xy]
        local_reach = max([p for p, q in zip(projs, perps) if q < 105] + [95.0])
        r_ribbon = local_reach + (54 if mode == "maestro" else 62)
        r_node = local_reach + (98 if mode == "maestro" else 112)
        nx = max(66.0, min(W - 66.0, lig_cx + ux * r_node))
        ny = max(92.0, min(H - 86.0, lig_cy + uy * r_node))
        it["nx"], it["ny"] = nx, ny
        it["rib_x"] = max(56.0, min(W - 56.0, lig_cx + ux * r_ribbon))
        it["rib_y"] = max(84.0, min(H - 78.0, lig_cy + uy * r_ribbon))
        # 从锚点向残基外侧拉一点的口袋接触点
        dx, dy = nx - it["ax"], ny - it["ay"]
        dl = math.hypot(dx, dy) + 1e-4
        it["edge_pt"] = (nx - dx / dl * 30.0, ny - dy / dl * 22.0)

    # 初始化画布
    img = Image.new("RGBA", (W * ss, H * ss), _hex_rgba(st["bg"]))
    draw = ImageDraw.Draw(img, "RGBA")
    svg = _SvgCanvas(W, H, st["bg"], st["card_border"])
    draw.rounded_rectangle([2, 2, W * ss - 2, H * ss - 2], radius=14 * ss, outline=_hex_rgba(st["card_border"]), width=int(1.6 * ss))

    # 1. Maestro 柔色口袋轮廓色带（底层，必须画在独立透明层再 alpha_composite 才真实半透明！）
    if mode == "maestro" and len(rec_items) >= 2:
        ov_rib = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
        dr_rib = ImageDraw.Draw(ov_rib)
        for i in range(len(rec_items)):
            a = rec_items[i]
            b = rec_items[(i + 1) % len(rec_items)]
            adiff = (b["place_ang"] - a["place_ang"]) % (2 * math.pi)
            if adiff > 1.28:
                continue
            _, ea = _pocket_colors(a["meta"]["resn"], st)
            _, eb = _pocket_colors(b["meta"]["resn"], st)
            mid_col = _blend_hex(ea, eb, 0.5)
            mx, my = (a["rib_x"] + b["rib_x"]) / 2, (a["rib_y"] + b["rib_y"]) / 2
            ang_m = math.atan2(my - lig_cy, mx - lig_cx)
            cx, cy = mx + math.cos(ang_m) * 12, my + math.sin(ang_m) * 12
            pts_rib = []
            for k in range(21):
                t = k / 20.0
                mt = 1 - t
                pts_rib.append((mt * mt * a["rib_x"] + 2 * mt * t * cx + t * t * b["rib_x"], mt * mt * a["rib_y"] + 2 * mt * t * cy + t * t * b["rib_y"]))
            d_rib = f"M {a['rib_x']:.1f} {a['rib_y']:.1f} Q {cx:.1f} {cy:.1f}, {b['rib_x']:.1f} {b['rib_y']:.1f}"
            svg.path(d_rib, stroke=mid_col, sw=7.0, opacity=0.38)
            dr_rib.line([(p[0] * ss, p[1] * ss) for p in pts_rib], fill=_hex_rgba(mid_col, 98), width=int(7.0 * ss), joint="curve")
        # 疏水接触在 Maestro 里用对应配体原子上的极淡翡翠柔晕（透明底层，绝不遮挡黑键！）
        seen_halo = set()
        for it in rec_items:
            if it["primary"]["kind"] == "hydrophobic" and it["aidx"] not in seen_halo:
                seen_halo.add(it["aidx"])
                col = st["pocket_hydrophobic_edge"]
                svg.circle(it["ax"], it["ay"], 14, fill=col, opacity=0.17)
                dr_rib.ellipse([(it["ax"] - 14) * ss, (it["ay"] - 14) * ss, (it["ax"] + 14) * ss, (it["ay"] + 14) * ss], fill=_hex_rgba(col, 44))
        img = Image.alpha_composite(img, ov_rib)
        draw = ImageDraw.Draw(img, "RGBA")

    # 2. LigPlot+ 模式下在配体疏水原子外侧画经典红睫毛弧
    if mode == "ligplot":
        seen_hydro_atoms = set()
        for it in rec_items:
            for e in it["edges"]:
                if e["kind"] == "hydrophobic":
                    ax, ay, aidx = map_anchor_2d(e["patom_coord"], "hydrophobic")
                    if aidx >= 0 and aidx not in seen_hydro_atoms:
                        seen_hydro_atoms.add(aidx)
                        ang_deg = math.degrees(math.atan2(it["ny"] - ay, it["nx"] - ax))
                        _draw_eyelash_arc(draw, svg, ax, ay, 14.5, ang_deg, 115, st["eyelash_color"], ss, spikes=6, spike_len=6.5)

    # 3. 合成 RDKit 标准 2D 化学分子图
    img.alpha_composite(mol_img, dest=(mol_ox * ss, mol_oy * ss))
    svg.raw(f'<g transform="translate({mol_ox},{mol_oy})">{mol_svg_inner}</g>')

    # 4. 绘制精确原子级作用连线（氢键 / 盐桥 / π–π）
    drawn_lines = 0
    for it in rec_items:
        # 同一残基只绘制最强 1 条（或若同时有氢键+π-π 最多 2 条不同类型）
        shown_kinds = set()
        for e in it["edges"]:
            kind = e["kind"]
            if kind == "hydrophobic":
                continue
            if kind in shown_kinds:
                continue
            shown_kinds.add(kind)
            ax, ay, _ = map_anchor_2d(e["patom_coord"], kind)
            ex, ey = it["edge_pt"]
            drawn_lines += 1
            if kind == "hbond":
                col = st["hbond_color"]
                svg.line(ax, ay, ex, ey, stroke=col, sw=2.0, dash="5,4")
                _draw_dashed_poly(draw, [(ax * ss, ay * ss), (ex * ss, ey * ss)], _hex_rgba(col), width=int(2.0 * ss), dash=6 * ss, gap=4 * ss)
                # 箭头指向配体/受体端
                _draw_arrow_head(draw, svg, ex, ey, ax + (ex - ax) * 0.14, ay + (ey - ay) * 0.14, col, ss, size=7.5)
            elif kind == "saltbridge":
                c1, c2 = st["saltbridge_color"], st["saltbridge_alt"]
                mx, my = (ax + ex) / 2, (ay + ey) / 2
                svg.line(ax, ay, mx, my, stroke=c2, sw=2.8)
                svg.line(mx, my, ex, ey, stroke=c1, sw=2.8)
                draw.line([(ax * ss, ay * ss), (mx * ss, my * ss)], fill=_hex_rgba(c2), width=int(2.8 * ss))
                draw.line([(mx * ss, my * ss), (ex * ss, ey * ss)], fill=_hex_rgba(c1), width=int(2.8 * ss))
                col = c1
            else:  # pi_stack
                col = st["pi_stack_color"]
                svg.line(ax, ay, ex, ey, stroke=col, sw=2.0, dash="3,4")
                _draw_dashed_poly(draw, [(ax * ss, ay * ss), (ex * ss, ey * ss)], _hex_rgba(col), width=int(2.0 * ss), dash=4 * ss, gap=4 * ss)
                svg.circle(ax, ay, 4.2, fill=st["bg"], stroke=col, sw=1.8)
                draw.ellipse([(ax - 4.2) * ss, (ay - 4.2) * ss, (ax + 4.2) * ss, (ay + 4.2) * ss], fill=_hex_rgba(st["bg"]), outline=_hex_rgba(col), width=int(1.8 * ss))
            # 距离小标注（干净光晕无笨重框，尽量放中段远离红睫毛弧）
            lx, ly = ax + (ex - ax) * 0.58, ay + (ey - ay) * 0.58
            _draw_halo_text(draw, svg, lx, ly, f"{e['dist']:.1f} Å", col, st["bg"], ss, size=10.5, bold=True)

    # 5. 绘制残基水滴形色块（Maestro）或 LigPlot+ 弧形残基标牌
    f_res = _load_font(12 * ss, bold=True)
    f_num = _load_font(10.5 * ss, bold=False)
    for it in rec_items:
        m = it["meta"]
        fill, edge = _pocket_colors(m["resn"], st)
        txt_col = st["title_color"]
        if mode == "maestro":
            poly = _teardrop_polygon(it["nx"], it["ny"], it["ax"], it["ay"], rx=31.0, ry=22.0)
            svg.polygon(poly, fill=fill, stroke=edge, sw=1.6)
            draw.polygon([(p[0] * ss, p[1] * ss) for p in poly], fill=_hex_rgba(fill), outline=_hex_rgba(edge), width=int(1.6 * ss))
        else:
            # LigPlot+：疏水残基画红睫毛半弧 + 简约无框标签
            if it["primary"]["kind"] == "hydrophobic":
                ang_deg = math.degrees(math.atan2(it["ay"] - it["ny"], it["ax"] - it["nx"]))
                _draw_eyelash_arc(draw, svg, it["nx"], it["ny"], 23.0, ang_deg, 155, st["eyelash_color"], ss, spikes=7, spike_len=6.5)
            else:
                svg.circle(it["nx"], it["ny"], 23.0, fill=fill, stroke=edge, sw=1.6)
                draw.ellipse([(it["nx"] - 23) * ss, (it["ny"] - 23) * ss, (it["nx"] + 23) * ss, (it["ny"] + 23) * ss], fill=_hex_rgba(fill), outline=_hex_rgba(edge), width=int(1.6 * ss))
        # 标签文字（两行更饱满精致，如果是 oneletter/chain 则单行）
        if label_fmt == "short":
            top_t, bot_t = m["resn"].capitalize(), str(m["resi"])
            svg.text(it["nx"], it["ny"] - 6.0, top_t, fill=txt_col, size=11.5, weight="bold")
            svg.text(it["nx"], it["ny"] + 7.5, bot_t, fill=st["subtitle_color"], size=10.0)
            b1 = draw.textbbox((0, 0), top_t, font=f_res)
            b2 = draw.textbbox((0, 0), bot_t, font=f_num)
            draw.text((it["nx"] * ss - (b1[2] - b1[0]) / 2 - b1[0], (it["ny"] - 6.0) * ss - (b1[3] - b1[1]) / 2 - b1[1]), top_t, fill=_hex_rgba(txt_col), font=f_res)
            draw.text((it["nx"] * ss - (b2[2] - b2[0]) / 2 - b2[0], (it["ny"] + 7.5) * ss - (b2[3] - b2[1]) / 2 - b2[1]), bot_t, fill=_hex_rgba(st["subtitle_color"]), font=f_num)
        else:
            lbl = _fmt_res(m["resn"], m["resi"], m["chain"], label_fmt)
            svg.text(it["nx"], it["ny"], lbl, fill=txt_col, size=10.8, weight="bold")
            bb = draw.textbbox((0, 0), lbl, font=f_num)
            draw.text((it["nx"] * ss - (bb[2] - bb[0]) / 2 - bb[0], it["ny"] * ss - (bb[3] - bb[1]) / 2 - bb[1]), lbl, fill=_hex_rgba(txt_col), font=f_num)

    # 6. 顶部标题与底部双排图例
    _draw_title(draw, svg, title, f"RDKit {'Maestro Pocket' if mode == 'maestro' else 'LigPlot+'} 2D Interaction Map · {len(rec_items)} pocket residues", st, W, ss)
    _draw_pocket_legend(draw, svg, st, W, H, ss, mode)

    final_img = img.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(str(out_png), dpi=(240, 240))
    out_svg.write_text(svg.finish(), encoding="utf-8")
    return {"mode": mode, "style_2d": style_id, "residues": len(rec_items), "lines": drawn_lines, "png": str(out_png), "svg": str(out_svg)}


def _draw_title(draw: ImageDraw.ImageDraw, svg: _SvgCanvas, title: str, subtitle: str, st: Dict, W: int, ss: int):
    ft = _load_font(19 * ss, bold=True)
    fs = _load_font(11.5 * ss, bold=False)
    svg.text(W / 2, 26, title, fill=st["title_color"], size=18.5, weight="bold")
    bt = draw.textbbox((0, 0), title, font=ft)
    draw.text((W * ss / 2 - (bt[2] - bt[0]) / 2 - bt[0], 26 * ss - (bt[3] - bt[1]) / 2 - bt[1]), title, fill=_hex_rgba(st["title_color"]), font=ft)
    svg.text(W / 2, 47, subtitle, fill=st["subtitle_color"], size=11.0)
    bs = draw.textbbox((0, 0), subtitle, font=fs)
    draw.text((W * ss / 2 - (bs[2] - bs[0]) / 2 - bs[0], 47 * ss - (bs[3] - bs[1]) / 2 - bs[1]), subtitle, fill=_hex_rgba(st["subtitle_color"]), font=fs)


def _draw_pocket_legend(draw: ImageDraw.ImageDraw, svg: _SvgCanvas, st: Dict, W: int, H: int, ss: int, mode: str):
    f = _load_font(10.8 * ss, bold=False)
    # 第一排：相互作用线
    y1 = H - 48
    items1 = [("H-bond", st["hbond_color"], "hbond"), ("Salt bridge", st["saltbridge_color"], "salt"), ("π–π stacking", st["pi_stack_color"], "pi"), ("Hydrophobic contact", st["eyelash_color"] if mode == "ligplot" else st["pocket_hydrophobic_edge"], "hydro")]
    tw1 = min(W - 80, 740)
    sx1 = (W - tw1) / 2
    for i, (lbl, col, k) in enumerate(items1):
        px = sx1 + i * (tw1 / len(items1))
        if k == "hbond":
            svg.line(px, y1, px + 28, y1, stroke=col, sw=2.0, dash="4,3")
            _draw_dashed_poly(draw, [(px * ss, y1 * ss), ((px + 28) * ss, y1 * ss)], _hex_rgba(col), width=int(2.0 * ss), dash=5 * ss, gap=3 * ss)
        elif k == "salt":
            svg.line(px, y1, px + 14, y1, stroke=st["saltbridge_alt"], sw=2.6)
            svg.line(px + 14, y1, px + 28, y1, stroke=col, sw=2.6)
            draw.line([(px * ss, y1 * ss), ((px + 14) * ss, y1 * ss)], fill=_hex_rgba(st["saltbridge_alt"]), width=int(2.6 * ss))
            draw.line([((px + 14) * ss, y1 * ss), ((px + 28) * ss, y1 * ss)], fill=_hex_rgba(col), width=int(2.6 * ss))
        elif k == "pi":
            svg.line(px, y1, px + 28, y1, stroke=col, sw=2.0, dash="3,3")
            _draw_dashed_poly(draw, [(px * ss, y1 * ss), ((px + 28) * ss, y1 * ss)], _hex_rgba(col), width=int(2.0 * ss), dash=3 * ss, gap=3 * ss)
        else:
            svg.circle(px + 14, y1, 6.5, fill=col, opacity=0.45 if mode == "maestro" else 0.9)
            draw.ellipse([(px + 7.5) * ss, (y1 - 6.5) * ss, (px + 20.5) * ss, (y1 + 6.5) * ss], fill=_hex_rgba(col, 115 if mode == "maestro" else 230))
        svg.text(px + 34, y1, lbl, fill=st["subtitle_color"], size=10.5, anchor="start")
        bb = draw.textbbox((0, 0), lbl, font=f)
        draw.text(((px + 34) * ss, y1 * ss - (bb[3] - bb[1]) / 2 - bb[1]), lbl, fill=_hex_rgba(st["subtitle_color"]), font=f)
    # 第二排：氨基酸理化色块
    y2 = H - 24
    items2 = [("Hydrophobic", "hydrophobic"), ("Polar", "polar"), ("Acidic (−)", "acidic"), ("Basic (+)", "basic"), ("Aromatic", "aromatic"), ("Gly", "gly")]
    tw2 = min(W - 100, 680)
    sx2 = (W - tw2) / 2
    for i, (lbl, cls) in enumerate(items2):
        px = sx2 + i * (tw2 / len(items2))
        fc, ec = st[f"pocket_{cls}"], st[f"pocket_{cls}_edge"]
        svg.circle(px + 7, y2, 6.0, fill=fc, stroke=ec, sw=1.4)
        draw.ellipse([(px + 1) * ss, (y2 - 6) * ss, (px + 13) * ss, (y2 + 6) * ss], fill=_hex_rgba(fc), outline=_hex_rgba(ec), width=int(1.4 * ss))
        svg.text(px + 18, y2, lbl, fill=st["subtitle_color"], size=10.2, anchor="start")
        bb = draw.textbbox((0, 0), lbl, font=f)
        draw.text(((px + 18) * ss, y2 * ss - (bb[3] - bb[1]) / 2 - bb[1]), lbl, fill=_hex_rgba(st["subtitle_color"]), font=f)


def _draw_contact_map_2d(data: Dict, style_id: str, st: Dict, title: str, label_fmt: str, rec_label: str, par_label: str, W: int, H: int, out_png: Path, out_svg: Path) -> Dict:
    """Nature / Cell 出版级界面接触矩阵热图 + 多重作用角标 + 边缘 Hotspot 柱条。"""
    ss = 2
    # 按链与序号排序，控制显示范围在清晰舒适的 ≤16 × ≤16
    rec_counts = {k: 0 for k in data["rec_nodes"]}
    par_counts = {k: 0 for k in data["par_nodes"]}
    cell_map: Dict[Tuple[str, str], List[Dict]] = {}
    for e in data["edges"]:
        rec_counts[e["rec"]] += 1
        par_counts[e["par"]] += 1
        cell_map.setdefault((e["rec"], e["par"]), []).append(e)

    rec_keys = sorted(rec_counts, key=lambda k: (-rec_counts[k], data["rec_nodes"][k]["chain"], _int_resi(data["rec_nodes"][k]["resi"])))[:15]
    par_keys = sorted(par_counts, key=lambda k: (-par_counts[k], data["par_nodes"][k]["chain"], _int_resi(data["par_nodes"][k]["resi"])))[:15]
    # 选中后再按链+残基序号恢复生物学顺序
    rec_keys.sort(key=lambda k: (data["rec_nodes"][k]["chain"], _int_resi(data["rec_nodes"][k]["resi"])))
    par_keys.sort(key=lambda k: (data["par_nodes"][k]["chain"], _int_resi(data["par_nodes"][k]["resi"])))

    nr, nc = len(par_keys), len(rec_keys)
    img = Image.new("RGBA", (W * ss, H * ss), _hex_rgba(st["bg"]))
    draw = ImageDraw.Draw(img, "RGBA")
    svg = _SvgCanvas(W, H, st["bg"], st["card_border"])
    draw.rounded_rectangle([2, 2, W * ss - 2, H * ss - 2], radius=14 * ss, outline=_hex_rgba(st["card_border"]), width=int(1.6 * ss))
    _draw_title(draw, svg, title, f"Interface Contact Map · {nc} × {nr} residues · {len(data['edges'])} atomic contacts", st, W, ss)

    # 矩阵几何布局（预留左标签、顶部 Hotspot 柱条、右侧 Hotspot 柱条、底标签与图例）
    ml, mr, mt, mb = 128, 118, 134, 138
    avail_w = W - ml - mr
    avail_h = H - mt - mb
    cell = min(avail_w / max(nc, 1), avail_h / max(nr, 1), 46.0)
    gw, gh = cell * nc, cell * nr
    gx = ml + (avail_w - gw) / 2
    gy = mt + (avail_h - gh) / 2
    gap = max(2.2, cell * 0.09)

    max_col_cnt = max([sum(len(cell_map.get((rk, pk), [])) for pk in par_keys) for rk in rec_keys] + [1])
    max_row_cnt = max([sum(len(cell_map.get((rk, pk), [])) for rk in rec_keys) for pk in par_keys] + [1])

    # 顶部边缘柱条（受体/抗体 Hotspot）
    bar_max_h = 42.0
    for c_idx, rk in enumerate(rec_keys):
        cnt = sum(len(cell_map.get((rk, pk), [])) for pk in par_keys)
        bh = bar_max_h * (cnt / max_col_cnt)
        bx = gx + c_idx * cell + gap * 1.4
        bw = cell - gap * 2.8
        by = gy - 14 - bh
        svg.rect(bx, by, bw, bh, fill=st["chain_a_color"], stroke="none", rx=3, opacity=0.80)
        draw.rounded_rectangle([bx * ss, by * ss, (bx + bw) * ss, (by + bh) * ss], radius=3 * ss, fill=_hex_rgba(st["chain_a_color"], 204))
        if cnt > 0:
            fb = _load_font(9.5 * ss, bold=True)
            svg.text(bx + bw / 2, by - 8, str(cnt), fill=st["subtitle_color"], size=9.2, weight="bold")
            bt = draw.textbbox((0, 0), str(cnt), font=fb)
            draw.text(((bx + bw / 2) * ss - (bt[2] - bt[0]) / 2 - bt[0], (by - 8) * ss - (bt[3] - bt[1]) / 2 - bt[1]), str(cnt), fill=_hex_rgba(st["subtitle_color"]), font=fb)

    # 右侧边缘柱条（伴侣/抗原 Hotspot）
    bar_max_w = 54.0
    for r_idx, pk in enumerate(par_keys):
        cnt = sum(len(cell_map.get((rk, pk), [])) for rk in rec_keys)
        bw = bar_max_w * (cnt / max_row_cnt)
        bx = gx + gw + 14
        by = gy + r_idx * cell + gap * 1.4
        bh = cell - gap * 2.8
        svg.rect(bx, by, bw, bh, fill=st["chain_b_color"], stroke="none", rx=3, opacity=0.80)
        draw.rounded_rectangle([bx * ss, by * ss, (bx + bw) * ss, (by + bh) * ss], radius=3 * ss, fill=_hex_rgba(st["chain_b_color"], 204))
        if cnt > 0:
            fb = _load_font(9.5 * ss, bold=True)
            svg.text(bx + bw + 10, by + bh / 2, str(cnt), fill=st["subtitle_color"], size=9.2, weight="bold", anchor="start")
            bt = draw.textbbox((0, 0), str(cnt), font=fb)
            draw.text(((bx + bw + 7) * ss, (by + bh / 2) * ss - (bt[3] - bt[1]) / 2 - bt[1]), str(cnt), fill=_hex_rgba(st["subtitle_color"]), font=fb)

    # 矩阵单元格
    f_val = _load_font(max(9, int(cell * 0.30)) * ss, bold=True)
    for r_idx, pk in enumerate(par_keys):
        for c_idx, rk in enumerate(rec_keys):
            x = gx + c_idx * cell + gap / 2
            y = gy + r_idx * cell + gap / 2
            w_c = cell - gap
            edges = cell_map.get((rk, pk), [])
            if not edges:
                svg.rect(x, y, w_c, w_c, fill=st["grid_empty"], stroke="none", rx=5)
                draw.rounded_rectangle([x * ss, y * ss, (x + w_c) * ss, (y + w_c) * ss], radius=5 * ss, fill=_hex_rgba(st["grid_empty"]))
                continue
            edges.sort(key=lambda e: (-PRIORITY_ORDER[e["kind"]], e["dist"]))
            prim = edges[0]
            col = _kind_color(prim["kind"], st)
            svg.rect(x, y, w_c, w_c, fill=col, stroke="none", rx=5, opacity=0.92)
            draw.rounded_rectangle([x * ss, y * ss, (x + w_c) * ss, (y + w_c) * ss], radius=5 * ss, fill=_hex_rgba(col, 235))
            # 若存在第二类交互（例如氢键+疏水），右上角绘制副色三角标识
            kinds_u = []
            for e in edges:
                if e["kind"] not in kinds_u:
                    kinds_u.append(e["kind"])
            if len(kinds_u) > 1:
                sec_col = _kind_color(kinds_u[1], st)
                tri = [(x + w_c - 10, y + 1.5), (x + w_c - 1.5, y + 1.5), (x + w_c - 1.5, y + 10)]
                svg.polygon(tri, fill=sec_col, stroke=st["bg"], sw=0.8)
                draw.polygon([(p[0] * ss, p[1] * ss) for p in tri], fill=_hex_rgba(sec_col), outline=_hex_rgba(st["bg"]))
            txt = f"{prim['dist']:.1f}"
            txt_c = "#0F172A" if (prim["kind"] == "hydrophobic" and st["bg"] == "#FFFFFF" and style_id == "okabe_colorblind_2d") or style_id == "blueprint_cyanotype_2d" else "#FFFFFF"
            if style_id == "dark_cover_2d" and prim["kind"] in ("hbond", "hydrophobic"):
                txt_c = "#090D16"
            svg.text(x + w_c / 2, y + w_c / 2, txt, fill=txt_c, size=max(8.5, cell * 0.27), weight="bold")
            bv = draw.textbbox((0, 0), txt, font=f_val)
            draw.text(((x + w_c / 2) * ss - (bv[2] - bv[0]) / 2 - bv[0], (y + w_c / 2) * ss - (bv[3] - bv[1]) / 2 - bv[1]), txt, fill=_hex_rgba(txt_c), font=f_val)

    # 坐标轴标签 + 理化色小圆点
    f_lbl = _load_font(11.0 * ss, bold=True)
    for r_idx, pk in enumerate(par_keys):
        m = data["par_nodes"][pk]
        lbl = _fmt_res(m["resn"], m["resi"], m["chain"], label_fmt if label_fmt != "short" else "chain")
        yc = gy + r_idx * cell + cell / 2
        fc, ec = _pocket_colors(m["resn"], st)
        svg.circle(gx - 12, yc, 4.5, fill=fc, stroke=ec, sw=1.3)
        draw.ellipse([(gx - 16.5) * ss, (yc - 4.5) * ss, (gx - 7.5) * ss, (yc + 4.5) * ss], fill=_hex_rgba(fc), outline=_hex_rgba(ec), width=int(1.3 * ss))
        svg.text(gx - 22, yc, lbl, fill=st["title_color"], size=10.8, weight="bold", anchor="end")
        bb = draw.textbbox((0, 0), lbl, font=f_lbl)
        draw.text(((gx - 22) * ss - (bb[2] - bb[0]), yc * ss - (bb[3] - bb[1]) / 2 - bb[1]), lbl, fill=_hex_rgba(st["title_color"]), font=f_lbl)

    for c_idx, rk in enumerate(rec_keys):
        m = data["rec_nodes"][rk]
        lbl = _fmt_res(m["resn"], m["resi"], m["chain"], label_fmt if label_fmt != "short" else "chain")
        xc = gx + c_idx * cell + cell / 2
        fc, ec = _pocket_colors(m["resn"], st)
        svg.circle(xc, gy + gh + 11, 4.5, fill=fc, stroke=ec, sw=1.3)
        draw.ellipse([(xc - 4.5) * ss, (gy + gh + 6.5) * ss, (xc + 4.5) * ss, (gy + gh + 15.5) * ss], fill=_hex_rgba(fc), outline=_hex_rgba(ec), width=int(1.3 * ss))
        svg.text(xc, gy + gh + 22, lbl, fill=st["title_color"], size=10.5, weight="bold", anchor="end", rotate=-42)
        # Pillow 旋转文字贴图
        bb = draw.textbbox((0, 0), lbl, font=f_lbl)
        tw_p, th_p = bb[2] - bb[0] + 6, bb[3] - bb[1] + 6
        tmp = Image.new("RGBA", (tw_p, th_p), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((3 - bb[0], 3 - bb[1]), lbl, fill=_hex_rgba(st["title_color"]), font=f_lbl)
        rot = tmp.rotate(42, expand=True, resample=Image.Resampling.BICUBIC)
        img.alpha_composite(rot, dest=(int(xc * ss - rot.width + 6 * ss), int((gy + gh + 18) * ss)))

    # 轴标题（顶部 + 左侧竖排对称完整）
    f_ax = _load_font(12 * ss, bold=True)
    top_ax_txt = f"{rec_label}  (Top bars: contact count / hotspot)"
    svg.text(gx + gw / 2, gy - 68, top_ax_txt, fill=st["chain_a_color"], size=11.5, weight="bold")
    ba = draw.textbbox((0, 0), top_ax_txt, font=f_ax)
    draw.text(((gx + gw / 2) * ss - (ba[2] - ba[0]) / 2 - ba[0], (gy - 68) * ss - (ba[3] - ba[1]) / 2 - ba[1]), top_ax_txt, fill=_hex_rgba(st["chain_a_color"]), font=f_ax)
    y_ax_x = max(24.0, gx - 110.0)
    y_ax_y = gy + gh / 2
    svg.text(y_ax_x, y_ax_y, par_label, fill=st["chain_b_color"], size=11.5, weight="bold", anchor="middle", rotate=-90)
    by_b = draw.textbbox((0, 0), par_label, font=f_ax)
    ytmp = Image.new("RGBA", (by_b[2] - by_b[0] + 10, by_b[3] - by_b[1] + 10), (0, 0, 0, 0))
    ImageDraw.Draw(ytmp).text((5 - by_b[0], 5 - by_b[1]), par_label, fill=_hex_rgba(st["chain_b_color"]), font=f_ax)
    yrot = ytmp.rotate(90, expand=True, resample=Image.Resampling.BICUBIC)
    img.alpha_composite(yrot, dest=(int(y_ax_x * ss - yrot.width / 2), int(y_ax_y * ss - yrot.height / 2)))

    # 底部图例
    ly = H - 26
    leg_items = [("Salt bridge", st["saltbridge_color"]), ("H-bond", st["hbond_color"]), ("π–π stacking", st["pi_stack_color"]), ("Hydrophobic", st["hydrophobic_color"]), ("Corner = 2nd type", st["subtitle_color"])]
    tw = min(W - 80, 760)
    sx = (W - tw) / 2
    f_lg = _load_font(10.5 * ss, bold=False)
    for i, (lbl, col) in enumerate(leg_items):
        px = sx + i * (tw / len(leg_items))
        if i < 4:
            svg.rect(px, ly - 6, 13, 12, fill=col, rx=3)
            draw.rounded_rectangle([px * ss, (ly - 6) * ss, (px + 13) * ss, (ly + 6) * ss], radius=3 * ss, fill=_hex_rgba(col))
        else:
            svg.polygon([(px, ly - 6), (px + 12, ly - 6), (px + 12, ly + 6)], fill=col)
            draw.polygon([(px * ss, (ly - 6) * ss), ((px + 12) * ss, (ly - 6) * ss), ((px + 12) * ss, (ly + 6) * ss)], fill=_hex_rgba(col))
        svg.text(px + 18, ly, lbl, fill=st["subtitle_color"], size=10.3, anchor="start")
        bl = draw.textbbox((0, 0), lbl, font=f_lg)
        draw.text(((px + 18) * ss, ly * ss - (bl[3] - bl[1]) / 2 - bl[1]), lbl, fill=_hex_rgba(st["subtitle_color"]), font=f_lg)

    final_img = img.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(str(out_png), dpi=(240, 240))
    out_svg.write_text(svg.finish(), encoding="utf-8")
    return {"mode": "contact_map", "style_2d": style_id, "rows": nr, "cols": nc, "edges": len(data["edges"]), "png": str(out_png), "svg": str(out_svg)}


def _draw_chord_2d(data: Dict, style_id: str, st: Dict, title: str, label_fmt: str, rec_label: str, par_label: str, W: int, H: int, out_png: Path, out_svg: Path) -> Dict:
    """环形弦图（Circular Chord Diagram）：左半环受体/抗体，右半环多肽/抗原/伴侣。"""
    ss = 2
    rec_cnt = {k: 0 for k in data["rec_nodes"]}
    par_cnt = {k: 0 for k in data["par_nodes"]}
    for e in data["edges"]:
        rec_cnt[e["rec"]] += 1
        par_cnt[e["par"]] += 1
    rec_keys = sorted(rec_cnt, key=lambda k: (-rec_cnt[k], data["rec_nodes"][k]["chain"], _int_resi(data["rec_nodes"][k]["resi"])))[:14]
    par_keys = sorted(par_cnt, key=lambda k: (-par_cnt[k], data["par_nodes"][k]["chain"], _int_resi(data["par_nodes"][k]["resi"])))[:14]
    rec_keys.sort(key=lambda k: (data["rec_nodes"][k]["chain"], _int_resi(data["rec_nodes"][k]["resi"])))
    par_keys.sort(key=lambda k: (data["par_nodes"][k]["chain"], _int_resi(data["par_nodes"][k]["resi"])))

    keep_r, keep_p = set(rec_keys), set(par_keys)
    edges = [e for e in data["edges"] if e["rec"] in keep_r and e["par"] in keep_p]

    img = Image.new("RGBA", (W * ss, H * ss), _hex_rgba(st["bg"]))
    draw = ImageDraw.Draw(img, "RGBA")
    svg = _SvgCanvas(W, H, st["bg"], st["card_border"])
    draw.rounded_rectangle([2, 2, W * ss - 2, H * ss - 2], radius=14 * ss, outline=_hex_rgba(st["card_border"]), width=int(1.6 * ss))
    _draw_title(draw, svg, title, f"Circular Interface Chord Diagram · {len(rec_keys)} vs {len(par_keys)} residues", st, W, ss)

    cx, cy = W / 2, H / 2 + 12
    R_out, R_in, R_prop = 236.0, 213.0, 203.0

    # 左半圆（受体：106° -> 254°），右半圆（伴侣：-74° -> 74°）
    def assign_arcs(keys, start_deg, end_deg):
        pos = {}
        n = len(keys)
        if n == 0:
            return pos
        span = end_deg - start_deg
        step = span / n
        for idx, k in enumerate(keys):
            a0 = start_deg + idx * step + 1.1
            a1 = start_deg + (idx + 1) * step - 1.1
            pos[k] = (a0, a1, (a0 + a1) / 2)
        return pos

    arc_r = assign_arcs(rec_keys, 108, 252)
    arc_p = assign_arcs(par_keys, -72, 72)

    def arc_ring_poly(a0_deg, a1_deg, r1, r2, segs=10):
        outer = [(cx + r2 * math.cos(math.radians(a0_deg + (a1_deg - a0_deg) * s / segs)), cy + r2 * math.sin(math.radians(a0_deg + (a1_deg - a0_deg) * s / segs))) for s in range(segs + 1)]
        inner = [(cx + r1 * math.cos(math.radians(a1_deg - (a1_deg - a0_deg) * s / segs)), cy + r1 * math.sin(math.radians(a1_deg - (a1_deg - a0_deg) * s / segs))) for s in range(segs + 1)]
        return outer + inner

    # 先画底层淡色弧（疏水 -> 氢键 -> π-π -> 盐桥）
    edges.sort(key=lambda e: PRIORITY_ORDER[e["kind"]])
    for e in edges:
        ar = arc_r[e["rec"]][2]
        ap = arc_p[e["par"]][2]
        p0 = (cx + (R_prop - 4) * math.cos(math.radians(ar)), cy + (R_prop - 4) * math.sin(math.radians(ar)))
        p1 = (cx + (R_prop - 4) * math.cos(math.radians(ap)), cy + (R_prop - 4) * math.sin(math.radians(ap)))
        col = _kind_color(e["kind"], st)
        op = 0.28 if e["kind"] == "hydrophobic" else (0.72 if e["kind"] == "saltbridge" else 0.56)
        sw = 4.2 if e["kind"] == "saltbridge" else (2.8 if e["kind"] in ("hbond", "pi_stack") else 1.9)
        svg.path(f"M {p0[0]:.1f} {p0[1]:.1f} Q {cx:.1f} {cy:.1f}, {p1[0]:.1f} {p1[1]:.1f}", stroke=col, sw=sw, opacity=op)
        pts_q = [((1 - t / 24) ** 2 * p0[0] + 2 * (1 - t / 24) * (t / 24) * cx + (t / 24) ** 2 * p1[0], (1 - t / 24) ** 2 * p0[1] + 2 * (1 - t / 24) * (t / 24) * cy + (t / 24) ** 2 * p1[1]) for t in range(25)]
        draw.line([(p[0] * ss, p[1] * ss) for p in pts_q], fill=_hex_rgba(col, int(op * 255)), width=int(sw * ss), joint="curve")

    # 绘制外环链色段 + 内缘理化色段 + 放射状水平可读标签
    f_lbl = _load_font(10.8 * ss, bold=True)
    for keys, arcs, nodes, base_col, is_left in [(rec_keys, arc_r, data["rec_nodes"], st["chain_a_color"], True), (par_keys, arc_p, data["par_nodes"], st["chain_b_color"], False)]:
        chains_seen = sorted({nodes[k]["chain"] for k in keys})
        for k in keys:
            a0, a1, am = arcs[k]
            m = nodes[k]
            c_col = base_col if (not is_left or len(chains_seen) <= 1 or m["chain"] == chains_seen[0]) else st["chain_c_color"]
            poly_out = arc_ring_poly(a0, a1, R_in, R_out)
            svg.polygon(poly_out, fill=c_col, stroke=st["bg"], sw=0.8)
            draw.polygon([(p[0] * ss, p[1] * ss) for p in poly_out], fill=_hex_rgba(c_col), outline=_hex_rgba(st["bg"]))
            fc, ec = _pocket_colors(m["resn"], st)
            poly_in = arc_ring_poly(a0, a1, R_prop, R_in - 3)
            svg.polygon(poly_in, fill=ec, stroke="none")
            draw.polygon([(p[0] * ss, p[1] * ss) for p in poly_in], fill=_hex_rgba(ec))
            # 放射状外侧文字
            rad = R_out + 16
            lx, ly = cx + rad * math.cos(math.radians(am)), cy + rad * math.sin(math.radians(am))
            lbl = _fmt_res(m["resn"], m["resi"], m["chain"], label_fmt if label_fmt != "short" else ("chain" if len(chains_seen) > 1 else "short"))
            anc = "end" if is_left else "start"
            svg.text(lx, ly, lbl, fill=st["title_color"], size=10.8, weight="bold", anchor=anc)
            bb = draw.textbbox((0, 0), lbl, font=f_lbl)
            tx = (lx * ss - (bb[2] - bb[0])) if is_left else lx * ss
            draw.text((tx, ly * ss - (bb[3] - bb[1]) / 2 - bb[1]), lbl, fill=_hex_rgba(st["title_color"]), font=f_lbl)

    # 左右半环大标题（紧贴扇区上方更紧凑对称）
    f_side = _load_font(12.5 * ss, bold=True)
    for txt, tx, col in [(rec_label, 232, st["chain_a_color"]), (par_label, W - 232, st["chain_b_color"])]:
        svg.text(tx, 96, txt, fill=col, size=12.5, weight="bold")
        bs = draw.textbbox((0, 0), txt, font=f_side)
        draw.text((tx * ss - (bs[2] - bs[0]) / 2 - bs[0], 96 * ss - (bs[3] - bs[1]) / 2 - bs[1]), txt, fill=_hex_rgba(col), font=f_side)

    # 底部图例
    ly = H - 28
    leg_items = [("H-bond", st["hbond_color"]), ("Salt bridge", st["saltbridge_color"]), ("π–π stacking", st["pi_stack_color"]), ("Hydrophobic", st["hydrophobic_color"])]
    tw = min(W - 80, 620)
    sx = (W - tw) / 2
    f_lg = _load_font(10.8 * ss, bold=False)
    for i, (lbl, col) in enumerate(leg_items):
        px = sx + i * (tw / len(leg_items))
        svg.line(px, ly, px + 26, ly, stroke=col, sw=3.2)
        draw.line([(px * ss, ly * ss), ((px + 26) * ss, ly * ss)], fill=_hex_rgba(col), width=int(3.2 * ss))
        svg.text(px + 33, ly, lbl, fill=st["subtitle_color"], size=10.5, anchor="start")
        bl = draw.textbbox((0, 0), lbl, font=f_lg)
        draw.text(((px + 33) * ss, ly * ss - (bl[3] - bl[1]) / 2 - bl[1]), lbl, fill=_hex_rgba(st["subtitle_color"]), font=f_lg)

    final_img = img.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(str(out_png), dpi=(240, 240))
    out_svg.write_text(svg.finish(), encoding="utf-8")
    return {"mode": "chord", "style_2d": style_id, "rec": len(rec_keys), "par": len(par_keys), "edges": len(edges), "png": str(out_png), "svg": str(out_svg)}


def _draw_chem_residues_2d(data: Dict, style_id: str, st: Dict, title: str, label_fmt: str, rec_label: str, par_label: str, W: int, H: int, out_png: Path, out_svg: Path) -> Dict:
    """RDKit 真实氨基酸 2D 化学结构对向展开图（类 LigPlot+ / DimPlot），彻底告别方框流程图！"""
    if not HAS_RDKIT:
        return _draw_contact_map_2d(data, style_id, st, title, label_fmt, rec_label, par_label, W, H, out_png, out_svg)

    ss = 2
    pal = _rdkit_palette(style_id, st)

    # 筛选最核心的 ≤5 个受体残基与 ≤5 个多肽/伴侣残基（强交互优先）
    r_score = {k: 0.0 for k in data["rec_nodes"]}
    p_score = {k: 0.0 for k in data["par_nodes"]}
    for e in data["edges"]:
        w = PRIORITY_ORDER[e["kind"]] * 3.0 + (4.5 - e["dist"])
        r_score[e["rec"]] += w
        p_score[e["par"]] += w
    top_r = sorted(r_score, key=lambda k: -r_score[k])[:5]
    top_p = sorted(p_score, key=lambda k: -p_score[k])[:5]
    top_r.sort(key=lambda k: (data["rec_nodes"][k]["chain"], _int_resi(data["rec_nodes"][k]["resi"])))
    top_p.sort(key=lambda k: (data["par_nodes"][k]["chain"], _int_resi(data["par_nodes"][k]["resi"])))

    keep_edges = [e for e in data["edges"] if e["rec"] in set(top_r) and e["par"] in set(top_p)]

    img = Image.new("RGBA", (W * ss, H * ss), _hex_rgba(st["bg"]))
    draw = ImageDraw.Draw(img, "RGBA")
    svg = _SvgCanvas(W, H, st["bg"], st["card_border"])
    draw.rounded_rectangle([2, 2, W * ss - 2, H * ss - 2], radius=14 * ss, outline=_hex_rgba(st["card_border"]), width=int(1.6 * ss))
    _draw_title(draw, svg, title, f"RDKit Chemical Residue Interface (DimPlot Style) · {len(top_r)} vs {len(top_p)} key residues", st, W, ss)

    # 中央优雅水平界面分界虚线
    mid_y = H / 2 + 6
    svg.line(48, mid_y, W - 48, mid_y, stroke=st["ribbon_divider"], sw=1.6, dash="7,6", opacity=0.75)
    _draw_dashed_poly(draw, [(48 * ss, mid_y * ss), ((W - 48) * ss, mid_y * ss)], _hex_rgba(st["ribbon_divider"], 190), width=int(1.6 * ss), dash=8 * ss, gap=6 * ss)

    f_band = _load_font(11.5 * ss, bold=True)
    for txt, yy, col in [(f"▲ {rec_label}", mid_y - 16, st["chain_a_color"]), (f"▼ {par_label}", mid_y + 16, st["chain_b_color"])]:
        svg.text(54, yy, txt, fill=col, size=11.0, weight="bold", anchor="start")
        draw.text((54 * ss, (yy - 7) * ss), txt, fill=_hex_rgba(col), font=f_band)

    # 检测每个残基是否参与了主链氢键（N / O / OXT），若是则使用包含肽键主链的 RDKit 结构并标注 (bb)
    bb_hbond_atoms: Dict[str, str] = {}
    for e in keep_edges:
        if e["kind"] == "hbond":
            if e.get("ratom_name") in ("O", "OXT", "N"):
                bb_hbond_atoms[e["rec"]] = "O" if e["ratom_name"] in ("O", "OXT") else "N"
            if e.get("patom_name") in ("O", "OXT", "N"):
                bb_hbond_atoms[e["par"]] = "O" if e["patom_name"] in ("O", "OXT") else "N"

    def render_aa_slot(resn: str, cx: float, cy: float, is_top: bool, slot_w: int = 148, slot_h: int = 148, bb_atom: str = "") -> Dict[str, Tuple[float, float]]:
        smi, target_kind = AA_CHEM_SMILES.get(resn.upper(), ("CC", "C"))
        if bb_atom:
            # 用完整简洁肽主链单元 NH-CH(R)-C(=O) 呈现主链氢键来源，杜绝“碳原子连氢键”错误！
            smi_bb = f"NC({smi})C=O" if resn.upper() != "PRO" else "O=CC1CCCN1"
            mol = Chem.MolFromSmiles(smi_bb) or Chem.MolFromSmiles(smi)
        else:
            mol = Chem.MolFromSmiles(smi)
        AllChem.Compute2DCoords(mol)
        ox, oy = int(cx - slot_w / 2), int(cy - slot_h / 2)

        cd = rdMolDraw2D.MolDraw2DCairo(slot_w * ss, slot_h * ss)
        co = cd.drawOptions()
        co.clearBackground = False
        co.bondLineWidth = 2.4
        co.padding = 0.18
        co.minFontSize = 15
        co.maxFontSize = 23
        co.updateAtomPalette(pal)
        cd.DrawMolecule(mol)
        cd.FinishDrawing()
        img.alpha_composite(Image.open(io.BytesIO(cd.GetDrawingText())).convert("RGBA"), dest=(ox * ss, oy * ss))

        sd = rdMolDraw2D.MolDraw2DSVG(slot_w, slot_h)
        so = sd.drawOptions()
        so.clearBackground = False
        so.bondLineWidth = 2.0
        so.padding = 0.18
        so.minFontSize = 9
        so.maxFontSize = 13
        so.updateAtomPalette(pal)
        sd.DrawMolecule(mol)
        sd.FinishDrawing()
        svg.raw(f'<g transform="translate({ox},{oy})">{_extract_svg_inner(sd.GetDrawingText())}</g>')

        cands = []
        for idx in range(mol.GetNumAtoms()):
            sym = mol.GetAtomWithIdx(idx).GetSymbol()
            pt = sd.GetDrawCoords(idx)
            cands.append((sym, ox + float(pt.x), oy + float(pt.y)))

        def pick(sym_need: str):
            if sym_need == "RING":
                ring_pts = [(c[1], c[2]) for c in cands if c[0] in ("C", "N")]
                return (float(np.mean([p[0] for p in ring_pts])), float(np.mean([p[1] for p in ring_pts])))
            pool = [c for c in cands if c[0] == sym_need] or cands
            best = max(pool, key=lambda c: c[2]) if is_top else min(pool, key=lambda c: c[2])
            return (best[1], best[2])

        return {
            "O": pick("O"),
            "N": pick("N"),
            "RING": pick("RING"),
            "DEFAULT": pick(bb_atom if bb_atom else target_kind),
            "C": pick("C"),
        }

    def place_row(keys: List[str], cy: float, is_top: bool) -> Dict[str, Dict]:
        anchors = {}
        n = len(keys)
        if n == 0:
            return anchors
        usable_w = W - 210
        step = usable_w / max(n, 1)
        sx = 135 + step / 2
        f_nm = _load_font(12 * ss, bold=True)
        for i, k in enumerate(keys):
            cx = sx + i * step
            m = data["rec_nodes"][k] if is_top else data["par_nodes"][k]
            bb_a = bb_hbond_atoms.get(k, "")
            pts_map = render_aa_slot(m["resn"], cx, cy, is_top, slot_w=min(156, int(step * 0.94)), slot_h=144, bb_atom=bb_a)
            anchors[k] = {"pts": pts_map, "cx": cx, "cy": cy, "bb": bool(bb_a)}
            ly = cy - 92 if is_top else cy + 90
            fc, ec = _pocket_colors(m["resn"], st)
            lbl = _fmt_res(m["resn"], m["resi"], m["chain"], label_fmt) + (" (bb)" if bb_a else "")
            svg.circle(cx - 38, ly, 4.8, fill=fc, stroke=ec, sw=1.4)
            draw.ellipse([(cx - 42.8) * ss, (ly - 4.8) * ss, (cx - 33.2) * ss, (ly + 4.8) * ss], fill=_hex_rgba(fc), outline=_hex_rgba(ec), width=int(1.4 * ss))
            svg.text(cx - 28, ly, lbl, fill=st["title_color"], size=11.6, weight="bold", anchor="start")
            bl = draw.textbbox((0, 0), lbl, font=f_nm)
            draw.text(((cx - 28) * ss, ly * ss - (bl[3] - bl[1]) / 2 - bl[1]), lbl, fill=_hex_rgba(st["title_color"]), font=f_nm)
        return anchors

    anc_r = place_row(top_r, 198.0, is_top=True)
    anc_p = place_row(top_p, H - 196.0, is_top=False)

    def _edge_anchor(entry: Dict, atom_name: str, kind: str) -> Tuple[float, float]:
        pm = entry["pts"]
        if kind == "pi_stack":
            return pm["RING"]
        if atom_name in ("O", "OXT", "OD1", "OD2", "OE1", "OE2", "OG", "OG1", "OH"):
            return pm["O"]
        if atom_name in ("N", "NE", "NE1", "NE2", "ND1", "ND2", "NH1", "NH2", "NZ"):
            return pm["N"]
        return pm["DEFAULT"]

    hydro_r, hydro_p = set(), set()
    for e in sorted(keep_edges, key=lambda x: PRIORITY_ORDER[x["kind"]]):
        if e["kind"] == "hydrophobic":
            hydro_r.add(e["rec"])
            hydro_p.add(e["par"])
            continue
        ax1, ay1 = _edge_anchor(anc_r[e["rec"]], e.get("ratom_name", ""), e["kind"])
        ax2, ay2 = _edge_anchor(anc_p[e["par"]], e.get("patom_name", ""), e["kind"])
        col = _kind_color(e["kind"], st)
        if e["kind"] == "hbond":
            svg.line(ax1, ay1, ax2, ay2, stroke=col, sw=2.1, dash="5,4")
            _draw_dashed_poly(draw, [(ax1 * ss, ay1 * ss), (ax2 * ss, ay2 * ss)], _hex_rgba(col), width=int(2.1 * ss), dash=6 * ss, gap=4 * ss)
        elif e["kind"] == "saltbridge":
            mx, my = (ax1 + ax2) / 2, (ay1 + ay2) / 2
            svg.line(ax1, ay1, mx, my, stroke=st["saltbridge_color"], sw=2.9)
            svg.line(mx, my, ax2, ay2, stroke=st["saltbridge_alt"], sw=2.9)
            draw.line([(ax1 * ss, ay1 * ss), (mx * ss, my * ss)], fill=_hex_rgba(st["saltbridge_color"]), width=int(2.9 * ss))
            draw.line([(mx * ss, my * ss), (ax2 * ss, ay2 * ss)], fill=_hex_rgba(st["saltbridge_alt"]), width=int(2.9 * ss))
        else:  # pi_stack
            svg.line(ax1, ay1, ax2, ay2, stroke=col, sw=2.2, dash="3,4")
            _draw_dashed_poly(draw, [(ax1 * ss, ay1 * ss), (ax2 * ss, ay2 * ss)], _hex_rgba(col), width=int(2.2 * ss), dash=4 * ss, gap=4 * ss)
            for px, py in [(ax1, ay1), (ax2, ay2)]:
                svg.circle(px, py, 4.5, fill=st["bg"], stroke=col, sw=1.8)
                draw.ellipse([(px - 4.5) * ss, (py - 4.5) * ss, (px + 4.5) * ss, (py + 4.5) * ss], fill=_hex_rgba(st["bg"]), outline=_hex_rgba(col), width=int(1.8 * ss))
        t_pos = 0.42 + (hash((e["rec"], e["par"])) % 3) * 0.09
        lx = ax1 + (ax2 - ax1) * t_pos
        ly = ay1 + (ay2 - ay1) * t_pos
        _draw_halo_text(draw, svg, lx, ly, f"{e['dist']:.1f} Å", col, st["bg"], ss, size=10.5, bold=True)

    for rk in hydro_r:
        cx, cy = anc_r[rk]["cx"], anc_r[rk]["cy"]
        # 若该残基同时有主链氢键，疏水睫毛弧轻轻偏向外上/外侧避免交叉
        ang_h = 130 if anc_r[rk]["bb"] else 90
        _draw_eyelash_arc(draw, svg, cx, cy + 16, 48, ang_h, 76, st["eyelash_color"], ss, spikes=6, spike_len=6.0)
    for pk in hydro_p:
        cx, cy = anc_p[pk]["cx"], anc_p[pk]["cy"]
        ang_h = 230 if anc_p[pk]["bb"] else 270
        _draw_eyelash_arc(draw, svg, cx, cy - 16, 48, ang_h, 76, st["eyelash_color"], ss, spikes=6, spike_len=6.0)

    # 底部图例
    ly = H - 28
    items = [("H-bond", st["hbond_color"]), ("Salt bridge", st["saltbridge_color"]), ("π–π stacking", st["pi_stack_color"]), ("Hydrophobic arc", st["eyelash_color"])]
    tw = min(W - 80, 680)
    sx = (W - tw) / 2
    f_lg = _load_font(10.8 * ss, bold=False)
    for i, (lbl, col) in enumerate(items):
        px = sx + i * (tw / len(items))
        if i < 3:
            svg.line(px, ly, px + 26, ly, stroke=col, sw=2.4, dash=("5,3" if i != 1 else ""))
            draw.line([(px * ss, ly * ss), ((px + 26) * ss, ly * ss)], fill=_hex_rgba(col), width=int(2.4 * ss))
        else:
            _draw_eyelash_arc(draw, svg, px + 13, ly + 8, 12, 270, 120, col, ss, spikes=4, spike_len=4.5)
        svg.text(px + 33, ly, lbl, fill=st["subtitle_color"], size=10.5, anchor="start")
        bl = draw.textbbox((0, 0), lbl, font=f_lg)
        draw.text(((px + 33) * ss, ly * ss - (bl[3] - bl[1]) / 2 - bl[1]), lbl, fill=_hex_rgba(st["subtitle_color"]), font=f_lg)

    final_img = img.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(str(out_png), dpi=(240, 240))
    out_svg.write_text(svg.finish(), encoding="utf-8")
    return {"mode": "chem_res", "style_2d": style_id, "top_r": len(top_r), "top_p": len(top_p), "edges": len(keep_edges), "png": str(out_png), "svg": str(out_svg)}


def generate_2d_diagram(
    cmd,
    complex_info: Dict,
    out_png: Path,
    out_svg: Path,
    style_2d_id: str = "nature_crisp_2d",
    title: Optional[str] = None,
    label_format: str = "short",
    mode_2d: str = "auto",
    width: int = 1000,
    height: int = 750,
) -> Dict:
    skill_root = Path(__file__).resolve().parent.parent
    styles_2d = json.loads((skill_root / "config" / "styles_2d.json").read_text(encoding="utf-8"))["styles"]
    if style_2d_id not in styles_2d:
        style_2d_id = "nature_crisp_2d"
    st = styles_2d[style_2d_id]

    ctype = complex_info.get("complex_type", "ppi")
    is_ligand = (ctype == "ligand")
    rec_sel = complex_info["receptor_sel"]
    par_sel = complex_info["partner_sel"]

    if mode_2d == "auto" or not mode_2d:
        if is_ligand:
            mode_2d = "ligplot" if style_2d_id == "jmc_ligplot_2d" else "maestro"
        elif ctype == "peptide":
            mode_2d = "chem_res"
        else:
            mode_2d = "contact_map"

    if ctype == "antibody":
        rec_label, par_label = "Antibody (H/L)", "Antigen"
    elif ctype == "peptide":
        rec_label, par_label = "Receptor", "Peptide"
    else:
        rec_label, par_label = "Partner A", "Partner B"

    data = _extract_interactions_data(cmd, rec_sel, par_sel, is_ligand=is_ligand)
    plot_title = title or f"{ctype.upper()} · {st['name_en']}"

    if is_ligand and mode_2d in ("maestro", "ligplot"):
        return _draw_ligand_pocket_2d(cmd, par_sel, data, style_2d_id, st, mode_2d, plot_title, label_format, width, height, out_png, out_svg)
    if mode_2d == "chord":
        return _draw_chord_2d(data, style_2d_id, st, plot_title, label_format, rec_label, par_label, width, height, out_png, out_svg)
    if mode_2d == "chem_res":
        return _draw_chem_residues_2d(data, style_2d_id, st, plot_title, label_format, rec_label, par_label, width, height, out_png, out_svg)
    return _draw_contact_map_2d(data, style_2d_id, st, plot_title, label_format, rec_label, par_label, width, height, out_png, out_svg)
