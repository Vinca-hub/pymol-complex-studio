# -*- coding: utf-8 -*-
"""
非共价相互作用检测与可视化模块（零外部 PLIP 依赖）：
- 氢键（hbonds）:     PyMOL mode=2, cutoff=3.5 Å
- 盐桥（saltbridge）: Asp/Glu 羧基氧 <-> Lys/Arg/His 碱性氮或配体氮, <= 4.0 Å
- π-π 堆积（pi_stack）: 芳香环质心计算（Phe/Tyr/Trp/His + 有机配体 6 元芳香环粗略匹配），<= 5.5 Å
- 疏水接触（hydrophobic）: 非极性纯碳间 <= 4.0 Å（按需开启）
- 热点残基（hotspots）: 按界面接触重原子数挑选 Top-K 关键锚定残基
- 精简标签（labels）:   对发生极性接触或热点残基标注 "ResnResi"
"""

from typing import Dict, List, Optional, Tuple
import math

AROMATIC_AA = {
    "PHE": ["CG", "CD1", "CD2", "CE1", "CE2", "CZ"],
    "TYR": ["CG", "CD1", "CD2", "CE1", "CE2", "CZ"],
    "TRP": ["CD2", "CE2", "CE3", "CZ2", "CZ3", "CH2"],
    "HIS": ["CG", "ND1", "CD2", "CE1", "NE2"],
}


def _hex_to_color(cmd, name: str, hex_str: str, pml_log: Optional[list] = None) -> str:
    h = hex_str.lstrip("#")
    rgb = [int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0]
    cmd.set_color(name, rgb)
    if pml_log is not None:
        pml_log.append(f"set_color {name}, [{rgb[0]:.4f}, {rgb[1]:.4f}, {rgb[2]:.4f}]")
    return name


