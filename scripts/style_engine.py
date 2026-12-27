# -*- coding: utf-8 -*-
"""
核心 PyMOL 风格引擎：
- 读取 config/styles.json 与 config/palettes.json
- 兼容 PyMOL 3.0.3 Incentive & 3.1.0 Open Source
- 智能相机朝向：确保结合伴侣/配体正面朝向观众，不藏在受体背面
- 完整记录 pml_commands，保证导出 .pml 可独立复现
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import json
import math

from yrb_color import apply_yrb
from electrostatic import apply_electrostatics
from interactions import apply_overlays, find_hotspot_residues, color_heteroatoms


def _hex_to_rgb(hex_str: str) -> Tuple[float, float, float]:
    h = hex_str.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _is_dark_hex(hex_str: str) -> bool:
    r, g, b = _hex_to_rgb(hex_str)
    return (0.299 * r + 0.587 * g + 0.114 * b) < 0.35


def _vec_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _vec_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _vec_scale(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def _vec_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vec_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _vec_norm(a):
    l = math.sqrt(_vec_dot(a, a))
    if l < 1e-8:
        return (0.0, 0.0, 1.0)
    return (a[0] / l, a[1] / l, a[2] / l)


def _selection_centroid(cmd, sel: str) -> Tuple[float, float, float]:
    model = cmd.get_model(sel)
    if not model.atom:
        return (0.0, 0.0, 0.0)
    n = len(model.atom)
    return (
        sum(a.coord[0] for a in model.atom) / n,
        sum(a.coord[1] for a in model.atom) / n,
        sum(a.coord[2] for a in model.atom) / n,
    )


def _basis_from_forward(forward: Tuple[float, float, float]) -> Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]]:
    """
    构造 PyMOL set_view 所需的 3x3 相机正交基（行存储：[right, up, back]）：
    相机沿 -back（即 -forward_to_cam）看向目标点，故 z 轴 = forward（从目标指向相机）。
    """
    z_axis = _vec_norm(forward)
    ref_up = (0.0, 1.0, 0.0) if abs(z_axis[1]) < 0.85 else (1.0, 0.0, 0.0)
    x_axis = _vec_norm(_vec_cross(ref_up, z_axis))
    y_axis = _vec_norm(_vec_cross(z_axis, x_axis))
    return x_axis, y_axis, z_axis


def _orient_and_zoom(
    cmd,
    zoom_sel: str,
    target: Tuple[float, float, float],
    from_dir: Tuple[float, float, float],
    buffer: float = 2.8,
    slab_half: Optional[float] = None,
) -> List[float]:
    """先将相机旋转到指定观测方向，再用 PyMOL 内置 zoom(complete=1) 保证永不裁边！"""
    x_ax, y_ax, z_ax = _basis_from_forward(from_dir)
    view = [
        x_ax[0], y_ax[0], z_ax[0],
        x_ax[1], y_ax[1], z_ax[1],
        x_ax[2], y_ax[2], z_ax[2],
        0.0, 0.0, -80.0,
        target[0], target[1], target[2],
        1.0, 260.0,
        -20.0,
    ]
    cmd.set_view(view)
    cmd.zoom(zoom_sel, buffer=buffer, complete=1)
    if slab_half is not None:
        cmd.center(zoom_sel)
        cur = list(cmd.get_view())
        # 以相机到中心的实际距离设置安全前/后裁剪面
        dist = abs(cur[11])
        cur[15] = max(1.0, dist - slab_half)
        cur[16] = dist + slab_half
        cmd.set_view(cur)
    return list(cmd.get_view())


def _extent_radius(cmd, sel: str, center: Tuple[float, float, float]) -> float:
    model = cmd.get_model(sel)
    if not model.atom:
        return 15.0
    max_d2 = max(
        (a.coord[0] - center[0]) ** 2 + (a.coord[1] - center[1]) ** 2 + (a.coord[2] - center[2]) ** 2
        for a in model.atom
    )
    return max(8.0, math.sqrt(max_d2))


def load_configs(skill_root: Path) -> Tuple[Dict, Dict, Dict]:
    styles = json.loads((skill_root / "config" / "styles.json").read_text(encoding="utf-8"))
    palettes = json.loads((skill_root / "config" / "palettes.json").read_text(encoding="utf-8"))
    layouts = json.loads((skill_root / "config" / "layouts.json").read_text(encoding="utf-8"))
    return styles, palettes, layouts


def safe_set_settings(cmd, settings: Dict, pml_log: Optional[list] = None) -> List[str]:
    """容错应用 PyMOL 全局 settings，记录当前版本不支持的项。"""
    skipped: List[str] = []
    for k, v in settings.items():
        try:
            cmd.set(k, v)
            if pml_log is not None:
                if isinstance(v, str):
                    pml_log.append(f"set {k}, {v}")
                else:
                    pml_log.append(f"set {k}, {v}")
        except Exception:
            skipped.append(k)
    return skipped


def register_palette(cmd, roles: Dict[str, str], pml_log: Optional[list] = None) -> Dict[str, str]:
    """将配色板 Hex 批量注册为 PyMOL 命名颜色 role_*。"""
    cmap: Dict[str, str] = {}
    for role, hex_code in roles.items():
        if not isinstance(hex_code, str) or not hex_code.startswith("#"):
            continue
        cname = f"pal_{role}"
        rgb = _hex_to_rgb(hex_code)
        cmd.set_color(cname, list(rgb))
        cmap[role] = cname
        if pml_log is not None:
            pml_log.append(f"set_color {cname}, [{rgb[0]:.4f}, {rgb[1]:.4f}, {rgb[2]:.4f}]")
    return cmap


EISENBERG_SCALE = {
    "ILE": 1.38, "PHE": 1.19, "VAL": 1.08, "LEU": 1.06, "TRP": 0.81,
    "MET": 0.64, "ALA": 0.62, "GLY": 0.48, "CYS": 0.29, "TYR": 0.26,
    "PRO": 0.12, "THR": -0.05, "SER": -0.18, "HIS": -0.40, "GLU": -0.74,
    "ASN": -0.78, "GLN": -0.85, "ASP": -0.90, "LYS": -1.50, "ARG": -2.53,
}


def apply_hydrophobicity_eisenberg(cmd, selection: str, pml_log: Optional[list] = None) -> Dict:
    """内置 Eisenberg (1984) 疏水性标度表面着色：青蓝(亲水) -> 纯白 -> 暖橙(疏水)。"""
    cols = {
        "hyd_phi": "#2B7BBA",
        "hyd_mid": "#F5F5F7",
        "hyd_pho": "#E67E22",
    }
    for cn, hx in cols.items():
        rgb = _hex_to_rgb(hx)
        cmd.set_color(cn, list(rgb))
        if pml_log is not None:
            pml_log.append(f"set_color {cn}, [{rgb[0]:.4f}, {rgb[1]:.4f}, {rgb[2]:.4f}]")
    cmd.alter(selection, "b=0.0")
    for resn, val in EISENBERG_SCALE.items():
        cmd.alter(f"({selection}) and resn {resn}", f"b={val}")
    cmd.rebuild()
    cmd.spectrum("b", "hyd_phi hyd_mid hyd_pho", selection=selection, minimum=-1.6, maximum=1.35)
    if pml_log is not None:
        pml_log.append(f"spectrum b, hyd_phi hyd_mid hyd_pho, {selection}, minimum=-1.6, maximum=1.35")
    return {"scale": "eisenberg_1984", "min": -1.6, "max": 1.35}


def apply_pastel_rainbow(cmd, selection: str, pml_log: Optional[list] = None) -> Dict:
    """定制低饱和 N->C 拓扑彩虹渐变（靛蓝 -> 天青 -> 薄荷 -> 柔黄 -> 珊瑚橙）。"""
    stops = [
        ("pr_1", "#4F6D9A"),
        ("pr_2", "#6CA6C1"),
        ("pr_3", "#8EC5A5"),
        ("pr_4", "#E9D48A"),
        ("pr_5", "#E07A5F"),
    ]
    for cn, hx in stops:
        rgb = _hex_to_rgb(hx)
        cmd.set_color(cn, list(rgb))
        if pml_log is not None:
            pml_log.append(f"set_color {cn}, [{rgb[0]:.4f}, {rgb[1]:.4f}, {rgb[2]:.4f}]")
    pal = " ".join(cn for cn, _ in stops)
    cmd.spectrum("count", pal, selection=selection)
    if pml_log is not None:
        pml_log.append(f"spectrum count, {pal}, {selection}")
    return {"mode": "pastel_rainbow"}


def apply_putty_bfactor(cmd, selection: str, pml_log: Optional[list] = None) -> Dict:
    """用管体粗细与低饱和蓝->青->黄->红颜色双编码 B-factor / RMSF。"""
    model = cmd.get_model(f"({selection}) and name CA")
    if not model.atom:
        model = cmd.get_model(selection)
    bvals = [a.b for a in model.atom] if model.atom else [20.0]
    bmin, bmax = min(bvals), max(bvals)
    stops = [
        ("pt_1", "#2B5B84"),
        ("pt_2", "#4DBBD5"),
        ("pt_3", "#F0D264"),
        ("pt_4", "#D9534F"),
    ]
    for cn, hx in stops:
        rgb = _hex_to_rgb(hx)
        cmd.set_color(cn, list(rgb))
        if pml_log is not None:
            pml_log.append(f"set_color {cn}, [{rgb[0]:.4f}, {rgb[1]:.4f}, {rgb[2]:.4f}]")
    pal = " ".join(cn for cn, _ in stops)
    cmd.spectrum("b", pal, selection=selection, minimum=bmin, maximum=bmax)
    if pml_log is not None:
        pml_log.append(f"spectrum b, {pal}, {selection}, minimum={bmin:.2f}, maximum={bmax:.2f}")
    return {"mode": "putty_bfactor", "b_min": round(bmin, 2), "b_max": round(bmax, 2)}


def apply_plddt_or_bfactor_coloring(cmd, selection: str, pml_log: Optional[list] = None) -> Dict:
    """智能判断 B-factor 是否为 AlphaFold pLDDT（0-1 或 0-100），并应用官方四段色。"""
    model = cmd.get_model(f"({selection}) and name CA")
    if not model.atom:
        model = cmd.get_model(selection)
    bvals = [a.b for a in model.atom] if model.atom else [50.0]
    bmin, bmax = min(bvals), max(bvals)

    # 注册官方 AlphaFold 色
    af_colors = {
        "af_vhigh": "#0053D6",  # >90
        "af_conf": "#65CBF3",   # 70-90
        "af_low": "#FFDB13",    # 50-70
        "af_vlow": "#FF7D45",   # <50
    }
    for cn, hx in af_colors.items():
        rgb = _hex_to_rgb(hx)
        cmd.set_color(cn, list(rgb))
        if pml_log is not None:
            pml_log.append(f"set_color {cn}, [{rgb[0]:.4f}, {rgb[1]:.4f}, {rgb[2]:.4f}]")

    # 判断是否为典型 pLDDT 分布
    is_plddt_100 = (bmax > 60.0 and bmax <= 100.5 and bmin >= 0.0)
    is_plddt_1 = (bmax <= 1.05 and bmin >= 0.0 and bmax > 0.5)

    if is_plddt_100 or is_plddt_1:
        scale = 1.0 if is_plddt_100 else 0.01
        cmd.color("af_vlow", f"({selection}) and b < {50.0 * scale}")
        cmd.color("af_low", f"({selection}) and b > {50.0 * scale - 0.0001} and b < {70.0 * scale}")
        cmd.color("af_conf", f"({selection}) and b > {70.0 * scale - 0.0001} and b < {90.0 * scale}")
        cmd.color("af_vhigh", f"({selection}) and b > {90.0 * scale - 0.0001}")
        if pml_log is not None:
            pml_log.extend([
                f"color af_vlow, ({selection}) and b < {50.0 * scale}",
                f"color af_low, ({selection}) and b > {50.0 * scale - 0.0001} and b < {70.0 * scale}",
                f"color af_conf, ({selection}) and b > {70.0 * scale - 0.0001} and b < {90.0 * scale}",
                f"color af_vhigh, ({selection}) and b > {90.0 * scale - 0.0001}",
            ])
        return {"mode": "alphafold_plddt", "b_min": round(bmin, 2), "b_max": round(bmax, 2), "is_true_plddt": True}
    else:
        # 晶体结构 B-factor：用官方 4 色平滑渐变映射，并在 metadata 显著说明非 pLDDT
        cmd.spectrum("b", "af_vhigh af_conf af_low af_vlow", selection=selection, minimum=bmin, maximum=bmax)
        if pml_log is not None:
            pml_log.append(f"spectrum b, af_vhigh af_conf af_low af_vlow, {selection}, minimum={bmin:.2f}, maximum={bmax:.2f}")
        return {"mode": "bfactor_gradient", "b_min": round(bmin, 2), "b_max": round(bmax, 2), "is_true_plddt": False}


def apply_style(
    cmd,
    style_cfg: Dict,
    palette_cfg: Dict,
    complex_info: Dict,
    obj_name: str,
    overlays: Optional[List[str]] = None,
    bg_override: Optional[str] = None,
    gallery_mode: bool = False,
    pml_log: Optional[list] = None,
    enable_native_labels: bool = True,
    role_overrides: Optional[Dict[str, str]] = None,
    label_format: str = "short",
    cutoffs: Optional[Dict[str, float]] = None,
    residue_spec: Optional[Dict] = None,
    precomputed_interactions: Optional[Dict] = None,
) -> Dict:
    """将完整风格 + 配色 + 角色表征 + 相互作用叠加层应用到当前 PyMOL 对象。"""
    settings = dict(style_cfg.get("settings", {}))
    if gallery_mode:
        # 画廊批量模式适当调低 antialias 与 surface_quality 提速，保持质感一致
        settings["antialias"] = min(int(settings.get("antialias", 2)), 2)
        if settings.get("surface_quality", 1) > 1:
            settings["surface_quality"] = 1

    # 背景处理
    bg_hex = bg_override or style_cfg.get("bg_color") or palette_cfg.get("bg_default", "#FFFFFF")
    bg_transparent = (bg_hex.lower() == "transparent")
    if bg_transparent:
        cmd.bg_color("white")
        settings["ray_opaque_background"] = 0
        bg_is_dark = False
    else:
        rgb = _hex_to_rgb(bg_hex)
        cmd.set_color("scene_bg", list(rgb))
        cmd.bg_color("scene_bg")
        settings["ray_opaque_background"] = 1
        bg_is_dark = _is_dark_hex(bg_hex)
        if pml_log is not None:
            pml_log.append(f"set_color scene_bg, [{rgb[0]:.4f}, {rgb[1]:.4f}, {rgb[2]:.4f}]")
            pml_log.append("bg_color scene_bg")

    # 隐藏全部并移除溶剂/离子噪音
    cmd.hide("everything", obj_name)
    cmd.remove(f"({obj_name}) and solvent")
    if pml_log is not None:
        pml_log.extend([f"hide everything, {obj_name}", f"remove ({obj_name}) and solvent"])

    skipped_settings = safe_set_settings(cmd, settings, pml_log)
    roles = dict(palette_cfg.get("roles", {}))
    if role_overrides:
        for rk, rv in role_overrides.items():
            if rv and isinstance(rv, str) and rv.startswith("#"):
                roles[rk] = rv
                if rk == "partner":
                    roles["peptide"] = rv
                    roles["antigen"] = rv
    cmap = register_palette(cmd, roles, pml_log)

    # 截断面颜色
    if "interior" in cmap:
        cmd.set("ray_interior_color", cmap["interior"])
        if pml_log is not None:
            pml_log.append(f"set ray_interior_color, {cmap['interior']}")

    ctype = complex_info["complex_type"]
    rec_sel = complex_info["receptor_sel"]
    par_sel = complex_info["partner_sel"]
    rep = style_cfg.get("representation", "hybrid_ribbon_surface")
    surf_t = float(style_cfg.get("surface_transparency", 0.5))
    cart_t = float(style_cfg.get("cartoon_transparency", 0.0))
    color_mode = style_cfg.get("coloring_mode", "role")

    # 创建命名选择集（方便用户在 .pse 里直接微调！）
    if ctype == "antibody":
        cmd.select("role_antibody_H", complex_info["antibody_h_sel"] or "none")
        cmd.select("role_antibody_L", complex_info["antibody_l_sel"] or "none")
        cmd.select("role_antigen", complex_info["antigen_sel"] or "none")
        cmd.select("role_antibody", rec_sel)
        cmd.select("role_cdr", complex_info["cdr_sel"] or "none")
        cmd.select("role_epitope", f"byres (({par_sel}) within 4.5 of ({rec_sel}))")
        cmd.select("role_paratope", f"byres (({rec_sel}) within 4.5 of ({par_sel}))")
    elif ctype == "ligand":
        cmd.select("role_receptor", rec_sel)
        cmd.select("role_ligand", par_sel)
        cmd.select("role_pocket", f"byres (({rec_sel}) within 4.5 of ({par_sel}))")
    else:
        cmd.select("role_receptor", rec_sel)
        cmd.select("role_partner", par_sel)
        cmd.select("role_interface_rec", f"byres (({rec_sel}) within 4.5 of ({par_sel}))")
        cmd.select("role_interface_par", f"byres (({par_sel}) within 4.5 of ({rec_sel}))")

    active_all = f"({rec_sel}) or ({par_sel})"
    cmd.select("role_active_complex", active_all)

    # ===== 1. 几何表征层 =====
    # 先为“受体表面”创建独立对象，避免 surface_transparency / coloring 互相干扰！
    surf_rec_obj = "surf_receptor"
    surf_par_obj = "surf_partner"
    if surf_rec_obj in cmd.get_names("objects"):
        cmd.delete(surf_rec_obj)
    if surf_par_obj in cmd.get_names("objects"):
        cmd.delete(surf_par_obj)

    use_rec_surface = rep in (
        "hybrid_ribbon_surface",
        "surface_focus",
        "frosted_envelope",
        "solid_surface_partner_cartoon",
        "cutaway_surface",
        "pocket_detail",
        "mesh_envelope",
        "dot_envelope",
        "cavity_shell",
    )
    use_par_surface = rep in ("surface_focus", "frosted_envelope") and ctype != "ligand"

    # 基础主链/配体显示
    if rep == "spacefill_vdw":
        cmd.show("spheres", active_all)
        if ctype == "ligand":
            cmd.set("sphere_scale", 1.0, active_all)
        else:
            cmd.set("sphere_scale", float(settings.get("sphere_scale", 0.98)), active_all)
    elif rep == "putty":
        cmd.show("cartoon", rec_sel)
        cmd.cartoon("putty", rec_sel)
        if ctype == "ligand":
            cmd.show("sticks", par_sel)
            cmd.set("stick_radius", 0.19, par_sel)
        else:
            cmd.show("cartoon", par_sel)
            cmd.cartoon("putty", par_sel)
    elif rep == "minimal_tube":
        cmd.show("cartoon", active_all)
        cmd.cartoon("tube", rec_sel)
        if ctype == "ligand":
            cmd.hide("cartoon", par_sel)
            cmd.show("sticks", par_sel)
            cmd.set("stick_radius", 0.20, par_sel)
        else:
            cmd.cartoon("tube", par_sel)
    elif rep == "fancy_ribbon":
        cmd.show("cartoon", rec_sel)
        if ctype == "ligand":
            cmd.show("sticks", par_sel)
            cmd.set("stick_radius", 0.19, par_sel)
        else:
            cmd.show("cartoon", par_sel)
            if ctype == "peptide":
                cmd.show("sticks", f"({par_sel}) and (not name N+O or resn PRO)")
                cmd.set("stick_radius", 0.12, par_sel)
    elif rep == "licorice":
        cmd.show("cartoon", rec_sel)
        cmd.set("cartoon_transparency", cart_t, rec_sel)
        cmd.set("stick_ball", 0)
        if ctype == "ligand":
            cmd.show("sticks", "role_pocket")
            cmd.show("sticks", par_sel)
            cmd.set("stick_radius", 0.18, "role_pocket")
            cmd.set("stick_radius", 0.24, par_sel)
        else:
            cmd.show("sticks", f"byres (({rec_sel}) within 4.5 of ({par_sel}))")
            cmd.show("sticks", par_sel if ctype == "peptide" else f"byres (({par_sel}) within 4.5 of ({rec_sel}))")
            cmd.set("stick_radius", 0.22, active_all)
    elif rep == "ball_and_stick":
        cmd.show("cartoon", rec_sel)
        cmd.set("cartoon_transparency", cart_t, rec_sel)
        cmd.set("stick_ball", 1)
        cmd.set("stick_ball_ratio", float(settings.get("stick_ball_ratio", 2.15)))
        if ctype == "ligand":
            cmd.show("sticks", "role_pocket and (not name N+O or resn PRO)")
            cmd.show("sticks", par_sel)
            cmd.set("stick_radius", 0.09, "role_pocket")
            cmd.set("stick_radius", 0.12, par_sel)
        else:
            cmd.show("cartoon", par_sel)
            cmd.set("cartoon_transparency", min(0.4, cart_t), par_sel)
            cmd.show("sticks", f"byres (({rec_sel}) within 4.5 of ({par_sel})) and (not name N+O or resn PRO)")
            cmd.show("sticks", par_sel if ctype == "peptide" else f"byres (({par_sel}) within 4.5 of ({rec_sel})) and (not name N+O or resn PRO)")
            cmd.set("stick_radius", 0.10, active_all)
    elif rep == "pocket_detail":
        # JMC 药化口袋精绘：柔和半透明受体卡通 + 口袋残基 sticks + 配体突出球棍
        cmd.show("cartoon", rec_sel)
        cmd.set("cartoon_transparency", cart_t, rec_sel)
        if ctype == "ligand":
            cmd.show("sticks", "role_pocket and (not name N+O or resn PRO)")
            cmd.set("stick_radius", 0.11, "role_pocket")
            cmd.show("sticks", par_sel)
            cmd.set("stick_radius", 0.18, par_sel)
            cmd.set("stick_ball", 1, par_sel)
            cmd.set("stick_ball_ratio", 1.65)
        else:
            cmd.show("cartoon", par_sel)
            cmd.show("sticks", f"byres (({rec_sel}) within 4.5 of ({par_sel})) and (not name N+O or resn PRO)")
            cmd.show("sticks", f"byres (({par_sel}) within 4.5 of ({rec_sel})) and (not name N+O or resn PRO)")
            cmd.set("stick_radius", 0.13, active_all)
    elif rep == "cutaway_surface":
        # 受体实心表面（将被 clip slab 切开展示内腔），伴侣/配体实心高亮
        cmd.show("cartoon", rec_sel)
        cmd.set("cartoon_transparency", 0.65, rec_sel)
        if ctype == "ligand":
            cmd.show("sticks", par_sel)
            cmd.show("spheres", par_sel)
            cmd.set("sphere_scale", 0.28, par_sel)
            cmd.set("stick_radius", 0.20, par_sel)
        else:
            cmd.show("cartoon", par_sel)
            cmd.show("sticks", par_sel)
            cmd.set("stick_radius", 0.13, par_sel)
    elif rep == "solid_surface_partner_cartoon":
        if ctype == "ligand":
            cmd.show("sticks", par_sel)
            cmd.show("spheres", par_sel)
            cmd.set("sphere_scale", 0.25, par_sel)
            cmd.set("stick_radius", 0.20, par_sel)
        else:
            cmd.show("cartoon", par_sel)
            cmd.show("sticks", f"byres (({par_sel}) within 4.5 of ({rec_sel})) and (not name N+O or resn PRO)")
            cmd.set("stick_radius", 0.13, par_sel)
    else:
        # hybrid_ribbon_surface / cylindrical_cartoon / frosted_envelope / surface_focus / cartoon_plus_ligand
        cmd.show("cartoon", rec_sel)
        if cart_t > 0:
            cmd.set("cartoon_transparency", cart_t, rec_sel)
        if ctype == "ligand":
            cmd.show("sticks", par_sel)
            cmd.show("sticks", "role_pocket and (not name N+O or resn PRO)")
            cmd.set("stick_radius", 0.11, "role_pocket")
            cmd.set("stick_radius", 0.20, par_sel)
            if rep in ("surface_focus", "frosted_envelope"):
                cmd.show("spheres", par_sel)
                cmd.set("sphere_scale", 0.26, par_sel)
        elif ctype == "peptide":
            cmd.show("cartoon", par_sel)
            cmd.show("sticks", f"({par_sel}) and (not name N+O or resn PRO)")
            cmd.set("stick_radius", 0.13, par_sel)
        elif ctype == "antibody":
            cmd.show("cartoon", par_sel)
            cmd.show("sticks", "role_paratope and (not name N+O or resn PRO)")
            cmd.set("stick_radius", 0.12, "role_paratope")
        else:
            cmd.show("cartoon", par_sel)
            if rep == "surface_focus":
                cmd.show("sticks", "role_interface_par and (not name N+O or resn PRO)")
                cmd.set("stick_radius", 0.11, "role_interface_par")

    if use_rec_surface:
        cmd.create(surf_rec_obj, rec_sel)
        cmd.hide("everything", surf_rec_obj)
        cmd.show("surface", surf_rec_obj)
        if rep == "mesh_envelope":
            cmd.set("surface_type", 2, surf_rec_obj)
        elif rep == "dot_envelope":
            cmd.set("surface_type", 1, surf_rec_obj)
        elif rep == "cavity_shell":
            cmd.set("surface_cavity_mode", 1, surf_rec_obj)
        cmd.set("transparency", surf_t, surf_rec_obj)

    if use_par_surface:
        cmd.create(surf_par_obj, par_sel)
        cmd.hide("everything", surf_par_obj)
        cmd.show("surface", surf_par_obj)
        cmd.set("transparency", min(0.75, surf_t + 0.12), surf_par_obj)

    # ===== 2. 色彩与属性映射层 =====
    meta_coloring: Dict = {"coloring_mode": color_mode}

    if color_mode == "yrb":
        # 受体表面应用 YRB 原子着色；伴侣/多肽采用高对比深青绿主链以区分白底 YRB 表面
        if use_rec_surface:
            yrb_stats = apply_yrb(cmd, surf_rec_obj, roles, pml_log)
        else:
            yrb_stats = apply_yrb(cmd, rec_sel, roles, pml_log)
        if ctype == "ligand":
            cmd.color(cmap.get("partner", "cyan"), par_sel)
            color_heteroatoms(cmd, par_sel, pml_log)
        else:
            cmd.set_color("yrb_partner_accent", list(_hex_to_rgb("#0F766E")))
            cmd.color("yrb_partner_accent", par_sel)
            color_heteroatoms(cmd, f"({par_sel}) and (not name N+O+C+CA)", pml_log)
        meta_coloring["yrb_stats"] = yrb_stats

    elif color_mode == "apbs":
        target_for_apbs = surf_rec_obj if use_rec_surface else rec_sel
        elec_res = apply_electrostatics(cmd, target_for_apbs, prefer_apbs=True, obj_prefix="apbs_rec")
        meta_coloring["electrostatics"] = elec_res
        if ctype == "ligand":
            cmd.set_color("apbs_lig_c", list(_hex_to_rgb("#F4A261")))
            cmd.color("apbs_lig_c", f"({par_sel}) and elem C")
            color_heteroatoms(cmd, par_sel, pml_log)
        else:
            cmd.set_color("apbs_par_c", list(_hex_to_rgb("#1E293B")))
            cmd.color("apbs_par_c", par_sel)

    elif color_mode == "hydrophobicity":
        target_for_hyd = surf_rec_obj if use_rec_surface else rec_sel
        meta_coloring["hydrophobicity"] = apply_hydrophobicity_eisenberg(cmd, target_for_hyd, pml_log)
        if ctype == "ligand":
            cmd.set_color("hyd_lig_c", list(_hex_to_rgb("#2C3E50")))
            cmd.color("hyd_lig_c", f"({par_sel}) and elem C")
            color_heteroatoms(cmd, par_sel, pml_log)
        else:
            cmd.set_color("hyd_par_c", list(_hex_to_rgb("#1E3A5F")))
            cmd.color("hyd_par_c", par_sel)

    elif color_mode == "pastel_rainbow":
        meta_coloring["pastel_rainbow"] = apply_pastel_rainbow(cmd, rec_sel, pml_log)
        if ctype == "ligand":
            cmd.set_color("pr_lig_c", list(_hex_to_rgb("#2D3748")))
            cmd.color("pr_lig_c", f"({par_sel}) and elem C")
            color_heteroatoms(cmd, par_sel, pml_log)
        else:
            apply_pastel_rainbow(cmd, par_sel, None)

    elif color_mode == "putty_bfactor":
        meta_coloring["putty_bfactor"] = apply_putty_bfactor(cmd, rec_sel, pml_log)
        if ctype == "ligand":
            cmd.set_color("pt_lig_c", list(_hex_to_rgb("#2D3748")))
            cmd.color("pt_lig_c", f"({par_sel}) and elem C")
            color_heteroatoms(cmd, par_sel, pml_log)
        else:
            apply_putty_bfactor(cmd, par_sel, None)

    elif color_mode == "plddt":
        pl_res = apply_plddt_or_bfactor_coloring(cmd, rec_sel, pml_log)
        meta_coloring["plddt"] = pl_res
        if ctype == "ligand":
            cmd.color(cmap.get("ligand", "gray30"), f"({par_sel}) and elem C")
            color_heteroatoms(cmd, par_sel, pml_log)
        else:
            apply_plddt_or_bfactor_coloring(cmd, par_sel, None)

    else:
        # 角色分类配色（最通用且与 palettes.json 完全正交）
        if ctype == "antibody":
            cmd.color(cmap.get("antibody_h", "gray85"), "role_antibody_H")
            cmd.color(cmap.get("antibody_l", "gray75"), "role_antibody_L")
            cmd.color(cmap.get("antigen", "wheat"), "role_antigen")
            if cmd.count_atoms("role_cdr") > 0:
                cmd.color(cmap.get("cdr", "deepblue"), "role_cdr")
            if cmd.count_atoms("role_paratope") > 0:
                cmd.color(cmap.get("paratope", "salmon"), "role_paratope and elem C")
                color_heteroatoms(cmd, "role_paratope", pml_log)
            if use_rec_surface:
                cmd.color(cmap.get("antibody_h", "gray85"), surf_rec_obj)
                if cmd.count_atoms("role_cdr") > 0:
                    cdr_s = complex_info["cdr_sel"].replace(f"({obj_name})", f"({surf_rec_obj})")
                    if cmd.count_atoms(cdr_s) > 0:
                        cmd.color(cmap.get("cdr", "deepblue"), cdr_s)
            if use_par_surface:
                cmd.color(cmap.get("antigen", "wheat"), surf_par_obj)
                epi_s = f"byres (({surf_par_obj}) within 4.5 of ({rec_sel}))"
                if cmd.count_atoms(epi_s) > 0:
                    cmd.color(cmap.get("epitope", "orange"), epi_s)
        elif ctype == "ligand":
            cmd.color(cmap.get("receptor", "gray85"), rec_sel)
            if use_rec_surface:
                cmd.color(cmap.get("receptor", "gray85"), surf_rec_obj)
            cmd.color(cmap.get("pocket", cmap.get("receptor", "gray80")), "role_pocket and elem C")
            color_heteroatoms(cmd, "role_pocket", pml_log)
            cmd.color(cmap.get("ligand", "green"), f"({par_sel}) and elem C")
            color_heteroatoms(cmd, par_sel, pml_log)
        elif ctype == "peptide":
            cmd.color(cmap.get("receptor", "wheat"), rec_sel)
            if use_rec_surface:
                cmd.color(cmap.get("receptor", "wheat"), surf_rec_obj)
            cmd.color(cmap.get("peptide", "teal"), f"({par_sel}) and elem C")
            cmd.color(cmap.get("peptide", "teal"), f"({par_sel}) and (name C+CA+N+O)")
            color_heteroatoms(cmd, f"({par_sel}) and not (name C+CA+N+O)", pml_log)
            if use_par_surface:
                cmd.color(cmap.get("peptide", "teal"), surf_par_obj)
        else:
            cmd.color(cmap.get("receptor", "gray85"), rec_sel)
            cmd.color(cmap.get("partner", "skyblue"), par_sel)
            if use_rec_surface:
                cmd.color(cmap.get("receptor", "gray85"), surf_rec_obj)
            if use_par_surface:
                cmd.color(cmap.get("partner", "skyblue"), surf_par_obj)

        # 白瓷风 / 暗黑封面风 / 免疫表位风 额外突出界面足迹
        if style_cfg.get("name_en") in ("Alabaster Focus", "Dark Cover Glow", "Immuno Epitope") and ctype not in ("ligand", "antibody"):
            if use_rec_surface:
                fp_s = f"byres (({surf_rec_obj}) within 4.5 of ({par_sel}))"
                if cmd.count_atoms(fp_s) > 0:
                    cmd.color(cmap.get("hotspot", "orange"), fp_s)

    # ===== 3. 相互作用与标签叠加层 =====
    use_overlays = style_cfg.get("default_overlays", []) if overlays is None else overlays
    ov_stats = apply_overlays(
        cmd=cmd,
        overlays=use_overlays,
        rec_sel=rec_sel,
        par_sel=par_sel,
        roles=roles,
        complex_type=ctype,
        bg_is_dark=bg_is_dark,
        pml_log=pml_log,
        enable_native_labels=enable_native_labels,
        label_format=label_format,
        cutoffs=cutoffs,
        residue_spec=residue_spec,
        precomputed_interactions=precomputed_interactions,
    )

    return {
        "style_id": style_cfg.get("name_en"),
        "coloring": meta_coloring,
        "overlays": ov_stats,
        "bg_hex": bg_hex,
        "bg_is_dark": bg_is_dark,
        "bg_transparent": bg_transparent,
        "skipped_settings": skipped_settings,
        "surf_rec_obj": surf_rec_obj if use_rec_surface else None,
        "surf_par_obj": surf_par_obj if use_par_surface else None,
    }


def compute_smart_camera(
    cmd,
    complex_info: Dict,
    style_cfg: Dict,
    panel_id: str = "overview",
    apply_result: Optional[Dict] = None,
    force_global: bool = False,
) -> Dict:
    """
    智能计算并设置视角，确保每次出图都正对结合界面/配体！
    支持 panel_id: overview / zoom / openbook_a / openbook_b
    """
    rec_sel = complex_info["receptor_sel"]
    par_sel = complex_info["partner_sel"]
    ctype = complex_info["complex_type"]
    surf_rec = (apply_result or {}).get("surf_rec_obj")
    surf_par = (apply_result or {}).get("surf_par_obj")

    c_rec = _selection_centroid(cmd, rec_sel)
    c_par = _selection_centroid(cmd, par_sel)
    c_all = _selection_centroid(cmd, f"({rec_sel}) or ({par_sel})")

    # 界面中心：双方距离 < 5.5 Å 原子质心（更准确！）
    if_rec = f"({rec_sel}) within 5.5 of ({par_sel})"
    if_par = f"({par_sel}) within 5.5 of ({rec_sel})"
    if cmd.count_atoms(if_rec) > 0 and cmd.count_atoms(if_par) > 0:
        c_if = _vec_scale(_vec_add(_selection_centroid(cmd, if_rec), _selection_centroid(cmd, if_par)), 0.5)
    else:
        c_if = c_par

    # 主向量：从受体指向配体/伴侣（使结合物处于前台可见侧）
    v_face = _vec_sub(c_if, c_rec)
    if math.sqrt(_vec_dot(v_face, v_face)) < 1.0:
        v_face = _vec_sub(c_par, c_rec)
    v_face = _vec_norm(v_face)

    # 轻微偏斜 22° 以制造层次感（但 cutaway / openbook 正对法线）
    ref_side = _vec_norm(_vec_cross((0.0, 1.0, 0.0) if abs(v_face[1]) < 0.85 else (1.0, 0.0, 0.0), v_face))
    overview_dir = _vec_norm(_vec_add(_vec_scale(v_face, 0.88), _vec_scale(ref_side, 0.42)))

    # 恢复默认完整可见状态
    cmd.enable(complex_info["active_obj"])
    if surf_rec and surf_rec in cmd.get_names("objects"):
        cmd.enable(surf_rec)
    if surf_par and surf_par in cmd.get_names("objects"):
        cmd.enable(surf_par)

    if panel_id == "openbook_a":
        # 翻书左页：仅展示受体（实心表面或当前表征），高亮其结合足迹，相机从伴侣侧直视界面
        cmd.hide("everything", par_sel)
        if surf_par and surf_par in cmd.get_names("objects"):
            cmd.disable(surf_par)
        for nm in cmd.get_names("objects"):
            if nm.startswith(("int_", "pi_c")):
                cmd.disable(nm)
        # 如果原本没开受体表面，临时开表面以便看清足迹
        if not surf_rec:
            cmd.create("surf_openbook_a", rec_sel)
            cmd.hide("everything", "surf_openbook_a")
            cmd.show("surface", "surf_openbook_a")
            cmd.set("transparency", 0.0, "surf_openbook_a")
            if style_cfg.get("coloring_mode") == "yrb":
                apply_yrb(cmd, "surf_openbook_a")
            elif style_cfg.get("coloring_mode") == "apbs":
                apply_electrostatics(cmd, "surf_openbook_a", prefer_apbs=True, obj_prefix="ob_a")
            elif style_cfg.get("coloring_mode") == "hydrophobicity":
                apply_hydrophobicity_eisenberg(cmd, "surf_openbook_a")
            else:
                cmd.color("pal_receptor", "surf_openbook_a")
                fp = f"byres (surf_openbook_a within 4.5 of ({par_sel}))"
                if cmd.count_atoms(fp) > 0:
                    cmd.color("pal_hotspot", fp)
        else:
            cmd.set("transparency", 0.0, surf_rec)
            if style_cfg.get("coloring_mode") not in ("yrb", "apbs", "hydrophobicity"):
                fp = f"byres ({surf_rec} within 4.5 of ({par_sel}))"
                if cmd.count_atoms(fp) > 0:
                    cmd.color("pal_hotspot", fp)
        zoom_sel = "surf_openbook_a" if "surf_openbook_a" in cmd.get_names("objects") else surf_rec
        _orient_and_zoom(cmd, zoom_sel or rec_sel, c_rec, v_face, buffer=3.2)
        return {"panel": panel_id, "center": c_rec}

    elif panel_id == "openbook_b":
        # 翻书右页：仅展示伴侣/配体，相机从受体侧直视其结合足迹
        cmd.hide("everything", rec_sel)
        if surf_rec and surf_rec in cmd.get_names("objects"):
            cmd.disable(surf_rec)
        if "surf_openbook_a" in cmd.get_names("objects"):
            cmd.disable("surf_openbook_a")
        for nm in cmd.get_names("objects"):
            if nm.startswith(("int_", "pi_c")):
                cmd.disable(nm)
        if surf_par and surf_par in cmd.get_names("objects"):
            cmd.disable(surf_par)
        if ctype != "ligand":
            if "surf_openbook_b" in cmd.get_names("objects"):
                cmd.delete("surf_openbook_b")
            cmd.create("surf_openbook_b", par_sel)
            cmd.hide("everything", "surf_openbook_b")
            cmd.show("surface", "surf_openbook_b")
            cmd.set("transparency", 0.0, "surf_openbook_b")
            if style_cfg.get("coloring_mode") == "yrb":
                apply_yrb(cmd, "surf_openbook_b")
            elif style_cfg.get("coloring_mode") == "apbs":
                apply_electrostatics(cmd, "surf_openbook_b", prefer_apbs=True, obj_prefix="ob_b")
            elif style_cfg.get("coloring_mode") == "hydrophobicity":
                apply_hydrophobicity_eisenberg(cmd, "surf_openbook_b")
            else:
                cmd.color("pal_partner", "surf_openbook_b")
                fp = f"byres (surf_openbook_b within 4.5 of ({rec_sel}))"
                if cmd.count_atoms(fp) > 0:
                    cmd.color("pal_epitope", fp)
            _orient_and_zoom(cmd, "surf_openbook_b", c_par, _vec_scale(v_face, -1.0), buffer=3.2)
        else:
            cmd.show("sticks", par_sel)
            cmd.show("spheres", par_sel)
            cmd.set("sphere_scale", 0.30, par_sel)
            cmd.set("stick_radius", 0.22, par_sel)
            _orient_and_zoom(cmd, par_sel, c_par, _vec_scale(v_face, -1.0), buffer=3.0)
        return {"panel": panel_id, "center": c_par}

    elif panel_id == "zoom":
        # 局部相互作用特写视角
        z_sel = par_sel if ctype == "ligand" else f"({if_rec}) or ({if_par})"
        _orient_and_zoom(cmd, z_sel, c_if, overview_dir, buffer=2.8)
        return {"panel": panel_id, "center": c_if}

    else:
        # overview：单图模式下若风格本身是口袋精绘则拉近；多面板(force_global=True)时保持全景以便与 zoom 形成层次！
        if style_cfg.get("representation") == "pocket_detail" and ctype == "ligand" and not force_global:
            _orient_and_zoom(cmd, par_sel, c_if, overview_dir, buffer=3.6)
            return {"panel": "overview_pocket", "center": c_if}
        elif style_cfg.get("representation") == "cutaway_surface":
            slab = float(style_cfg.get("cutaway_slab", 16.0))
            _orient_and_zoom(cmd, f"({rec_sel}) or ({par_sel})", c_if, v_face, buffer=3.0)
            # 先把中心对准界面/配体再精确执行前侧切面
            cmd.center(par_sel)
            cmd.clip("slab", slab)
            return {"panel": "overview_cutaway", "center": c_if, "slab": slab}
        else:
            buf = 4.2 if style_cfg.get("representation") == "spacefill_vdw" else 3.4
            _orient_and_zoom(cmd, f"({rec_sel}) or ({par_sel})", c_all, overview_dir, buffer=buf)
            return {"panel": "overview", "center": c_all}
