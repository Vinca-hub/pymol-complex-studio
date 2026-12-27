# -*- coding: utf-8 -*-
"""
高频结构分析专项视图（Phase 2）：
1. mutation_view（单点突变对比视图）：
   - 支持 WT + Mutant 双结构自动 align（计算全局 RMSD、位点局部 5 Å RMSD、接触增减 diff TSV）
   - 也支持仅传单个 WT PDB + --site <chain:resi> 高亮指定位点与 5 Å 邻域
   - 自动拼成 3 面板对比主图（a 整体定位 + b WT 局部 + c Mutant/邻域特写）并导出 .pse/.pml
2. overlay_view（多结构 / 对接 Top-N Pose 叠合视图）：
   - 自动按受体骨架 align/super 到参考结构，计算每个结构的 Cα RMSD 与配体/伴侣 RMSD
   - 输出 rmst 汇总表 rmsd_summary.tsv + 半透明多色叠合高清图 + .pse/.pml
"""

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import pymol2  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from complex_detect import detect_complex  # noqa: E402
from interactions import color_heteroatoms, analyze_complex_interactions  # noqa: E402

POSE_HEX_PALETTE = [
    "#0F766E",  # ref teal
    "#E05C3E",  # coral
    "#3B82F6",  # royal blue
    "#A855F7",  # violet
    "#D97706",  # amber
    "#EC4899",  # magenta
    "#16A34A",  # emerald
    "#64748B",  # slate
]


def _hex_rgb(hx: str) -> List[float]:
    h = hx.lstrip("#")[:6]
    return [int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0]


def _parse_site(site: str) -> Tuple[str, str]:
    s = (site or "").strip()
    if ":" in s:
        ch, ri = s.split(":", 1)
        return ch.strip(), "".join(c for c in ri if c.isdigit() or c == "-")
    return "", "".join(c for c in s if c.isdigit() or c == "-")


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


def _setup_clean_nature(cmd, bg: str = "#FFFFFF"):
    cmd.set_color("_pcs_bg", _hex_rgb(bg))
    cmd.bg_color("_pcs_bg")
    cmd.set("ray_opaque_background", 1)
    cmd.set("ray_trace_mode", 1)
    cmd.set("ray_trace_color", "gray30")
    cmd.set("ray_trace_gain", 0.008)
    cmd.set("ray_shadow", 0)
    cmd.set("antialias", 2)
    cmd.set("specular", 0.15)
    cmd.set("shininess", 10)
    cmd.set("ambient", 0.42)
    cmd.set("direct", 0.45)
    cmd.set("cartoon_smooth_loops", 1)
    cmd.set("cartoon_fancy_helices", 0)
    cmd.set("stick_radius", 0.18)
    cmd.set("dash_round_ends", 1)
    cmd.set("dash_radius", 0.08)
    cmd.set("dash_gap", 0.28)
    cmd.set("depth_cue", 0)


def _compose_mutation_panel(panel_imgs: List[Tuple[str, str, Path]], title: str, subtitle: str, out_png: Path, bg: str = "#FFFFFF"):
    W, H = 2100, 860
    pad = 24
    top_h = 84
    canvas = Image.new("RGB", (W, H), bg)
    draw = ImageDraw.Draw(canvas)
    ft = _load_font(34, bold=True)
    fs = _load_font(20, bold=False)
    fl = _load_font(26, bold=True)
    ftag = _load_font(19, bold=False)
    draw.text((pad, 18), title, fill="#0F172A", font=ft)
    draw.text((pad, 56), subtitle, fill="#475569", font=fs)

    n = len(panel_imgs)
    slot_w = (W - pad * (n + 1)) // n
    slot_h = H - top_h - pad
    for i, (tag, label, ip) in enumerate(panel_imgs):
        x0 = pad + i * (slot_w + pad)
        y0 = top_h
        x1 = x0 + slot_w
        y1 = y0 + slot_h
        draw.rounded_rectangle([x0, y0, x1, y1], radius=14, fill="#FFFFFF", outline="#CBD5E1", width=2)
        if ip.exists():
            im = Image.open(ip).convert("RGB")
            sc = min((slot_w - 20) / im.width, (slot_h - 60) / im.height)
            nw, nh = max(1, int(im.width * sc)), max(1, int(im.height * sc))
            ri = im.resize((nw, nh), Image.LANCZOS)
            canvas.paste(ri, (x0 + (slot_w - nw) // 2, y0 + 48 + (slot_h - 56 - nh) // 2))
        draw.text((x0 + 16, y0 + 10), tag, fill="#0F172A", font=fl)
        draw.text((x0 + 46, y0 + 15), label, fill="#475569", font=ftag)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out_png), dpi=(240, 240))
    return out_png


