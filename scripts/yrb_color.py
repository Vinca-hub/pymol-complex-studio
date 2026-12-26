# -*- coding: utf-8 -*-
"""
Hagemans et al. (2015) YRB 原子级着色实现（Front. Mol. Biosci. 2:56）
- Yellow: 所有未直接键连 N 或 O 的碳原子（疏水脂肪/芳香碳）
- Red:    Asp/Glu 羧基带负电氧原子（OD1/OD2/OE1/OE2）
- Blue:   Arg/Lys 侧链带正电氮原子（NH1/NH2/NE/NZ）
- Neutral (White/Light Gray): 其余极性骨架及中性原子
"""

from typing import Dict, Optional, Tuple


def _hex_to_rgb(hex_str: str) -> Tuple[float, float, float]:
    h = hex_str.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def apply_yrb(
    cmd,
    selection: str = "all",
    colors: Optional[Dict[str, str]] = None,
    pml_log: Optional[list] = None,
) -> Dict[str, int]:
    """对指定 selection 应用 YRB 原子级着色，并可记录等效 PML 命令。"""
    palette = {
        "yellow": (colors or {}).get("yrb_hydrophobic", "#F2E500"),
        "red": (colors or {}).get("yrb_negative", "#D9362F"),
        "blue": (colors or {}).get("yrb_positive", "#2B6CB0"),
        "neutral": (colors or {}).get("yrb_neutral", "#F4F4F4"),
    }

    for key, hex_code in palette.items():
        cname = f"yrb_{key}"
        rgb = _hex_to_rgb(hex_code)
        cmd.set_color(cname, list(rgb))
        if pml_log is not None:
            pml_log.append(f"set_color {cname}, [{rgb[0]:.4f}, {rgb[1]:.4f}, {rgb[2]:.4f}]")

    # 1. 先全部刷成中性白灰
    cmd.color("yrb_neutral", selection)

    # 2. 疏水碳原子：所有 C 原子中排除直接键连 N 或 O 的 C 原子
    # 借助 PyMOL neighbor 表达式（严格遵循 Hagemans 2015 定义）
    hydrophobic_sel = f"({selection}) and elem C and not (neighbor (elem N or elem O))"
    # 同时排除主链羰基/Cα 已由 neighbor 规则自然处理，额外确保常见芳香环远端碳也被选中
    n_hydro = cmd.count_atoms(hydrophobic_sel)
    if n_hydro > 0:
        cmd.color("yrb_yellow", hydrophobic_sel)

    # 3. 负电荷氧原子（Asp / Glu）
    neg_sel = (
        f"({selection}) and ((resn ASP and name OD1+OD2) or "
        f"(resn GLU and name OE1+OE2))"
    )
    n_neg = cmd.count_atoms(neg_sel)
    if n_neg > 0:
        cmd.color("yrb_red", neg_sel)

    # 4. 正电荷氮原子（Lys / Arg）
    pos_sel = (
        f"({selection}) and ((resn LYS and name NZ) or "
        f"(resn ARG and name NE+NH1+NH2))"
    )
    n_pos = cmd.count_atoms(pos_sel)
    if n_pos > 0:
        cmd.color("yrb_blue", pos_sel)

    # 5. 小分子杂原子（仅当 selection 包含非蛋白配体时做清晰区分）
    het_n = f"({selection}) and hetatm and elem N"
    het_o = f"({selection}) and hetatm and elem O"
    if cmd.count_atoms(het_n) > 0:
        cmd.color("yrb_blue", het_n)
    if cmd.count_atoms(het_o) > 0:
        cmd.color("yrb_red", het_o)

    if pml_log is not None:
        pml_log.extend([
            f"color yrb_neutral, {selection}",
            f"color yrb_yellow, {hydrophobic_sel}",
            f"color yrb_red, {neg_sel}",
            f"color yrb_blue, {pos_sel}",
        ])

    return {
        "hydrophobic_c": n_hydro,
        "negative_o": n_neg,
        "positive_n": n_pos,
    }
