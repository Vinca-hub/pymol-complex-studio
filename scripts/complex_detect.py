# -*- coding: utf-8 -*-
"""
通用复合物类型自动识别模块（覆盖 4 类目标）：
1. ligand:   蛋白-小分子对接复合物（自动过滤缓冲盐/水/常见结晶添加剂）
2. peptide:  蛋白-多肽复合物（存在 <= 40 aa 的短肽链且配对较长受体）
3. antibody: 抗体-抗原复合物（依据 PDB 标题关键词 + 3 链 Fv 模式启发式）
4. ppi:      蛋白-蛋白复合物（若存在多套对称拷贝，自动选择接触原子最多的异源链对）
"""

from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
import re

# 常见非活性配体（结晶添加剂、缓冲液、常见单原子离子）
BUFFER_AND_IONS: Set[str] = {
    "HOH", "WAT", "DOD", "H2O",
    "SO4", "PO4", "HPO", "PI", "NO3", "CO3", "SCN",
    "GOL", "EDO", "PEG", "PGE", "PG4", "MPD", "DMS", "DMSO",
    "ACT", "ACY", "FMT", "CIT", "MES", "TRS", "EPE", "HEPES",
    "BME", "DTT", "TCE", "ACE", "NH2", "NME", "UNL",
    "NA", "CL", "K", "MG", "CA", "ZN", "MN", "FE", "CU", "NI", "CO", "BR", "IOD", "CD",
}

ANTIBODY_KEYWORDS = (
    "ANTIBODY", "IMMUNOGLOBULIN", "IGG", "FAB", "FV ", "SCFV",
    "NANOBODY", "VHH", "HEAVY CHAIN", "LIGHT CHAIN", "KAPPA", "LAMBDA",
    "CDR", "MONOCLONAL",
)

PEPTIDE_KEYWORDS = ("PEPTIDE", "PROTEIN/PEPTIDE", "STAPLED", "CYCLIC PEPTIDE")


def _read_pdb_meta(pdb_path: str) -> str:
    """只读提取 PDB 文本中的 HEADER / TITLE / COMPND 供启发式判断。"""
    p = Path(pdb_path)
    if not p.exists():
        return ""
    chunks: List[str] = []
    try:
        with p.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.startswith(("HEADER", "TITLE", "COMPND", "KEYWDS")):
                    chunks.append(line.strip())
                elif line.startswith(("ATOM  ", "HETATM")):
                    break
    except Exception:
        return ""
    return " ".join(chunks).upper()


def _chain_residue_counts(cmd, obj_name: str) -> Dict[str, int]:
    """统计对象内每条蛋白聚合物链的唯一残基数。"""
    model = cmd.get_model(f"({obj_name}) and polymer.protein")
    chain_res: Dict[str, Set[Tuple[str, str]]] = {}
    for at in model.atom:
        ch = at.chain or "_"
        chain_res.setdefault(ch, set()).add((at.resi, at.resn))
    return {ch: len(res) for ch, res in sorted(chain_res.items())}


def _organic_ligands(cmd, obj_name: str) -> List[Tuple[str, str, str, int]]:
    """找出非水、非缓冲液的有机小分子配体，按重原子数降序排列。"""
    model = cmd.get_model(f"({obj_name}) and organic")
    groups: Dict[Tuple[str, str, str], int] = {}
    for at in model.atom:
        if at.resn.upper() in BUFFER_AND_IONS:
            continue
        if (getattr(at, "symbol", "") or "").upper() == "H":
            continue
        key = (at.chain or "_", at.resn, at.resi)
        groups[key] = groups.get(key, 0) + 1
    ranked = sorted(
        [(ch, rn, ri, cnt) for (ch, rn, ri), cnt in groups.items() if cnt >= 6],
        key=lambda x: x[3],
        reverse=True,
    )
    return ranked


def _contact_score(cmd, sel_a: str, sel_b: str, cutoff: float = 5.0) -> int:
    """估算两组选择集之间 5 Å 内的界面原子数。"""
    try:
        a_cnt = cmd.count_atoms(f"({sel_a}) within {cutoff} of ({sel_b})")
        b_cnt = cmd.count_atoms(f"({sel_b}) within {cutoff} of ({sel_a})")
        return a_cnt + b_cnt
    except Exception:
        return 0