def _dist(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _centroid(coords: List[Tuple[float, float, float]]) -> Tuple[float, float, float]:
    n = len(coords)
    return (
        sum(c[0] for c in coords) / n,
        sum(c[1] for c in coords) / n,
        sum(c[2] for c in coords) / n,
    )


def _protein_aromatic_rings(cmd, sel: str) -> List[Dict]:
    model = cmd.get_model(f"({sel}) and resn PHE+TYR+TRP+HIS")
    grouped: Dict[Tuple[str, str, str], List[Tuple[float, float, float]]] = {}
    for at in model.atom:
        rn = at.resn.upper()
        if rn in AROMATIC_AA and at.name in AROMATIC_AA[rn]:
            grouped.setdefault((at.chain, at.resn, at.resi), []).append(tuple(at.coord))
    rings = []
    for (ch, rn, ri), coords in grouped.items():
        if len(coords) >= 5:
            rings.append({"id": f"{ch}:{rn}{ri}", "center": _centroid(coords), "chain": ch, "resn": rn, "resi": ri})
    return rings


def _ligand_aromatic_clusters(cmd, sel: str) -> List[Dict]:
    """用简单成环邻接（6 元碳/氮环）检测有机小分子中的平面芳香环中心。"""
    model = cmd.get_model(f"({sel}) and (elem C or elem N)")
    if not model.atom:
        return []
    coords = [tuple(a.coord) for a in model.atom]
    n = len(coords)
    adj: List[set] = [set() for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = _dist(coords[i], coords[j])
            if 1.25 <= d <= 1.52:
                adj[i].add(j)
                adj[j].add(i)

    found_sets = set()
    rings = []
    # DFS 找 5 元或 6 元芳香候选环
    for start in range(n):
        stack = [(start, [start])]
        while stack:
            curr, path = stack.pop()
            if len(path) >= 5:
                if start in adj[curr]:
                    key = tuple(sorted(path))
                    if key not in found_sets:
                        found_sets.add(key)
                        rc = [coords[k] for k in path]
                        # 简易共面性检查（最大质心到平面偏差）
                        ctr = _centroid(rc)
                        if max(_dist(p, ctr) for p in rc) <= 1.60:
                            rings.append({"id": f"LIG_R{len(rings)+1}", "center": ctr})
                if len(path) == 6:
                    continue
            for nxt in adj[curr]:
                if nxt > start and nxt not in path:
                    stack.append((nxt, path + [nxt]))
    return rings


def find_hotspot_residues(
    cmd,
    source_sel: str,
    target_sel: str,
    cutoff: float = 4.5,
    top_k: int = 5,
) -> List[Tuple[str, str, str, int]]:
    """按与 target_sel 发生接触（<= cutoff Å）的原子数量排序返回 Top-K 热点残基。"""
    near_sel = f"({source_sel}) within {cutoff} of ({target_sel})"
    model = cmd.get_model(near_sel)
    counts: Dict[Tuple[str, str, str], int] = {}
    for at in model.atom:
        key = (at.chain or "_", at.resn, at.resi)
        counts[key] = counts.get(key, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    return [(ch, rn, ri, cnt) for (ch, rn, ri), cnt in ranked[:top_k]]


def _res_list_to_sel(base_sel: str, res_list: List[Tuple[str, str, str, int]]) -> str:
    if not res_list:
        return "none"
    parts = []
    for ch, _, ri, _ in res_list:
        if ch and ch != "_":
            parts.append(f"(chain {ch} and resi {ri})")
        else:
            parts.append(f"(resi {ri})")
    return f"({base_sel}) and ({' or '.join(parts)})"


def color_heteroatoms(cmd, selection: str, pml_log: Optional[list] = None) -> None:
    """pymol2 多实例安全的杂原子着色（保留碳原子颜色，等效 util.cnc）。"""
    het_colors = [
        ("het_n", [0.19, 0.42, 0.88], "elem N"),
        ("het_o", [0.88, 0.22, 0.22], "elem O"),
        ("het_s", [0.92, 0.78, 0.18], "elem S"),
        ("het_p", [0.95, 0.50, 0.12], "elem P"),
        ("het_hal", [0.18, 0.72, 0.35], "elem F+Cl"),
        ("het_br", [0.62, 0.16, 0.16], "elem Br"),
        ("het_i", [0.50, 0.15, 0.65], "elem I"),
    ]
    for cname, rgb, expr in het_colors:
        sel = f"({selection}) and {expr}"
        if cmd.count_atoms(sel) > 0:
            cmd.set_color(cname, rgb)
            cmd.color(cname, sel)
            if pml_log is not None:
                pml_log.append(f"set_color {cname}, {rgb}")
                pml_log.append(f"color {cname}, {sel}")


ONE_LETTER = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C", "GLN": "Q", "GLU": "E",
    "GLY": "G", "HIS": "H", "ILE": "I", "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F",
    "PRO": "P", "SER": "S", "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V",
}


def select_label_candidates(
    cmd,
    rec_sel: str,
    par_sel: str,
    max_labels: int = 5,
    cutoff: float = 4.5,
    label_format: str = "short",
) -> List[Dict]:
    """挑选关键界面接触残基（做 3D 间距 >= 7.5 Å 与序列间隔 >= 3 过滤），支持 short/chain/oneletter 格式。"""
    candidates = find_hotspot_residues(cmd, rec_sel, par_sel, cutoff=cutoff, top_k=18)
    picked: List[Dict] = []
    picked_coords: List[Tuple[float, float, float]] = []
    for ch, rn, ri, cnt in candidates:
        ri_num = int("".join(c for c in str(ri) if c.isdigit()) or "0")
        if any(p["chain"] == ch and abs(p["ri_num"] - ri_num) < 4 for p in picked):
            continue
        ca_sel = f"({rec_sel}) and name CA and resi {ri}" + (f" and chain {ch}" if ch and ch != "_" else "")
        m = cmd.get_model(ca_sel)
        if not m.atom:
            continue
        pos = tuple(float(v) for v in m.atom[0].coord)
        if any(_dist(pos, pc) < 7.5 for pc in picked_coords):
            continue
        rn_u = rn.upper()
        if label_format == "oneletter":
            text = f"{ONE_LETTER.get(rn_u, rn_u[:1])}{ri}"
        elif label_format == "chain" and ch and ch != "_":
            text = f"{rn.capitalize()}{ri}({ch})"
        else:
            text = f"{rn.capitalize()}{ri}"
        picked.append({
            "text": text,
            "chain": ch,
            "resn": rn,
            "resi": str(ri),
            "ri_num": ri_num,
            "coord": pos,
            "score": int(cnt),
        })
        picked_coords.append(pos)
        if len(picked) >= max_labels:
            break
    return picked


def apply_overlays(
    cmd,
    overlays: List[str],
    rec_sel: str,
    par_sel: str,
    roles: Dict[str, str],
    complex_type: str,
    bg_is_dark: bool = False,
    pml_log: Optional[list] = None,
    enable_native_labels: bool = True,
    label_format: str = "short",
) -> Dict:
    """绘制选定的相互作用与标签叠加层，返回统计、候选 2D 锚点与创建的命名选择集。"""
    stats = {
        "hbonds": 0,
        "saltbridges": 0,
        "pi_stacks": 0,
        "hydrophobic": 0,
        "hotspots_rec": [],
        "hotspots_par": [],
        "label_candidates": [],
        "created_objects": [],
    }
    ov_set = set(overlays or [])
    if rec_sel == par_sel or cmd.count_atoms(rec_sel) == 0 or cmd.count_atoms(par_sel) == 0:
        return stats

    # 统一虚线圆润质感
    cmd.set("dash_round_ends", 1)
    cmd.set("dash_gap", 0.28)
    cmd.set("dash_length", 0.22)
    cmd.set("dash_radius", 0.09)
    if pml_log is not None:
        pml_log.extend([
            "set dash_round_ends, 1",
            "set dash_gap, 0.28",
            "set dash_length, 0.22",
            "set dash_radius, 0.09",
        ])

    # 1. 氢键（mode=2）
    if "hbonds" in ov_set:
        c_hb = _hex_to_color(cmd, "role_hbond", roles.get("hbond", "#2A6F97"), pml_log)
        try:
            cmd.distance("int_hbonds", rec_sel, par_sel, cutoff=3.5, mode=2)
            cmd.set("dash_color", c_hb)
            cmd.set("dash_color", c_hb, "int_hbonds")
            cmd.color(c_hb, "int_hbonds")
            cmd.set("dash_width", 2.4, "int_hbonds")
            cmd.hide("labels", "int_hbonds")
            stats["created_objects"].append("int_hbonds")
            stats["hbonds"] = 1
            if pml_log is not None:
                pml_log.extend([
                    f"distance int_hbonds, ({rec_sel}), ({par_sel}), 3.5, mode=2",
                    f"set dash_color, {c_hb}, int_hbonds",
                    f"color {c_hb}, int_hbonds",
                    "hide labels, int_hbonds",
                ])
        except Exception:
            pass

    # 2. 盐桥（<= 4.0 Å）
    if "saltbridge" in ov_set:
        c_sb = _hex_to_color(cmd, "role_saltbridge", roles.get("saltbridge", "#C83E4D"), pml_log)
        acid_a = f"({rec_sel}) and ((resn ASP and name OD1+OD2) or (resn GLU and name OE1+OE2))"
        base_b = f"({par_sel}) and ((resn LYS and name NZ) or (resn ARG and name NE+NH1+NH2) or (hetatm and elem N))"
        acid_b = f"({par_sel}) and ((resn ASP and name OD1+OD2) or (resn GLU and name OE1+OE2) or (hetatm and elem O))"
        base_a = f"({rec_sel}) and ((resn LYS and name NZ) or (resn ARG and name NE+NH1+NH2))"
        created = False
        if cmd.count_atoms(acid_a) > 0 and cmd.count_atoms(base_b) > 0:
            if cmd.count_atoms(f"({acid_a}) within 4.0 of ({base_b})") > 0:
                cmd.distance("int_salt_ab", acid_a, base_b, cutoff=4.0, mode=0)
                cmd.set("dash_color", c_sb, "int_salt_ab")
                cmd.set("dash_gap", 0.18, "int_salt_ab")
                cmd.hide("labels", "int_salt_ab")
                stats["created_objects"].append("int_salt_ab")
                created = True
                if pml_log is not None:
                    pml_log.extend([
                        f"distance int_salt_ab, ({acid_a}), ({base_b}), 4.0, mode=0",
                        f"set dash_color, {c_sb}, int_salt_ab",
                        "hide labels, int_salt_ab",
                    ])
        if cmd.count_atoms(acid_b) > 0 and cmd.count_atoms(base_a) > 0:
            if cmd.count_atoms(f"({acid_b}) within 4.0 of ({base_a})") > 0:
                cmd.distance("int_salt_ba", acid_b, base_a, cutoff=4.0, mode=0)
                cmd.set("dash_color", c_sb, "int_salt_ba")
                cmd.set("dash_gap", 0.18, "int_salt_ba")
                cmd.hide("labels", "int_salt_ba")
                stats["created_objects"].append("int_salt_ba")
                created = True
                if pml_log is not None:
                    pml_log.extend([
                        f"distance int_salt_ba, ({acid_b}), ({base_a}), 4.0, mode=0",
                        f"set dash_color, {c_sb}, int_salt_ba",
                        "hide labels, int_salt_ba",
                    ])
        if created:
            stats["saltbridges"] = 1

    # 3. π-π 堆积（芳香环中心）
    if "pi_stack" in ov_set:
        c_pi = _hex_to_color(cmd, "role_pi_stack", roles.get("pi_stack", "#7A4988"), pml_log)
        rings_rec = _protein_aromatic_rings(cmd, rec_sel)
        rings_par = (
            _ligand_aromatic_clusters(cmd, par_sel)
            if complex_type == "ligand"
            else _protein_aromatic_rings(cmd, par_sel)
        )
        pairs = []
        for ra in rings_rec:
            for rb in rings_par:
                d = _dist(ra["center"], rb["center"])
                if 2.8 <= d <= 5.6:
                    pairs.append((ra, rb, d))
        for idx, (ra, rb, d) in enumerate(pairs[:4], start=1):
            p1 = f"pi_c1_{idx}"
            p2 = f"pi_c2_{idx}"
            dname = f"int_pi_{idx}"
            cmd.pseudoatom(p1, pos=list(ra["center"]))
            cmd.pseudoatom(p2, pos=list(rb["center"]))
            cmd.show("spheres", f"{p1} or {p2}")
            cmd.set("sphere_scale", 0.22, f"{p1} or {p2}")
            cmd.color(c_pi, f"{p1} or {p2}")
            cmd.distance(dname, p1, p2)
            cmd.set("dash_color", c_pi, dname)
            cmd.set("dash_gap", 0.35, dname)
            cmd.hide("labels", dname)
            stats["created_objects"].extend([p1, p2, dname])
            if pml_log is not None:
                pml_log.extend([
                    f"pseudoatom {p1}, pos={[round(x, 3) for x in ra['center']]}",
                    f"pseudoatom {p2}, pos={[round(x, 3) for x in rb['center']]}",
                    f"show spheres, {p1} or {p2}",
                    f"set sphere_scale, 0.22, {p1} or {p2}",
                    f"color {c_pi}, {p1} or {p2}",
                    f"distance {dname}, {p1}, {p2}",
                    f"set dash_color, {c_pi}, {dname}",
                    f"hide labels, {dname}",
                ])
        stats["pi_stacks"] = len(pairs[:4])

    # 4. 疏水接触（可选）
    if "hydrophobic" in ov_set:
        c_hp = _hex_to_color(cmd, "role_hydrophobic", roles.get("hydrophobic", "#D9A05B"), pml_log)
        ca = f"({rec_sel}) and elem C and not (neighbor (elem N or elem O))"
        cb = f"({par_sel}) and elem C and not (neighbor (elem N or elem O))"
        if cmd.count_atoms(f"({ca}) within 3.9 of ({cb})") > 0:
            cmd.distance("int_hydrophobic", ca, cb, cutoff=3.9, mode=0)
            cmd.set("dash_color", c_hp, "int_hydrophobic")
            cmd.set("dash_gap", 0.40, "int_hydrophobic")
            cmd.set("dash_radius", 0.06, "int_hydrophobic")
            cmd.hide("labels", "int_hydrophobic")
            stats["created_objects"].append("int_hydrophobic")
            stats["hydrophobic"] = 1
            if pml_log is not None:
                pml_log.extend([
                    f"distance int_hydrophobic, ({ca}), ({cb}), 3.9, mode=0",
                    f"set dash_color, {c_hp}, int_hydrophobic",
                    "hide labels, int_hydrophobic",
                ])

    # 5. 热点残基（Hotspots）
    if "hotspots" in ov_set:
        c_hs = _hex_to_color(cmd, "role_hotspot", roles.get("hotspot", "#E76F51"), pml_log)
        hs_rec = find_hotspot_residues(cmd, rec_sel, par_sel, cutoff=4.5, top_k=4)
        hs_par = (
            []
            if complex_type == "ligand"
            else find_hotspot_residues(cmd, par_sel, rec_sel, cutoff=4.5, top_k=4)
        )
        stats["hotspots_rec"] = [f"{ch}:{rn}{ri}({cnt})" for ch, rn, ri, cnt in hs_rec]
        stats["hotspots_par"] = [f"{ch}:{rn}{ri}({cnt})" for ch, rn, ri, cnt in hs_par]
        sel_hs_rec = _res_list_to_sel(rec_sel, hs_rec)
        if sel_hs_rec != "none" and cmd.count_atoms(sel_hs_rec) > 0:
            cmd.select("hotspots_receptor", sel_hs_rec)
            cmd.show("sticks", "hotspots_receptor and (not name N+O or resn PRO)")
            cmd.color(c_hs, "hotspots_receptor and elem C")
            color_heteroatoms(cmd, "hotspots_receptor", pml_log)
            stats["created_objects"].append("hotspots_receptor")
            if pml_log is not None:
                pml_log.extend([
                    f"select hotspots_receptor, {sel_hs_rec}",
                    "show sticks, hotspots_receptor and (not name N+O or resn PRO)",
                    f"color {c_hs}, hotspots_receptor and elem C",
                ])
        if hs_par:
            sel_hs_par = _res_list_to_sel(par_sel, hs_par)
            if sel_hs_par != "none" and cmd.count_atoms(sel_hs_par) > 0:
                cmd.select("hotspots_partner", sel_hs_par)
                cmd.show("sticks", "hotspots_partner and (not name N+O or resn PRO)")
                color_heteroatoms(cmd, "hotspots_partner", pml_log)
                stats["created_objects"].append("hotspots_partner")
                if pml_log is not None:
                    pml_log.extend([
                        f"select hotspots_partner, {sel_hs_par}",
                        "show sticks, hotspots_partner and (not name N+O or resn PRO)",
                    ])

    # 统一先彻底隐藏全部虚线距离数值，避免重叠杂乱
    cmd.hide("labels", "all")
    if pml_log is not None:
        pml_log.append("hide labels, all")

    # 6. 精简残基标签（记录 3D CA 锚点供 2D 外环引线/胶囊引擎使用；仅当 enable_native_labels=True 时写 PyMOL 原生标签供 .pse 手工微调）
    if "labels" in ov_set:
        picked = select_label_candidates(cmd, rec_sel, par_sel, max_labels=5, cutoff=4.5, label_format=label_format)
        stats["label_candidates"] = picked
        if enable_native_labels and picked:
            sel_parts = [
                (f"(chain {p['chain']} and resi {p['resi']})" if p["chain"] and p["chain"] != "_" else f"(resi {p['resi']})")
                for p in picked
            ]
            sel_lbl = f"({rec_sel}) and ({' or '.join(sel_parts)})"
            if cmd.count_atoms(f"({sel_lbl}) and name CA") > 0:
                lcol = "white" if bg_is_dark else "black"
                cmd.set("label_color", lcol)
                cmd.set("label_font_id", 7)
                cmd.set("label_size", 14)
                cmd.set("label_outline_color", "black" if bg_is_dark else "white")
                cmd.set("label_shadow_mode", 0)
                cmd.set("float_labels", 1)
                cmd.set("label_position", [0.9, 0.9, 1.8])
                cmd.label(f"({sel_lbl}) and name CA", '"%s%s" % (resn.capitalize(), resi)')
                if pml_log is not None:
                    pml_log.extend([
                        f"set label_color, {lcol}",
                        "set label_font_id, 7",
                        "set label_size, 14",
                        "set float_labels, 1",
                        'label (' + sel_lbl + ') and name CA, "%s%s" % (resn.capitalize(), resi)',
                    ])

    return stats