def render_mutation_view(
    wt_pdb: str,
    site: str,
    mut_pdb: Optional[str] = None,
    outdir: str = "./pymol_output",
    name: str = "mutation_compare",
    dpi: int = 200,
) -> Dict:
    """渲染单点突变前后 3 面板对比视图（或单结构位点邻域聚焦）。"""
    t0 = time.time()
    out_p = Path(outdir).resolve()
    out_p.mkdir(parents=True, exist_ok=True)
    wt_path = Path(wt_pdb).resolve()
    mut_path = Path(mut_pdb).resolve() if mut_pdb else None
    chain, resi = _parse_site(site)
    if not resi:
        raise ValueError(f"无效位点格式: {site}（示例：A:54 或 54）")
    site_expr = f"(chain {chain} and resi {resi})" if chain else f"(resi {resi})"

    p_ov = out_p / f"{name}_overview.png"
    p_wt = out_p / f"{name}_wt.png"
    p_mut = out_p / f"{name}_mut.png"
    pse_path = out_p / f"{name}.pse"
    pml_path = out_p / f"{name}.pml"
    diff_tsv = out_p / f"{name}_diff.tsv"

    global_rmsd = None
    local_rmsd = None
    wt_resn = "UNK"
    mut_resn = "UNK"
    diff_rows = []

    with pymol2.PyMOL() as pm:
        cmd = pm.cmd
        _setup_clean_nature(cmd, "#FFFFFF")
        cmd.load(str(wt_path), "wt")
        cmd.hide("everything", "all")
        cmd.show("cartoon", "wt and polymer.protein")
        cmd.set_color("wt_base", _hex_rgb("#DCE4EE"))
        cmd.set_color("wt_site", _hex_rgb("#2563EB"))
        cmd.set_color("mut_site", _hex_rgb("#DC2626"))
        cmd.set_color("nb_col", _hex_rgb("#94A3B8"))
        cmd.color("wt_base", "wt")

        wt_site_sel = f"wt and {site_expr}"
        if cmd.count_atoms(wt_site_sel) == 0:
            raise ValueError(f"在 WT 结构中找不到位点 {site_expr}")
        wt_resn = cmd.get_model(f"{wt_site_sel} and name CA").atom[0].resn if cmd.count_atoms(f"{wt_site_sel} and name CA") else "UNK"

        cmd.show("sticks", f"({wt_site_sel}) and not name N+O+C or ({wt_site_sel} and name CA)")
        cmd.color("wt_site", f"({wt_site_sel}) and elem C")
        color_heteroatoms(cmd, wt_site_sel)

        # 邻域残基 5 Å
        cmd.select("wt_nbr", f"byres (wt and polymer.protein and (({wt_site_sel}) expand 4.8) and not ({wt_site_sel}))")
        cmd.show("lines", "wt_nbr")
        cmd.color("nb_col", "wt_nbr and elem C")
        cmd.distance("wt_hb", wt_site_sel, "wt_nbr", cutoff=3.5, mode=2)
        cmd.set("dash_color", "wt_site", "wt_hb")
        cmd.hide("labels", "wt_hb")

        # 计算 WT 位点与邻域的极性/疏水接触
        wt_ana = analyze_complex_interactions(cmd, wt_site_sel, "wt_nbr", is_ligand=False, include_near_miss=False)
        wt_pairs = {(e["par_resn"] + e["par_resi"], e["kind"]): e["dist"] for e in wt_ana["edges"]}

        if mut_path and mut_path.exists():
            cmd.load(str(mut_path), "mut")
            cmd.hide("everything", "mut")
            aln = cmd.align("mut and polymer.protein and name CA", "wt and polymer.protein and name CA")
            global_rmsd = round(float(aln[0]), 3)
            mut_site_sel = f"mut and {site_expr}"
            if cmd.count_atoms(mut_site_sel) > 0:
                mut_resn = cmd.get_model(f"{mut_site_sel} and name CA").atom[0].resn if cmd.count_atoms(f"{mut_site_sel} and name CA") else "UNK"
                try:
                    loc = cmd.rms_cur(f"({mut_site_sel}) and name N+CA+C+O", f"({wt_site_sel}) and name N+CA+C+O")
                    local_rmsd = round(float(loc), 3)
                except Exception:
                    local_rmsd = None
                cmd.show("cartoon", "mut and polymer.protein")
                cmd.set_color("mut_base", _hex_rgb("#F1EAE4"))
                cmd.color("mut_base", "mut")
                cmd.show("sticks", f"({mut_site_sel}) and not name N+O+C or ({mut_site_sel} and name CA)")
                cmd.color("mut_site", f"({mut_site_sel}) and elem C")
                color_heteroatoms(cmd, mut_site_sel)
                cmd.select("mut_nbr", f"byres (mut and polymer.protein and (({mut_site_sel}) expand 4.8) and not ({mut_site_sel}))")
                cmd.show("lines", "mut_nbr")
                cmd.color("nb_col", "mut_nbr and elem C")
                cmd.distance("mut_hb", mut_site_sel, "mut_nbr", cutoff=3.5, mode=2)
                cmd.set("dash_color", "mut_site", "mut_hb")
                cmd.hide("labels", "mut_hb")

                mut_ana = analyze_complex_interactions(cmd, mut_site_sel, "mut_nbr", is_ligand=False, include_near_miss=False)
                mut_pairs = {(e["par_resn"] + e["par_resi"], e["kind"]): e["dist"] for e in mut_ana["edges"]}
                all_keys = sorted(set(wt_pairs) | set(mut_pairs))
                for (nb_lbl, kd) in all_keys:
                    dw = wt_pairs.get((nb_lbl, kd))
                    dm = mut_pairs.get((nb_lbl, kd))
                    status = "kept" if (dw is not None and dm is not None) else ("lost" if dm is None else "gained")
                    diff_rows.append((nb_lbl, kd, status, dw or "", dm or ""))
        else:
            mut_resn = wt_resn
            for (nb_lbl, kd), dw in sorted(wt_pairs.items()):
                diff_rows.append((nb_lbl, kd, "wt_only", dw, ""))

        # a. Overview（只显示 WT 主体 + 高亮位点）
        if mut_path and mut_path.exists():
            cmd.disable("mut")
            cmd.disable("mut_hb")
        cmd.zoom("wt", 4.0)
        cmd.ray(960, 720)
        cmd.png(str(p_ov), dpi=dpi)

        # b. WT Close-up
        cmd.zoom(f"{wt_site_sel} or wt_nbr", 1.8)
        wt_view = list(cmd.get_view())
        cmd.ray(960, 720)
        cmd.png(str(p_wt), dpi=dpi)

        # c. Mutant Close-up（或单结构放大到更紧的位点核心视角）
        if mut_path and mut_path.exists():
            cmd.disable("wt")
            cmd.disable("wt_hb")
            cmd.enable("mut")
            cmd.enable("mut_hb")
            cmd.set_view(wt_view)
            cmd.ray(960, 720)
            cmd.png(str(p_mut), dpi=dpi)
            cmd.enable("wt")
            cmd.enable("wt_hb")
        else:
            cmd.show("sticks", "wt_nbr and not name N+O+C")
            cmd.zoom(wt_site_sel, 3.2)
            cmd.ray(960, 720)
            cmd.png(str(p_mut), dpi=dpi)

        cmd.save(str(pse_path))

    # 写 diff TSV
    with diff_tsv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["neighbor_res", "kind", "change", "wt_dist_A", "mut_dist_A"])
        w.writerows(diff_rows)

    try:
        rel_wt = os.path.relpath(wt_path, out_p).replace("\\", "/")
    except ValueError:
        rel_wt = wt_path.as_posix()
    pml_lines = ["# pymol-complex-studio mutation_view", "reinitialize", f"load {rel_wt}, wt"]
    if mut_path and mut_path.exists():
        try:
            rel_mut = os.path.relpath(mut_path, out_p).replace("\\", "/")
        except ValueError:
            rel_mut = mut_path.as_posix()
        pml_lines.extend([f"load {rel_mut}, mut", "align mut and polymer.protein and name CA, wt and polymer.protein and name CA"])
    pml_lines.append(f"select site_focus, {site_expr}")
    pml_path.write_text("\n".join(pml_lines) + "\n", encoding="utf-8")

    # 拼接 3 面板对比主图
    final_png = out_p / f"{name}_panel_mutation.png"
    sub = f"Site {site} ({wt_resn} -> {mut_resn})" if (mut_path and mut_path.exists()) else f"Site {site} ({wt_resn}) neighborhood focus"
    if global_rmsd is not None:
        sub += f"  |  Global Cα RMSD = {global_rmsd:.3f} Å"
    if local_rmsd is not None:
        sub += f"  |  Site BB RMSD = {local_rmsd:.3f} Å"
    c_lbl = f"Mutant ({mut_resn}{resi})" if (mut_path and mut_path.exists()) else f"Core Sticks ({wt_resn}{resi})"
    _compose_mutation_panel(
        [("a", "Overall Location", p_ov), ("b", f"WT ({wt_resn}{resi})", p_wt), ("c", c_lbl, p_mut)],
        f"Mutation Analysis · {wt_path.stem}",
        sub,
        final_png,
    )

    meta = {
        "ok": True,
        "mode": "mutation_view",
        "site": site,
        "wt_resn": wt_resn,
        "mut_resn": mut_resn,
        "global_ca_rmsd_A": global_rmsd,
        "local_bb_rmsd_A": local_rmsd,
        "diff_count": len(diff_rows),
        "outputs": {
            "final_figure": str(final_png),
            "overview": str(p_ov),
            "wt": str(p_wt),
            "mut": str(p_mut),
            "pse": str(pse_path),
            "pml": str(pml_path),
            "diff_tsv": str(diff_tsv),
        },
        "elapsed_sec": round(time.time() - t0, 2),
    }
    (out_p / f"{name}_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "mode": "mutation_view", "final_figure": str(final_png), "global_rmsd": global_rmsd, "diff_rows": len(diff_rows)}, ensure_ascii=False))
    return meta


def render_overlay_view(
    inputs: List[str],
    ref_pdb: Optional[str] = None,
    outdir: str = "./pymol_output",
    name: str = "overlay_compare",
    dpi: int = 200,
) -> Dict:
    """多结构 / 对接 Top-N Pose 自动 align 叠合 + RMSD 报告。"""
    t0 = time.time()
    paths = [Path(x).resolve() for x in inputs if x and Path(x).exists()]
    if len(paths) < 2:
        raise ValueError("overlay 模式至少需要 2 个存在的 PDB/mmCIF 文件。")
    ref_path = Path(ref_pdb).resolve() if ref_pdb else paths[0]
    if ref_path not in paths:
        paths.insert(0, ref_path)
    out_p = Path(outdir).resolve()
    out_p.mkdir(parents=True, exist_ok=True)

    final_png = out_p / f"{name}.png"
    pse_path = out_p / f"{name}.pse"
    pml_path = out_p / f"{name}.pml"
    rmsd_tsv = out_p / f"{name}_rmsd.tsv"
    rows = []

    with pymol2.PyMOL() as pm:
        cmd = pm.cmd
        _setup_clean_nature(cmd, "#FFFFFF")
        ref_obj = "ref_0"
        cmd.load(str(ref_path), ref_obj)
        ref_ci = detect_complex(cmd, ref_obj, str(ref_path))
        cmd.hide("everything", ref_obj)
        cmd.show("cartoon", f"{ref_obj} and polymer.protein")
        cmd.set_color("ov_ref_rec", _hex_rgb("#DCE4EE"))
        cmd.color("ov_ref_rec", f"{ref_obj} and polymer.protein")
        if ref_ci["complex_type"] == "ligand":
            cmd.show("sticks", ref_ci["partner_sel"])
        else:
            cmd.show("cartoon", ref_ci["partner_sel"])
        cmd.set_color("ov_c0", _hex_rgb(POSE_HEX_PALETTE[0]))
        cmd.color("ov_c0", f"{ref_ci['partner_sel']} and elem C")
        color_heteroatoms(cmd, ref_ci["partner_sel"])
        rows.append((ref_path.name, "reference", 0.0, 0.0, POSE_HEX_PALETTE[0]))

        for idx, p in enumerate([x for x in paths if x != ref_path], start=1):
            obj = f"pose_{idx}"
            col_hx = POSE_HEX_PALETTE[idx % len(POSE_HEX_PALETTE)]
            cmd.load(str(p), obj)
            ci = detect_complex(cmd, obj, str(p))
            cmd.hide("everything", obj)
            aln = cmd.align(f"{ci['receptor_sel']} and name CA", f"{ref_ci['receptor_sel']} and name CA")
            ca_rmsd = round(float(aln[0]), 3)
            # 伙伴/配体 RMSD（未重拟合，反映相对受体口袋的真实偏移！）
            try:
                p_rmsd = round(float(cmd.rms_cur(ci["partner_sel"], ref_ci["partner_sel"])), 3)
            except Exception:
                try:
                    p_rmsd = round(float(cmd.rms_cur(f"{ci['partner_sel']} and name CA", f"{ref_ci['partner_sel']} and name CA")), 3)
                except Exception:
                    p_rmsd = None
            cmd.set_color(f"ov_c{idx}", _hex_rgb(col_hx))
            # 仅当受体明显发生构象变化（RMSD >= 0.6 Å）时才显示半透明对比受体，防止重合 Z-fighting 花斑！
            if ca_rmsd >= 0.6:
                cmd.show("cartoon", f"{ci['receptor_sel']}")
                cmd.set("cartoon_transparency", 0.72, f"{ci['receptor_sel']}")
                cmd.color(f"ov_c{idx}", f"{ci['receptor_sel']}")
            if ci["complex_type"] == "ligand":
                cmd.show("sticks", ci["partner_sel"])
                cmd.set("stick_transparency", 0.15, ci["partner_sel"])
            else:
                cmd.show("cartoon", ci["partner_sel"])
                cmd.set("cartoon_transparency", 0.25, ci["partner_sel"])
            cmd.color(f"ov_c{idx}", f"{ci['partner_sel']} and elem C")
            color_heteroatoms(cmd, ci["partner_sel"])
            rows.append((p.name, f"pose_{idx}", ca_rmsd, "" if p_rmsd is None else p_rmsd, col_hx))

        cmd.zoom(ref_ci["partner_sel"], 7.5 if ref_ci["complex_type"] == "ligand" else 5.0)
        cmd.ray(1280, 960)
        cmd.png(str(final_png), dpi=dpi)
        cmd.save(str(pse_path))

    # 在右下角叠加极简 RMSD 色标图例（直接读图即知哪条色对应哪个 Pose！）
    im = Image.open(final_png).convert("RGBA")
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    f_t = _load_font(18, bold=True)
    f_r = _load_font(15, bold=False)
    box_w, box_h = 370, 42 + len(rows) * 26
    bx0, by0 = im.width - box_w - 22, im.height - box_h - 22
    dr.rounded_rectangle([bx0, by0, bx0 + box_w, by0 + box_h], radius=12, fill=(255, 255, 255, 232), outline=(203, 213, 225, 255), width=2)
    dr.text((bx0 + 14, by0 + 10), "Aligned Overlay · RMSD (Å)", fill=(15, 23, 42, 255), font=f_t)
    for i, (fn, role, r_ca, r_par, hx) in enumerate(rows):
        yy = by0 + 38 + i * 26
        rgb = tuple(int(hx.lstrip("#")[j : j + 2], 16) for j in (0, 2, 4))
        dr.rounded_rectangle([bx0 + 14, yy + 3, bx0 + 30, yy + 17], radius=4, fill=(*rgb, 255))
        lbl = f"{fn[:20]}  Cα:{r_ca}  Par:{r_par if r_par != '' else '—'}"
        dr.text((bx0 + 38, yy + 1), lbl, fill=(30, 41, 59, 255), font=f_r)
    Image.alpha_composite(im, ov).convert("RGB").save(str(final_png), dpi=(dpi, dpi))

    with rmsd_tsv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["file", "role", "receptor_ca_rmsd_A", "partner_rmsd_A", "color_hex"])
        w.writerows(rows)

    pml_lines = ["# pymol-complex-studio overlay_view", "reinitialize"]
    for i, p in enumerate(paths):
        try:
            rp = os.path.relpath(p, out_p).replace("\\", "/")
        except ValueError:
            rp = p.as_posix()
        obj = "ref_0" if p == ref_path else f"pose_{i}"
        pml_lines.append(f"load {rp}, {obj}")
        if obj != "ref_0":
            pml_lines.append(f"align {obj} and name CA, ref_0 and name CA")
    pml_path.write_text("\n".join(pml_lines) + "\n", encoding="utf-8")

    meta = {
        "ok": True,
        "mode": "overlay_view",
        "reference": str(ref_path),
        "count": len(rows),
        "outputs": {
            "final_figure": str(final_png),
            "pse": str(pse_path),
            "pml": str(pml_path),
            "rmsd_tsv": str(rmsd_tsv),
        },
        "elapsed_sec": round(time.time() - t0, 2),
    }
    (out_p / f"{name}_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "mode": "overlay_view", "final_figure": str(final_png), "count": len(rows)}, ensure_ascii=False))
    return meta


def main():
    p = argparse.ArgumentParser(description="Mutation comparison & multi-structure overlay views")
    p.add_argument("--mode", required=True, choices=["mutation", "overlay"])
    p.add_argument("--wt", default=None)
    p.add_argument("--mut", default=None)
    p.add_argument("--site", default=None, help="突变位点，如 A:54")
    p.add_argument("--inputs", default=None, help="逗号分隔多个 PDB/mmCIF 路径（overlay 模式）")
    p.add_argument("--ref", default=None, help="参考结构路径（overlay 模式）")
    p.add_argument("--outdir", default="./pymol_output")
    p.add_argument("--name", default=None)
    p.add_argument("--dpi", type=int, default=200)
    a = p.parse_args()
    if a.mode == "mutation":
        if not a.wt or not a.site:
            p.error("mutation 模式需要 --wt 与 --site")
        render_mutation_view(a.wt, a.site, a.mut, a.outdir, a.name or "mutation_compare", a.dpi)
    else:
        if not a.inputs:
            p.error("overlay 模式需要 --inputs")
        render_overlay_view([x.strip() for x in a.inputs.split(",") if x.strip()], a.ref, a.outdir, a.name or "overlay_compare", a.dpi)


if __name__ == "__main__":
    main()