def _pick_best_pair(cmd, obj_name: str, chains: List[str]) -> Tuple[str, str]:
    """多链时选出接触最紧密的一对链（优先异源长度不同对），避免对称拷贝干扰出图。"""
    best_pair = (chains[0], chains[1])
    best_score = -1
    for i in range(len(chains)):
        for j in range(i + 1, len(chains)):
            ci, cj = chains[i], chains[j]
            sc = _contact_score(
                cmd,
                f"({obj_name}) and polymer.protein and chain {ci}",
                f"({obj_name}) and polymer.protein and chain {cj}",
            )
            if sc > best_score:
                best_score = sc
                best_pair = (ci, cj)
    return best_pair


def _guess_ab_chains(pdb_meta: str, chain_counts: Dict[str, int]) -> Tuple[List[str], List[str], List[str]]:
    """
    结合 COMPND 字段或链名/长度启发式推断抗体重链 H、轻链 L 与抗原链。
    返回 (heavy_chains, light_chains, antigen_chains)
    """
    chains = list(chain_counts.keys())
    if not chains:
        return [], [], []

    heavy: List[str] = []
    light: List[str] = []
    antigen: List[str] = []

    # 1. 尝试直接解析 COMPND 中的 MOLECULE / CHAIN 段落
    if pdb_meta:
        mol_blocks = re.split(r"COMPND\s+\d+\s+MOL_ID:\s*\d+;", pdb_meta)
        for blk in mol_blocks:
            ch_m = re.search(r"CHAIN:\s*([A-Z0-9,\s]+);", blk)
            if not ch_m:
                continue
            blk_chains = [c.strip() for c in ch_m.group(1).split(",") if c.strip() in chain_counts]
            if not blk_chains:
                continue
            if "HEAVY CHAIN" in blk or "VHH" in blk or "NANOBODY" in blk:
                heavy.extend(blk_chains)
            elif "LIGHT CHAIN" in blk or "KAPPA" in blk or "LAMBDA" in blk:
                light.extend(blk_chains)
            else:
                antigen.extend(blk_chains)

    # 2. 若未能完整解析，使用标准链名 H/L 约定
    if not (heavy or light):
        if "H" in chains:
            heavy = ["H"]
        if "L" in chains:
            light = ["L"]
        if heavy or light:
            antigen = [c for c in chains if c not in heavy and c not in light]

    # 3. 退化到 3 链 Fv 模式（常见如 1VFB: A=轻链107, B=重链116, C=抗原129）
    if not (heavy and light) and len(chains) == 3:
        # 典型 Fv: 两条长度 95~135 的链更可能是 L/H（L 通常略短）
        sorted_by_len = sorted(chains, key=lambda c: chain_counts[c])
        light = [sorted_by_len[0]]
        heavy = [sorted_by_len[1]]
        antigen = [sorted_by_len[2]]

    return heavy, light, antigen


