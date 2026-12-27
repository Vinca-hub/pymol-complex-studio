# -*- coding: utf-8 -*-
"""
可插拔相互作用检测后端（interaction_backends.py）：
- builtin    : 内置纯 Python 几何规则引擎（零外部依赖，100% 开箱即用）
- plip       : 调用本机已安装的 PLIP CLI 生成 XML 报告并解析为统一格式（未安装则明确报错）
- auto       : 有 PLIP 优先使用 PLIP，无 PLIP 诚实回退 builtin 并在 metadata 中注明
- custom_json: 读取用户外部提供的 .json 或 .tsv 接触列表（如 Discovery Studio / Maestro / ProLIF 导出）
"""

import csv
import json
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from check_deps import _find_plip_cli
from interactions import CUTOFF_RULES, PRIORITY_ORDER, analyze_complex_interactions


def _find_atom_coord(cmd, sel_prefix: str, chain: str, resi: str, atom_name: str = "") -> Optional[Tuple[float, float, float]]:
    parts = [f"({sel_prefix})"]
    if chain and chain != "_":
        parts.append(f"chain {chain}")
    if resi:
        parts.append(f"resi {resi}")
    base = " and ".join(parts)
    for extra in ([f"name {atom_name}", "name CA", ""] if atom_name else ["name CA", ""]):
        expr = f"{base} and {extra}" if extra else base
        try:
            m = cmd.get_model(expr)
            if m.atom:
                return tuple(float(v) for v in m.atom[0].coord)
        except Exception:
            continue
    return None


