# -*- coding: utf-8 -*-
"""
非共价相互作用检测与可视化模块（零外部 PLIP/ProLIF 依赖，geometric_rule_based）：
- 氢键（hbonds / hbond）         : 极性 N/O 间 <= 3.5 Å（near-miss 3.5–4.2 Å）
- 盐桥（saltbridge）             : Asp/Glu 羧基氧 <-> Lys/Arg/His 碱性氮或配体氮, <= 4.0 Å
- π-π 堆积（pi_stack）           : 芳香环质心 <= 5.6 Å
- 疏水接触（hydrophobic）        : 非极性纯碳间 <= 3.9 Å
- 卤键（halogen）                : F/Cl/Br/I <-> O/N/S <= 3.8 Å，优先检验 C-X...O/N 角 >= 140°
- 阳离子–π（cation_pi）          : Lys/Arg 正电氮或配体氮 <-> 芳香环质心 <= 6.0 Å
- 金属配位（metal）              : MG/ZN/FE/MN/CA/CU/CO/NI/CD <-> O/N/S <= 2.8 Å
- 水桥（water_bridge）           : 单个结晶水氧同时连接受体侧与伴侣/配体侧 N/O（各 <= 3.5 Å）
- 热点残基（hotspots）           : 按界面接触重原子数挑选 Top-K 关键锚定残基
- 精简标签（labels）             : 对发生接触或热点残基标注 "ResnResi"
"""

from typing import Dict, List, Optional, Tuple
import math
import numpy as np

AROMATIC_AA = {
    "PHE": ["CG", "CD1", "CD2", "CE1", "CE2", "CZ"],
    "TYR": ["CG", "CD1", "CD2", "CE1", "CE2", "CZ"],
    "TRP": ["CD2", "CE2", "CE3", "CZ2", "CZ3", "CH2"],
    "HIS": ["CG", "ND1", "CD2", "CE1", "NE2"],
}
ACIDIC_AA = {"ASP", "GLU"}
BASIC_AA = {"LYS", "ARG"}
ACID_ATOMS = {"OD1", "OD2", "OE1", "OE2"}
BASE_ATOMS = {"NZ", "NE", "NH1", "NH2"}
HALOGEN_ELEMS = {"F", "CL", "BR", "I"}
METAL_RESNS = {"MG", "ZN", "FE", "FE2", "MN", "CA", "CU", "CO", "NI", "CD"}
WATER_RESNS = {"HOH", "WAT", "TIP3", "SOL"}

ONE_LETTER = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C", "GLN": "Q", "GLU": "E",
    "GLY": "G", "HIS": "H", "ILE": "I", "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F",
    "PRO": "P", "SER": "S", "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V",
}

CUTOFF_RULES = {
    "hbond": "N/O···N/O ≤ 3.5 Å",
    "saltbridge": "acidic O···basic N ≤ 4.0 Å",
    "pi_stack": "aromatic ring centroids 2.8–5.6 Å",
    "hydrophobic": "nonpolar C···C ≤ 3.9 Å",
    "halogen": "F/Cl/Br/I···O/N/S ≤ 3.8 Å (angle ≥ 140° preferred)",
    "cation_pi": "cationic N···ring centroid ≤ 6.0 Å",
    "metal": "metal ion···O/N/S ≤ 2.8 Å",
    "water_bridge": "water O bridged to both sides, each ≤ 3.5 Å",
}