def detect_complex(
    cmd,
    obj_name: str,
    pdb_path: str = "",
    forced_type: Optional[str] = None,
    receptor_chain: Optional[str] = None,
    partner_chain: Optional[str] = None,
    ligand_resn: Optional[str] = None,
    antibody_h: Optional[str] = None,
    antibody_l: Optional[str] = None,
    antigen_chain: Optional[str] = None,
    keep_all_chains: bool = False,
) -> Dict:
    """
    自动识别并划分复合物角色，返回标准选择表达式 dict。
    所有表达式均限定在 `obj_name` 内，避免与其他对象混淆。
    """
    pdb_meta = _read_pdb_meta(pdb_path) if pdb_path else ""
    chain_counts = _chain_residue_counts(cmd, obj_name)
    chains = list(chain_counts.keys())
    ligands = _organic_ligands(cmd, obj_name)
    notes: List[str] = []

    ctype = (forced_type or "auto").lower().strip()
    if ctype == "auto":
        # 优先级：显式参数 > 抗体关键词 > 有有机小分子且单链(或显式指定配体) > 短肽 > 多链 PPI > 有小分子配体
        if antibody_h or antibody_l or antigen_chain:
            ctype = "antibody"
        elif any(k in pdb_meta for k in ANTIBODY_KEYWORDS) and len(chains) >= 2:
            ctype = "antibody"
        elif ligands and (len(chains) <= 1 or ligand_resn):
            ctype = "ligand"
        elif len(chains) >= 2:
            counts_sorted = sorted(chain_counts.values())
            if counts_sorted[0] <= 40 and counts_sorted[-1] >= counts_sorted[0] * 2:
                ctype = "peptide"
            elif any(k in pdb_meta for k in PEPTIDE_KEYWORDS):
                ctype = "peptide"
            elif ligands:
                ctype = "ligand"
            else:
                ctype = "ppi"
        elif ligands:
            ctype = "ligand"
        else:
            ctype = "ppi"

    result: Dict = {
        "complex_type": ctype,
        "chain_counts": chain_counts,
        "detected_ligands": [
            {"chain": ch, "resn": rn, "resi": ri, "heavy_atoms": cnt}
            for ch, rn, ri, cnt in ligands
        ],
        "active_chains": chains,
        "receptor_sel": "",
        "partner_sel": "",
        "ligand_sel": "",
        "antibody_h_sel": "",
        "antibody_l_sel": "",
        "antigen_sel": "",
        "cdr_sel": "",
        "is_multimeric_trimmed": False,
        "notes": notes,
    }

    if ctype == "ligand":
        # 选择目标小分子
        if ligand_resn:
            lig_sel = f"({obj_name}) and resn {ligand_resn.upper()} and not solvent"
            if cmd.count_atoms(lig_sel) == 0:
                notes.append(f"未找到指定配体 resn {ligand_resn}，已回退到最大有机小分子。")
                lig_sel = ""
        else:
            lig_sel = ""

        if not lig_sel and ligands:
            ch, rn, ri, _ = ligands[0]
            lig_sel = f"({obj_name}) and organic and chain {ch} and resn {rn} and resi {ri}"
            if ch == "_":
                lig_sel = f"({obj_name}) and organic and resn {rn} and resi {ri}"
            notes.append(f"自动选定配体: chain={ch}, resn={rn}, resi={ri}")

        if not lig_sel:
            # 退化处理：尝试所有 organic 非水分子
            lig_sel = f"({obj_name}) and organic"
            notes.append("未检测到标准 >=6 重原子配体，已使用全部 organic 原子作为配体。")

        if receptor_chain:
            rec_sel = f"({obj_name}) and polymer.protein and chain {receptor_chain}"
            result["active_chains"] = [receptor_chain]
        elif len(chains) > 1 and not keep_all_chains:
            # 选距离配体最近的一条蛋白链作为主受体
            best_ch = max(
                chains,
                key=lambda c: _contact_score(
                    cmd, f"({obj_name}) and polymer.protein and chain {c}", lig_sel, cutoff=6.0
                ),
            )
            rec_sel = f"({obj_name}) and polymer.protein and chain {best_ch}"
            result["active_chains"] = [best_ch]
            result["is_multimeric_trimmed"] = True
            notes.append(f"检测到多链，已聚焦至与配体接触最紧密的受体链 {best_ch}。")
        else:
            rec_sel = f"({obj_name}) and polymer.protein"

        result["receptor_sel"] = rec_sel
        result["partner_sel"] = lig_sel
        result["ligand_sel"] = lig_sel

    elif ctype == "peptide":
        if receptor_chain and partner_chain:
            rec_ch, pep_ch = receptor_chain, partner_chain
        elif len(chains) >= 2:
            # 最短链（<=40 aa）视作多肽，最长且与其接触的链视作受体
            short_chains = sorted(chains, key=lambda c: chain_counts[c])
            pep_ch = short_chains[0]
            other_chains = [c for c in chains if c != pep_ch]
            rec_ch = max(
                other_chains,
                key=lambda c: _contact_score(
                    cmd,
                    f"({obj_name}) and polymer.protein and chain {c}",
                    f"({obj_name}) and polymer.protein and chain {pep_ch}",
                ),
            )
            if len(chains) > 2 and not keep_all_chains:
                result["is_multimeric_trimmed"] = True
                notes.append(f"多链复合物已聚焦至主受体-多肽对: {rec_ch} - {pep_ch}")
        else:
            rec_ch = chains[0] if chains else "A"
            pep_ch = rec_ch
            notes.append("警告：结构仅检测到单条链，多肽视角将回退为单链展示。")

        result["active_chains"] = [rec_ch, pep_ch] if rec_ch != pep_ch else [rec_ch]
        result["receptor_sel"] = f"({obj_name}) and polymer.protein and chain {rec_ch}"
        result["partner_sel"] = f"({obj_name}) and polymer.protein and chain {pep_ch}"
        notes.append(
            f"受体链 {rec_ch} ({chain_counts.get(rec_ch, 0)} aa) · 多肽链 {pep_ch} ({chain_counts.get(pep_ch, 0)} aa)"
        )

    elif ctype == "antibody":
        if antibody_h or antibody_l or antigen_chain:
            h_chs = [c.strip() for c in (antibody_h or "").split(",") if c.strip()]
            l_chs = [c.strip() for c in (antibody_l or "").split(",") if c.strip()]
            ag_chs = [c.strip() for c in (antigen_chain or "").split(",") if c.strip()]
        else:
            h_chs, l_chs, ag_chs = _guess_ab_chains(pdb_meta, chain_counts)

        if not ag_chs and len(chains) >= 2:
            used = set(h_chs + l_chs)
            ag_chs = [c for c in chains if c not in used]

        if not (h_chs or l_chs) and len(chains) >= 2:
            rec_ch, par_ch = _pick_best_pair(cmd, obj_name, chains)
            h_chs, ag_chs = [rec_ch], [par_ch]
            notes.append("未能自动识别 H/L 链，已按最强接触链对处理。")

        ab_chs = h_chs + l_chs
        h_sel = f"({obj_name}) and polymer.protein and chain {'+'.join(h_chs)}" if h_chs else "none"
        l_sel = f"({obj_name}) and polymer.protein and chain {'+'.join(l_chs)}" if l_chs else "none"
        ab_sel = f"({obj_name}) and polymer.protein and chain {'+'.join(ab_chs)}" if ab_chs else "none"
        ag_sel = f"({obj_name}) and polymer.protein and chain {'+'.join(ag_chs)}" if ag_chs else "none"

        # 近似 CDR 环定义（基于标准 Kabat/Chothia 常见编号窗口；仅作为高亮引导，并写入 notes 提醒）
        cdr_parts = []
        if h_chs:
            cdr_parts.append(f"(chain {'+'.join(h_chs)} and resi 26-35+50-65+95-102)")
        if l_chs:
            cdr_parts.append(f"(chain {'+'.join(l_chs)} and resi 24-34+50-56+89-97)")
        cdr_sel = f"({obj_name}) and ({' or '.join(cdr_parts)})" if cdr_parts else "none"

        result["active_chains"] = ab_chs + ag_chs
        result["antibody_h_sel"] = h_sel
        result["antibody_l_sel"] = l_sel
        result["antigen_sel"] = ag_sel
        result["receptor_sel"] = ab_sel
        result["partner_sel"] = ag_sel
        result["cdr_sel"] = cdr_sel
        notes.append(
            f"抗体链 H={h_chs} L={l_chs} · 抗原链={ag_chs}（CDR 使用 Kabat/Chothia 常见编号窗口近似高亮）"
        )

    else:  # ppi
        if receptor_chain and partner_chain:
            ch_a, ch_b = receptor_chain, partner_chain
        elif len(chains) == 2:
            ch_a, ch_b = chains[0], chains[1]
        elif len(chains) > 2:
            if keep_all_chains:
                ch_a = chains[0]
                ch_b = "+".join(chains[1:])
            else:
                ch_a, ch_b = _pick_best_pair(cmd, obj_name, chains)
                result["is_multimeric_trimmed"] = True
                notes.append(
                    f"检测到 {len(chains)} 条蛋白链（可能含多套生物单元/对称拷贝），已自动聚焦接触最紧的链对 {ch_a} 与 {ch_b}；可用 --keep-all-chains 保留全部。"
                )
        else:
            ch_a = chains[0] if chains else "A"
            ch_b = ch_a
            notes.append("警告：仅检测到单条链。")

        # 保持较长链作 receptor，较短链作 partner（视觉平衡更好）
        if ch_a in chain_counts and ch_b in chain_counts and chain_counts[ch_b] > chain_counts[ch_a]:
            ch_a, ch_b = ch_b, ch_a

        result["active_chains"] = [ch_a, ch_b] if ch_a != ch_b else [ch_a]
        result["receptor_sel"] = f"({obj_name}) and polymer.protein and chain {ch_a}"
        result["partner_sel"] = f"({obj_name}) and polymer.protein and chain {ch_b}"
        notes.append(f"蛋白-蛋白互作对: {ch_a} ({chain_counts.get(ch_a, '?')} aa) ↔ {ch_b} ({chain_counts.get(ch_b, '?')} aa)")

    return result