def _load_custom_contacts(cmd, rec_sel: str, par_sel: str, path: Path, is_ligand: bool) -> Dict:
    """从外部 .json 或 .tsv 导入自定义相互作用清单，并从 PyMOL 补齐 3D 原子坐标。"""
    if not path.exists():
        raise FileNotFoundError(f"找不到外部相互作用文件: {path}")
    raw_rows: List[Dict] = []
    if path.suffix.lower() == ".tsv":
        with path.open("r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                raw_rows.append(row)
    elif path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                raw_rows.append(row)
    else:
        obj = json.loads(path.read_text(encoding="utf-8-sig"))
        raw_rows = obj if isinstance(obj, list) else obj.get("contacts", obj.get("edges", []))

    edges, all_contacts, rec_nodes, par_nodes = [], [], {}, {}
    for i, r in enumerate(raw_rows, 1):
        rc = str(r.get("rec_chain") or "_").strip() or "_"
        rn = str(r.get("rec_resn") or "UNK").strip().upper()
        ri = str(r.get("rec_resi") or "0").strip()
        ra = str(r.get("rec_atom") or "").strip()
        pc = str(r.get("par_chain") or "_").strip() or "_"
        pn = str(r.get("par_resn") or ("LIG" if is_ligand else "UNK")).strip().upper()
        pi = str(r.get("par_resi") or "1").strip()
        pa = str(r.get("par_atom") or "").strip()
        kind = str(r.get("kind") or "hbond").strip().lower()
        dist = float(r.get("dist_A") or r.get("dist") or 3.0)
        angle = r.get("angle_deg") or r.get("angle")
        angle = float(angle) if (angle not in (None, "")) else None
        nm = str(r.get("status") or "").lower() == "near_miss" or bool(r.get("near_miss", False))

        r_coord = _find_atom_coord(cmd, rec_sel, rc, ri, ra) or (0.0, 0.0, 0.0)
        p_coord = _find_atom_coord(cmd, par_sel, pc if not is_ligand else "", pi if not is_ligand else "", pa) or (0.0, 0.0, 0.0)
        rk = f"{rc}:{rn}:{ri}"
        pk = "LIG" if is_ligand else f"{pc}:{pn}:{pi}"
        entry = {
            "edge_id": str(r.get("edge_id") or f"C{i:03d}"),
            "rec": rk, "par": pk,
            "rec_chain": rc, "rec_resn": rn, "rec_resi": ri, "rec_atom": ra,
            "par_chain": pc, "par_resn": pn, "par_resi": pi, "par_atom": pa,
            "kind": kind, "dist": round(dist, 2), "angle": angle,
            "near_miss": nm, "bridge_water": str(r.get("bridge_water") or ""),
            "ratom_coord": r_coord, "patom_coord": p_coord,
        }
        all_contacts.append(entry)
        if not nm:
            edges.append(entry)
            rec_nodes.setdefault(rk, {"chain": rc, "resn": rn, "resi": ri, "coord": r_coord})
            par_nodes.setdefault(pk, {"chain": pc, "resn": pn, "resi": pi, "coord": p_coord})

    edges.sort(key=lambda e: (-PRIORITY_ORDER.get(e["kind"], 0), e["dist"]))
    return {
        "method": f"custom_file:{path.name}",
        "edges": edges,
        "all_contacts": all_contacts,
        "rec_nodes": rec_nodes,
        "par_nodes": par_nodes,
        "lig_atoms": [],
        "cutoff_rules": CUTOFF_RULES,
    }


def _parse_plip_xml(xml_path: Path, cmd, rec_sel: str, par_sel: str, is_ligand: bool) -> Dict:
    """将 PLIP 输出的 report.xml 解析为统一 contacts 字典。"""
    tree = ET.parse(str(xml_path))
    root = tree.getroot()
    edges, rec_nodes, par_nodes = [], {}, {}
    idx = 1

    tag_map = [
        (".//hydrogen_bond", "hbond", "dist_h-a", "don_angle"),
        (".//salt_bridge", "saltbridge", "dist", None),
        (".//pi_stack", "pi_stack", "centdist", "angle"),
        (".//hydrophobic_interaction", "hydrophobic", "dist", None),
        (".//halogen_bond", "halogen", "dist", "don_angle"),
        (".//pi_cation_interaction", "cation_pi", "dist", None),
        (".//metal_complex", "metal", "dist", None),
        (".//water_bridge", "water_bridge", "dist_a-w", None),
    ]
    for xpath, kind, d_tag, a_tag in tag_map:
        for node in root.findall(xpath):
            rc = (node.findtext("reschain") or "_").strip()
            rn = (node.findtext("restype") or "UNK").strip().upper()
            ri = (node.findtext("resnr") or "0").strip()
            pc = (node.findtext("reschain_lig") or "_").strip()
            pn = (node.findtext("restype_lig") or ("LIG" if is_ligand else "UNK")).strip().upper()
            pi = (node.findtext("resnr_lig") or "1").strip()
            d_txt = node.findtext(d_tag) or node.findtext("dist") or "3.2"
            a_txt = node.findtext(a_tag) if a_tag else None
            dist = round(float(d_txt), 2)
            angle = round(float(a_txt), 1) if a_txt else None
            rk = f"{rc}:{rn}:{ri}"
            pk = "LIG" if is_ligand else f"{pc}:{pn}:{pi}"
            r_coord = _find_atom_coord(cmd, rec_sel, rc, ri) or (0.0, 0.0, 0.0)
            p_coord = _find_atom_coord(cmd, par_sel, pc if not is_ligand else "", pi if not is_ligand else "") or (0.0, 0.0, 0.0)
            entry = {
                "edge_id": f"P{idx:03d}",
                "rec": rk, "par": pk,
                "rec_chain": rc, "rec_resn": rn, "rec_resi": ri, "rec_atom": "",
                "par_chain": pc, "par_resn": pn, "par_resi": pi, "par_atom": "",
                "kind": kind, "dist": dist, "angle": angle,
                "near_miss": False, "bridge_water": (node.findtext("water_idx") or ""),
                "ratom_coord": r_coord, "patom_coord": p_coord,
            }
            edges.append(entry)
            rec_nodes.setdefault(rk, {"chain": rc, "resn": rn, "resi": ri, "coord": r_coord})
            par_nodes.setdefault(pk, {"chain": pc, "resn": pn, "resi": pi, "coord": p_coord})
            idx += 1

    return {
        "method": "plip_xml",
        "edges": edges,
        "all_contacts": list(edges),
        "rec_nodes": rec_nodes,
        "par_nodes": par_nodes,
        "lig_atoms": [],
        "cutoff_rules": CUTOFF_RULES,
    }


def run_interaction_backend(
    backend: str,
    cmd,
    pdb_path: Optional[str],
    rec_sel: str,
    par_sel: str,
    is_ligand: bool = False,
    cutoffs: Optional[Dict[str, float]] = None,
    interactions_file: Optional[str] = None,
    pymol_py: Optional[str] = None,
    include_near_miss: bool = True,
) -> Dict:
    """按指定后端返回统一的相互作用分析字典（backend: auto|builtin|plip|custom_json）。"""
    b = (backend or "auto").strip().lower()
    if b == "custom_json":
        if not interactions_file:
            raise ValueError("interaction-backend=custom_json 必须提供 --interactions-file <path.json|.tsv>")
        return _load_custom_contacts(cmd, rec_sel, par_sel, Path(interactions_file), is_ligand=is_ligand)

    if b in ("plip", "auto"):
        plip_cli = _find_plip_cli(pymol_py)
        if plip_cli and pdb_path and Path(pdb_path).exists():
            with tempfile.TemporaryDirectory() as td:
                r = subprocess.run([plip_cli, "-f", str(pdb_path), "-x", "-o", td], capture_output=True, text=True, timeout=120)
                xml_p = Path(td) / "report.xml"
                if r.returncode == 0 and xml_p.exists():
                    return _parse_plip_xml(xml_p, cmd, rec_sel, par_sel, is_ligand=is_ligand)
            if b == "plip":
                raise RuntimeError(f"调用 PLIP 失败（exit={r.returncode}）: {r.stderr.strip()[:300]}")
        elif b == "plip":
            raise RuntimeError(
                "本机未检测到 PLIP（plip/plipcmd）。请先运行: python scripts/check_deps.py "
                "或安装独立环境: conda create -y -n plip -c conda-forge plip（预计 2–5 分钟），"
                "或改用 --interaction-backend builtin / --interactions-file 导入外部 TSV/JSON。"
            )

    res = analyze_complex_interactions(
        cmd, rec_sel, par_sel,
        is_ligand=is_ligand,
        include_near_miss=include_near_miss,
        cutoffs=cutoffs,
    )
    return res