PRIORITY_ORDER = {
    "metal": 6,
    "saltbridge": 5,
    "cation_pi": 4,
    "hbond": 3,
    "halogen": 3,
    "water_bridge": 2,
    "pi_stack": 2,
    "hydrophobic": 1,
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


def _angle_deg(a, b, c) -> Optional[float]:
    """计算 ∠ABC（顶点在 B）角度（度）。"""
    v1 = np.array([a[0] - b[0], a[1] - b[1], a[2] - b[2]], dtype=np.float64)
    v2 = np.array([c[0] - b[0], c[1] - b[1], c[2] - b[2]], dtype=np.float64)
    n1 = float(np.linalg.norm(v1))
    n2 = float(np.linalg.norm(v2))
    if n1 < 1e-4 or n2 < 1e-4:
        return None
    cos_v = max(-1.0, min(1.0, float(np.dot(v1, v2) / (n1 * n2))))
    return round(math.degrees(math.acos(cos_v)), 1)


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
            grouped.setdefault((at.chain or "_", at.resn, str(at.resi)), []).append(tuple(at.coord))
    rings = []
    for (ch, rn, ri), coords in grouped.items():
        if len(coords) >= 5:
            rings.append({"id": f"{ch}:{rn}:{ri}", "center": _centroid(coords), "chain": ch, "resn": rn, "resi": ri})
    return rings


def _ligand_aromatic_clusters(cmd, sel: str) -> List[Dict]:
    """用简单成环邻接（5/6 元碳/氮环）检测有机小分子中的平面芳香环中心。"""
    model = cmd.get_model(f"({sel}) and (elem C or elem N)")
    if not model.atom:
        return []
    coords = [tuple(a.coord) for a in model.atom]
    n = len(coords)
    adj: List[set] = [set() for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = _dist(coords[i], coords[j])
            if 1.22 <= d <= 1.54:
                adj[i].add(j)
                adj[j].add(i)

    found_sets = set()
    rings = []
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
                        ctr = _centroid(rc)
                        if max(_dist(p, ctr) for p in rc) <= 1.62:
                            rings.append({"id": "LIG", "center": ctr, "chain": "_", "resn": model.atom[0].resn, "resi": "1"})
                if len(path) == 6:
                    continue
            if len(path) < 6:
                for nxt in adj[curr]:
                    if nxt > start and nxt not in path:
                        stack.append((nxt, path + [nxt]))
    return rings


def _rings_from_atoms(atoms: list, is_ligand_flag: bool = False) -> List[Dict]:
    if not is_ligand_flag:
        grp: Dict[str, List] = {}
        for a in atoms:
            rn = a.resn.upper()
            if rn in AROMATIC_AA and a.name in AROMATIC_AA[rn]:
                grp.setdefault(f"{a.chain or '_'}:{a.resn}:{a.resi}", []).append(a)
        out = []
        for k, al in grp.items():
            if len(al) >= 5:
                c = tuple(np.mean([x.coord for x in al], axis=0))
                out.append({"key": k, "meta": {"chain": al[0].chain or "_", "resn": al[0].resn, "resi": str(al[0].resi), "coord": c}, "center": c})
        return out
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
                    rc = [coords[k] for k in path]
                    ctr = _centroid(rc)
                    if max(_dist(p, ctr) for p in rc) <= 1.62:
                        rings.append({"key": "LIG", "meta": {"chain": "_", "resn": cn_atoms[0].resn, "resi": "1", "coord": ctr}, "center": ctr})
                if len(path) == 6:
                    continue
            if len(path) < 6:
                for nxt in adj[cur]:
                    if nxt > s and nxt not in path:
                        stack.append((nxt, path + [nxt]))
    return rings


def _nearest_carbon(atom, pool: list) -> Optional[Tuple[float, float, float]]:
    best_d, best_c = 99.0, None
    for other in pool:
        if other is atom:
            continue
        sym = (getattr(other, "symbol", "") or "").upper()
        if sym != "C":
            continue
        d = _dist(atom.coord, other.coord)
        if 1.1 <= d <= 2.3 and d < best_d:
            best_d, best_c = d, tuple(other.coord)
    return best_c


DEFAULT_CUTOFFS = {
    "hbond": 3.5,
    "saltbridge": 4.0,
    "hydrophobic": 3.9,
    "pi_stack": 5.6,
    "halogen": 3.8,
    "cation_pi": 6.0,
    "metal": 2.8,
    "water_bridge": 3.5,
    "hotspot": 4.5,
    "pocket": 4.5,
}


def resolve_cutoffs(cutoffs: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    out = dict(DEFAULT_CUTOFFS)
    if cutoffs:
        for k, v in cutoffs.items():
            if v is not None and k in out:
                out[k] = float(v)
    return out


def analyze_complex_interactions(
    cmd,
    rec_sel: str,
    par_sel: str,
    is_ligand: bool = False,
    include_near_miss: bool = True,
    near_miss_max: float = 4.5,
    state: int = 1,
    cutoffs: Optional[Dict[str, float]] = None,
) -> Dict:
    """
    统一几何规则非共价相互作用分析器（支持自定义全部距离阈值 cutoffs）。
    """
    cf = resolve_cutoffs(cutoffs)
    c_hb = cf["hbond"]
    c_sb = cf["saltbridge"]
    c_hp = cf["hydrophobic"]
    c_pi = cf["pi_stack"]
    c_hal = cf["halogen"]
    c_cp = cf["cation_pi"]
    c_met = cf["metal"]
    c_wb = cf["water_bridge"]
    near_miss_max = max(near_miss_max, c_hb + 0.5, c_sb + 0.3, c_hp + 0.4)
    rules_eff = {
        "hbond": f"N/O···N/O ≤ {c_hb:.1f} Å",
        "saltbridge": f"acidic O···basic N ≤ {c_sb:.1f} Å",
        "pi_stack": f"aromatic ring centroids 2.8–{c_pi:.1f} Å",
        "hydrophobic": f"nonpolar C···C ≤ {c_hp:.1f} Å",
        "halogen": f"F/Cl/Br/I···O/N/S ≤ {c_hal:.1f} Å (angle ≥ 140° preferred)",
        "cation_pi": f"cationic N···ring centroid ≤ {c_cp:.1f} Å",
        "metal": f"metal ion···O/N/S ≤ {c_met:.1f} Å",
        "water_bridge": f"water O bridged to both sides, each ≤ {c_wb:.1f} Å",
    }
    m_rec = cmd.get_model(rec_sel, state=state)
    m_par = cmd.get_model(par_sel, state=state)
    rec_atoms = [a for a in m_rec.atom if (getattr(a, "symbol", "") or "").upper() != "H"]
    par_atoms = [a for a in m_par.atom if (getattr(a, "symbol", "") or "").upper() != "H"]

    if not rec_atoms or not par_atoms:
        return {
            "method": "geometric_rule_based",
            "edges": [],
            "all_contacts": [],
            "rec_nodes": {},
            "par_nodes": {},
            "lig_atoms": [],
            "cutoff_rules": rules_eff,
        }

    par_coords = np.array([a.coord for a in par_atoms], dtype=np.float32)
    rec_coords = np.array([a.coord for a in rec_atoms], dtype=np.float32)
    rec_keep = [a for i, a in enumerate(rec_atoms) if float(np.min(np.sum((par_coords - rec_coords[i]) ** 2, axis=1))) <= 42.0]
    par_keep = [a for j, a in enumerate(par_atoms) if float(np.min(np.sum((rec_coords - par_coords[j]) ** 2, axis=1))) <= 42.0]

    edges_map: Dict[Tuple[str, str, str], Dict] = {}
    all_map: Dict[Tuple[str, str, str, bool], Dict] = {}
    rec_nodes: Dict[str, Dict] = {}
    par_nodes: Dict[str, Dict] = {}

    def record(rk, rmeta, pk, pmeta, kind, d, patom_coord, ratom_coord, ratom_name="", patom_name="", angle=None, near_miss=False, bridge_water=""):
        k_all = (rk, pk, kind, near_miss)
        entry = {
            "rec": rk,
            "par": pk,
            "rec_chain": rmeta["chain"],
            "rec_resn": rmeta["resn"],
            "rec_resi": rmeta["resi"],
            "rec_atom": ratom_name,
            "par_chain": pmeta["chain"],
            "par_resn": pmeta["resn"],
            "par_resi": pmeta["resi"],
            "par_atom": patom_name,
            "kind": kind,
            "dist": round(float(d), 2),
            "angle": angle,
            "near_miss": bool(near_miss),
            "bridge_water": bridge_water,
            "patom_coord": tuple(float(x) for x in patom_coord),
            "ratom_coord": tuple(float(x) for x in ratom_coord),
        }
        if k_all not in all_map or d < all_map[k_all]["dist"]:
            all_map[k_all] = entry
        if not near_miss:
            rec_nodes.setdefault(rk, rmeta)
            par_nodes.setdefault(pk, pmeta)
            k_main = (rk, pk, kind)
            if k_main not in edges_map or d < edges_map[k_main]["dist"]:
                edges_map[k_main] = entry

    # 1. 成对原子级：saltbridge / hbond / halogen / hydrophobic (+ near_miss)
    for ra in rec_keep:
        rsym = (getattr(ra, "symbol", "") or "").upper()
        rkey = f"{ra.chain or '_'}:{ra.resn}:{ra.resi}"
        rmeta = {"chain": ra.chain or "_", "resn": ra.resn, "resi": str(ra.resi), "coord": tuple(ra.coord)}
        r_acid = ra.resn.upper() in ACIDIC_AA and ra.name in ACID_ATOMS
        r_base = ra.resn.upper() in BASIC_AA and ra.name in BASE_ATOMS
        for pa in par_keep:
            d = _dist(ra.coord, pa.coord)
            if d > max(near_miss_max, 4.2):
                continue
            psym = (getattr(pa, "symbol", "") or "").upper()
            pkey = "LIG" if is_ligand else f"{pa.chain or '_'}:{pa.resn}:{pa.resi}"
            pmeta = {"chain": pa.chain or "_", "resn": pa.resn, "resi": str(pa.resi), "coord": tuple(pa.coord)}
            p_acid = (pa.resn.upper() in ACIDIC_AA and pa.name in ACID_ATOMS) or (is_ligand and psym == "O")
            p_base = (pa.resn.upper() in BASIC_AA and pa.name in BASE_ATOMS) or (is_ligand and psym == "N")

            # 盐桥
            if (r_acid and p_base) or (r_base and p_acid):
                if d <= c_sb:
                    record(rkey, rmeta, pkey, pmeta, "saltbridge", d, pa.coord, ra.coord, ra.name, pa.name)
                    continue
                if include_near_miss and d <= near_miss_max:
                    record(rkey, rmeta, pkey, pmeta, "saltbridge", d, pa.coord, ra.coord, ra.name, pa.name, near_miss=True)
                    continue
            # 卤键（C-X···O/N/S）
            if (rsym in HALOGEN_ELEMS and psym in ("O", "N", "S")) or (psym in HALOGEN_ELEMS and rsym in ("O", "N", "S")):
                if d <= c_hal:
                    if psym in HALOGEN_ELEMS:
                        c_nbr = _nearest_carbon(pa, par_atoms)
                        ang = _angle_deg(c_nbr, pa.coord, ra.coord) if c_nbr else None
                    else:
                        c_nbr = _nearest_carbon(ra, rec_atoms)
                        ang = _angle_deg(c_nbr, ra.coord, pa.coord) if c_nbr else None
                    is_nm = (ang is not None and ang < 130.0)
                    record(rkey, rmeta, pkey, pmeta, "halogen", d, pa.coord, ra.coord, ra.name, pa.name, angle=ang, near_miss=is_nm)
                    if not is_nm:
                        continue
            # 氢键
            if rsym in ("N", "O") and psym in ("N", "O"):
                if d <= c_hb:
                    record(rkey, rmeta, pkey, pmeta, "hbond", d, pa.coord, ra.coord, ra.name, pa.name)
                    continue
                if include_near_miss and d <= near_miss_max:
                    record(rkey, rmeta, pkey, pmeta, "hbond", d, pa.coord, ra.coord, ra.name, pa.name, near_miss=True)
                    continue
            # 疏水接触
            if rsym == "C" and psym == "C":
                if d <= c_hp:
                    record(rkey, rmeta, pkey, pmeta, "hydrophobic", d, pa.coord, ra.coord, ra.name, pa.name)
                elif include_near_miss and d <= near_miss_max:
                    record(rkey, rmeta, pkey, pmeta, "hydrophobic", d, pa.coord, ra.coord, ra.name, pa.name, near_miss=True)

    # 2. π-π 堆积 & 阳离子–π
    rr = _rings_from_atoms(rec_keep, False)
    pr = _rings_from_atoms(par_keep, is_ligand)
    for rring in rr:
        for pring in pr:
            d = _dist(rring["center"], pring["center"])
            if 2.8 <= d <= c_pi:
                record(rring["key"], rring["meta"], pring["key"], pring["meta"], "pi_stack", d, pring["center"], rring["center"], "RING", "RING")

    # 阳离子–π：正电 N ↔ 芳香环心（≤ 6.0 Å）；配体端排除芳香杂环氮和酰胺氮，仅保留形式正电荷或脂肪胺 N，防止误报
    rec_cats = [a for a in rec_keep if a.resn.upper() in BASIC_AA and a.name in BASE_ATOMS]
    def _is_cationic_lig_n(atom) -> bool:
        if (getattr(atom, "symbol", "") or "").upper() != "N":
            return False
        if getattr(atom, "formal_charge", 0) and atom.formal_charge > 0:
            return True
        nbrs_c = [o for o in par_atoms if o is not atom and (getattr(o, "symbol", "") or "").upper() == "C" and 1.1 <= _dist(atom.coord, o.coord) <= 1.62]
        if len(nbrs_c) < 1:
            return False
        # 芳香 C-N 键长通常 1.32–1.38 Å；脂肪胺 sp3 C-N 键长通常 1.44–1.52 Å
        if any(_dist(atom.coord, c.coord) < 1.41 for c in nbrs_c):
            return False
        # 排除酰胺 N（邻接 C 上连有 O，C-O <= 1.30 Å）
        for c in nbrs_c:
            if any((getattr(x, "symbol", "") or "").upper() == "O" and _dist(c.coord, x.coord) <= 1.32 for x in par_atoms):
                return False
        return True
    par_cats = [a for a in par_keep if (a.resn.upper() in BASIC_AA and a.name in BASE_ATOMS) or (is_ligand and _is_cationic_lig_n(a))]
    for ca in rec_cats:
        rk = f"{ca.chain or '_'}:{ca.resn}:{ca.resi}"
        rm = {"chain": ca.chain or "_", "resn": ca.resn, "resi": str(ca.resi), "coord": tuple(ca.coord)}
        for pring in pr:
            d = _dist(ca.coord, pring["center"])
            if d <= c_cp:
                record(rk, rm, pring["key"], pring["meta"], "cation_pi", d, pring["center"], ca.coord, ca.name, "RING")
    for ca in par_cats:
        pk = "LIG" if is_ligand else f"{ca.chain or '_'}:{ca.resn}:{ca.resi}"
        pm = {"chain": ca.chain or "_", "resn": ca.resn, "resi": str(ca.resi), "coord": tuple(ca.coord)}
        for rring in rr:
            d = _dist(ca.coord, rring["center"])
            if d <= c_cp:
                record(rring["key"], rring["meta"], pk, pm, "cation_pi", d, ca.coord, rring["center"], "RING", ca.name)

    # 3. 金属配位（场景中存在的金属离子同时配位受体/伴侣）
    metal_expr = "resn " + "+".join(sorted(METAL_RESNS))
    try:
        m_met = cmd.get_model(metal_expr, state=state)
        metals = [a for a in m_met.atom if (a.resn.upper() in METAL_RESNS)]
    except Exception:
        metals = []
    for met in metals:
        near_r = [(a, _dist(met.coord, a.coord)) for a in rec_keep if (getattr(a, "symbol", "") or "").upper() in ("O", "N", "S") and _dist(met.coord, a.coord) <= c_met]
        near_p = [(a, _dist(met.coord, a.coord)) for a in par_keep if (getattr(a, "symbol", "") or "").upper() in ("O", "N", "S") and _dist(met.coord, a.coord) <= c_met]
        if near_r and near_p:
            ra, dr = min(near_r, key=lambda x: x[1])
            pa, dp = min(near_p, key=lambda x: x[1])
            rk = f"{ra.chain or '_'}:{ra.resn}:{ra.resi}"
            pk = "LIG" if is_ligand else f"{pa.chain or '_'}:{pa.resn}:{pa.resi}"
            rm = {"chain": ra.chain or "_", "resn": ra.resn, "resi": str(ra.resi), "coord": tuple(ra.coord)}
            pm = {"chain": pa.chain or "_", "resn": pa.resn, "resi": str(pa.resi), "coord": tuple(pa.coord)}
            record(rk, rm, pk, pm, "metal", max(dr, dp), pa.coord, ra.coord, ra.name, pa.name, bridge_water=f"{met.resn}{met.resi}({met.chain or '_'})")

    # 4. 水桥（单个结晶水同时距两侧极性 N/O <= 3.5 Å）
    wat_expr = "resn " + "+".join(sorted(WATER_RESNS)) + " and elem O"
    try:
        m_wat = cmd.get_model(wat_expr, state=state)
        waters = list(m_wat.atom)
    except Exception:
        waters = []
    for w in waters:
        wr = [(a, _dist(w.coord, a.coord)) for a in rec_keep if (getattr(a, "symbol", "") or "").upper() in ("N", "O") and _dist(w.coord, a.coord) <= c_wb]
        wp = [(a, _dist(w.coord, a.coord)) for a in par_keep if (getattr(a, "symbol", "") or "").upper() in ("N", "O") and _dist(w.coord, a.coord) <= c_wb]
        if wr and wp:
            ra, dr = min(wr, key=lambda x: x[1])
            pa, dp = min(wp, key=lambda x: x[1])
            rk = f"{ra.chain or '_'}:{ra.resn}:{ra.resi}"
            pk = "LIG" if is_ligand else f"{pa.chain or '_'}:{pa.resn}:{pa.resi}"
            rm = {"chain": ra.chain or "_", "resn": ra.resn, "resi": str(ra.resi), "coord": tuple(ra.coord)}
            pm = {"chain": pa.chain or "_", "resn": pa.resn, "resi": str(pa.resi), "coord": tuple(pa.coord)}
            record(rk, rm, pk, pm, "water_bridge", max(dr, dp), pa.coord, ra.coord, ra.name, pa.name, bridge_water=f"HOH{w.resi}({w.chain or '_'})")

    # 分配稳定 edge_id 并排序
    def _sort_key(e):
        return (1 if e["near_miss"] else 0, -PRIORITY_ORDER.get(e["kind"], 0), e["dist"], e["rec"], e["par"])

    edges = sorted(edges_map.values(), key=_sort_key)
    for i, e in enumerate(edges, 1):
        e["edge_id"] = f"E{i:03d}"

    # 对 all_contacts 复用主边 edge_id，near_miss 编为 N###
    main_id_lookup = {(e["rec"], e["par"], e["kind"]): e["edge_id"] for e in edges}
    all_contacts = sorted(all_map.values(), key=_sort_key)
    nm_idx = 1
    for e in all_contacts:
        if not e["near_miss"] and (e["rec"], e["par"], e["kind"]) in main_id_lookup:
            e["edge_id"] = main_id_lookup[(e["rec"], e["par"], e["kind"])]
        else:
            e["edge_id"] = f"N{nm_idx:03d}"
            nm_idx += 1

    return {
        "method": "geometric_rule_based",
        "edges": edges,
        "all_contacts": all_contacts,
        "rec_nodes": rec_nodes,
        "par_nodes": par_nodes,
        "lig_atoms": par_atoms if is_ligand else [],
        "cutoff_rules": CUTOFF_RULES,
    }


def find_hotspot_residues(
    cmd,
    source_sel: str,
    target_sel: str,
    cutoff: float = 4.5,
    top_k: int = 5,
) -> List[Tuple[str, str, str, int]]:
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


def _parse_res_token(tok: str) -> Tuple[str, str]:
    s = tok.strip()
    if ":" in s:
        ch, ri = s.split(":", 1)
        return ch.strip(), ri.strip()
    return "", s


def select_label_candidates(
    cmd,
    rec_sel: str,
    par_sel: str,
    max_labels: int = 5,
    cutoff: float = 4.5,
    label_format: str = "short",
    include_residues: Optional[List[str]] = None,
    exclude_residues: Optional[List[str]] = None,
) -> List[Dict]:
    """挑选关键残基：优先包含用户指定 include_residues，跳过 exclude_residues，其余按接触热度自动补齐。"""
    excl = {_parse_res_token(x) for x in (exclude_residues or []) if x.strip()}

    def _is_excluded(ch: str, ri: str) -> bool:
        return (ch, ri) in excl or ("", ri) in excl

    def _fmt_lbl(ch: str, rn: str, ri: str) -> str:
        rn_u = rn.upper()
        if label_format == "oneletter":
            return f"{ONE_LETTER.get(rn_u, rn_u[:1])}{ri}"
        if label_format == "chain" and ch and ch != "_":
            return f"{rn.capitalize()}{ri}({ch})"
        return f"{rn.capitalize()}{ri}"

    picked: List[Dict] = []
    picked_coords: List[Tuple[float, float, float]] = []
    seen_keys = set()

    # 1. 优先强制加入用户手动指定的关键残基（同时兼容受体与伴侣侧）
    if include_residues:
        for tok in include_residues:
            if not tok.strip():
                continue
            ch, ri = _parse_res_token(tok)
            if _is_excluded(ch, ri):
                continue
            expr = f"({rec_sel} or {par_sel}) and name CA and resi {ri}" + (f" and chain {ch}" if ch else "")
            m = cmd.get_model(expr)
            if not m.atom:
                continue
            at = m.atom[0]
            ac = at.chain or "_"
            key = (ac, str(at.resi))
            if key in seen_keys:
                continue
            ri_num = int("".join(c for c in str(at.resi) if c.isdigit()) or "0")
            pos = tuple(float(v) for v in at.coord)
            picked.append({
                "text": _fmt_lbl(ac, at.resn, str(at.resi)),
                "chain": ac,
                "resn": at.resn,
                "resi": str(at.resi),
                "ri_num": ri_num,
                "coord": pos,
                "score": 999,
            })
            picked_coords.append(pos)
            seen_keys.add(key)
        # 若用户显式指定了关键残基，默认精确只标这些残基（避免多塞不需要的）
        if picked:
            return picked[:max(max_labels, len(picked))]

    # 2. 自动按接触原子数挑选
    candidates = find_hotspot_residues(cmd, rec_sel, par_sel, cutoff=cutoff, top_k=24)
    for ch, rn, ri, cnt in candidates:
        if _is_excluded(ch, str(ri)) or (ch, str(ri)) in seen_keys:
            continue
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
        picked.append({
            "text": _fmt_lbl(ch, rn, str(ri)),
            "chain": ch,
            "resn": rn,
            "resi": str(ri),
            "ri_num": ri_num,
            "coord": pos,
            "score": int(cnt),
        })
        picked_coords.append(pos)
        seen_keys.add((ch, str(ri)))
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
    cutoffs: Optional[Dict[str, float]] = None,
    residue_spec: Optional[Dict] = None,
    precomputed_interactions: Optional[Dict] = None,
) -> Dict:
    """绘制选定的相互作用与标签叠加层（支持自定义阈值、关键残基与外部/PLIP 后端）。"""
    cf = resolve_cutoffs(cutoffs)
    rspec = residue_spec or {}
    stats = {
        "method": precomputed_interactions.get("method", "geometric_rule_based") if precomputed_interactions else "geometric_rule_based",
        "cutoffs": cf,
        "hbonds": 0,
        "saltbridges": 0,
        "pi_stacks": 0,
        "hydrophobic": 0,
        "halogen": 0,
        "cation_pi": 0,
        "metal": 0,
        "water_bridge": 0,
        "hotspots_rec": [],
        "hotspots_par": [],
        "label_candidates": [],
        "created_objects": [],
    }
    ov_set = set(overlays or [])
    if rec_sel == par_sel or cmd.count_atoms(rec_sel) == 0 or cmd.count_atoms(par_sel) == 0:
        return stats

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

    def _draw_pseudo_pair(idx: int, prefix: str, p_a, p_b, color_name: str, sphere_r: float = 0.20, gap: float = 0.30):
        p1, p2, dn = f"{prefix}_a_{idx}", f"{prefix}_b_{idx}", f"int_{prefix}_{idx}"
        cmd.pseudoatom(p1, pos=list(p_a))
        cmd.pseudoatom(p2, pos=list(p_b))
        cmd.show("spheres", f"{p1} or {p2}")
        cmd.set("sphere_scale", sphere_r, f"{p1} or {p2}")
        cmd.color(color_name, f"{p1} or {p2}")
        cmd.distance(dn, p1, p2)
        cmd.set("dash_color", color_name, dn)
        cmd.set("dash_gap", gap, dn)
        cmd.hide("labels", dn)
        stats["created_objects"].extend([p1, p2, dn])
        if pml_log is not None:
            pml_log.extend([
                f"pseudoatom {p1}, pos={[round(x, 3) for x in p_a]}",
                f"pseudoatom {p2}, pos={[round(x, 3) for x in p_b]}",
                f"show spheres, {p1} or {p2}",
                f"set sphere_scale, {sphere_r}, {p1} or {p2}",
                f"color {color_name}, {p1} or {p2}",
                f"distance {dn}, {p1}, {p2}",
                f"set dash_color, {color_name}, {dn}",
                f"hide labels, {dn}",
            ])

    # 1. 氢键（mode=2）
    if "hbonds" in ov_set:
        c_hb = _hex_to_color(cmd, "role_hbond", roles.get("hbond", "#2A6F97"), pml_log)
        try:
            cmd.distance("int_hbonds", rec_sel, par_sel, cutoff=cf["hbond"], mode=2)
            cmd.set("dash_color", c_hb, "int_hbonds")
            cmd.color(c_hb, "int_hbonds")
            cmd.set("dash_width", 2.4, "int_hbonds")
            cmd.hide("labels", "int_hbonds")
            stats["created_objects"].append("int_hbonds")
            stats["hbonds"] = 1
            if pml_log is not None:
                pml_log.extend([
                    f"distance int_hbonds, ({rec_sel}), ({par_sel}), {cf['hbond']}, mode=2",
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
        for tag, s1, s2 in [("ab", acid_a, base_b), ("ba", acid_b, base_a)]:
            if cmd.count_atoms(s1) > 0 and cmd.count_atoms(s2) > 0 and cmd.count_atoms(f"({s1}) within {cf['saltbridge']} of ({s2})") > 0:
                dn = f"int_salt_{tag}"
                cmd.distance(dn, s1, s2, cutoff=cf["saltbridge"], mode=0)
                cmd.set("dash_color", c_sb, dn)
                cmd.set("dash_gap", 0.18, dn)
                cmd.hide("labels", dn)
                stats["created_objects"].append(dn)
                created = True
                if pml_log is not None:
                    pml_log.extend([f"distance {dn}, ({s1}), ({s2}), {cf['saltbridge']}, mode=0", f"set dash_color, {c_sb}, {dn}", f"hide labels, {dn}"])
        if created:
            stats["saltbridges"] = 1

    # 3. π-π 堆积
    if "pi_stack" in ov_set:
        c_pi = _hex_to_color(cmd, "role_pi_stack", roles.get("pi_stack", "#7A4988"), pml_log)
        rings_rec = _protein_aromatic_rings(cmd, rec_sel)
        rings_par = _ligand_aromatic_clusters(cmd, par_sel) if complex_type == "ligand" else _protein_aromatic_rings(cmd, par_sel)
        pairs = [(ra, rb, _dist(ra["center"], rb["center"])) for ra in rings_rec for rb in rings_par if 2.8 <= _dist(ra["center"], rb["center"]) <= cf["pi_stack"]]
        for idx, (ra, rb, _) in enumerate(pairs[:4], start=1):
            _draw_pseudo_pair(idx, "pi", ra["center"], rb["center"], c_pi, sphere_r=0.22, gap=0.35)
        stats["pi_stacks"] = len(pairs[:4])

    # 4. 疏水接触
    if "hydrophobic" in ov_set:
        c_hp = _hex_to_color(cmd, "role_hydrophobic", roles.get("hydrophobic", "#D9A05B"), pml_log)
        ca = f"({rec_sel}) and elem C and not (neighbor (elem N or elem O))"
        cb = f"({par_sel}) and elem C and not (neighbor (elem N or elem O))"
        if cmd.count_atoms(f"({ca}) within {cf['hydrophobic']} of ({cb})") > 0:
            cmd.distance("int_hydrophobic", ca, cb, cutoff=cf["hydrophobic"], mode=0)
            cmd.set("dash_color", c_hp, "int_hydrophobic")
            cmd.set("dash_gap", 0.40, "int_hydrophobic")
            cmd.set("dash_radius", 0.06, "int_hydrophobic")
            cmd.hide("labels", "int_hydrophobic")
            stats["created_objects"].append("int_hydrophobic")
            stats["hydrophobic"] = 1
            if pml_log is not None:
                pml_log.extend([f"distance int_hydrophobic, ({ca}), ({cb}), {cf['hydrophobic']}, mode=0", f"set dash_color, {c_hp}, int_hydrophobic", "hide labels, int_hydrophobic"])

    # 5–8. 扩展几何规则作用或 PLIP/外部导入结果
    if ov_set & {"halogen", "cation_pi", "metal", "water_bridge"}:
        ana = precomputed_interactions if precomputed_interactions is not None else analyze_complex_interactions(cmd, rec_sel, par_sel, is_ligand=(complex_type == "ligand"), include_near_miss=False, cutoffs=cf)
        color_cfg = {
            "halogen": ("role_halogen", roles.get("halogen", "#0891B2"), 0.16, 0.24),
            "cation_pi": ("role_cation_pi", roles.get("cation_pi", "#DB2777"), 0.22, 0.34),
            "metal": ("role_metal", roles.get("metal", "#B45309"), 0.26, 0.16),
            "water_bridge": ("role_water_bridge", roles.get("water_bridge", "#0284C7"), 0.20, 0.26),
        }
        for kind in ("halogen", "cation_pi", "metal", "water_bridge"):
            if kind not in ov_set:
                continue
            matched = [e for e in ana["edges"] if e["kind"] == kind]
            if not matched:
                continue
            cname, hx, sr, gp = color_cfg[kind]
            cc = _hex_to_color(cmd, cname, hx, pml_log)
            for idx, e in enumerate(matched[:5], start=1):
                _draw_pseudo_pair(idx, kind, e["ratom_coord"], e["patom_coord"], cc, sphere_r=sr, gap=gp)
            stats[kind] = len(matched[:5])

    # 9. 热点残基（Hotspots）
    if "hotspots" in ov_set:
        c_hs = _hex_to_color(cmd, "role_hotspot", roles.get("hotspot", "#E76F51"), pml_log)
        hs_rec = find_hotspot_residues(cmd, rec_sel, par_sel, cutoff=cf["hotspot"], top_k=4)
        hs_par = [] if complex_type == "ligand" else find_hotspot_residues(cmd, par_sel, rec_sel, cutoff=cf["hotspot"], top_k=4)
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
                pml_log.extend([f"select hotspots_receptor, {sel_hs_rec}", "show sticks, hotspots_receptor and (not name N+O or resn PRO)", f"color {c_hs}, hotspots_receptor and elem C"])
        if hs_par:
            sel_hs_par = _res_list_to_sel(par_sel, hs_par)
            if sel_hs_par != "none" and cmd.count_atoms(sel_hs_par) > 0:
                cmd.select("hotspots_partner", sel_hs_par)
                cmd.show("sticks", "hotspots_partner and (not name N+O or resn PRO)")
                color_heteroatoms(cmd, "hotspots_partner", pml_log)
                stats["created_objects"].append("hotspots_partner")
                if pml_log is not None:
                    pml_log.extend([f"select hotspots_partner, {sel_hs_par}", "show sticks, hotspots_partner and (not name N+O or resn PRO)"])

    cmd.hide("labels", "all")
    if pml_log is not None:
        pml_log.append("hide labels, all")

    # 10. 精简残基标签
    if "labels" in ov_set:
        picked = select_label_candidates(
            cmd, rec_sel, par_sel,
            max_labels=int(rspec.get("max_labels", 5)),
            cutoff=cf["pocket"],
            label_format=label_format,
            include_residues=rspec.get("key_residues"),
            exclude_residues=rspec.get("exclude_residues"),
        )
        stats["label_candidates"] = picked
        if enable_native_labels and picked:
            sel_parts = [(f"(chain {p['chain']} and resi {p['resi']})" if p["chain"] and p["chain"] != "_" else f"(resi {p['resi']})") for p in picked]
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
