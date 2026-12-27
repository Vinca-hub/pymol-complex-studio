# -*- coding: utf-8 -*-
"""
零 MDAnalysis / ProLIF 依赖的多帧 / MD 轨迹接触频率分析与热图生成器（Phase 2）：
- 支持：单文件多 MODEL/state PDB，或逗号分隔的多帧 PDB 文件列表
- 输出：freq_contacts.tsv（残基对 × 作用类型 × 出现帧数 / 总帧数 / 频率 %）
        + freq_contact_map.png（2× 超采样抗锯齿出版级热图，含边缘稳定性柱条）
        + freq_contact_map.svg（无损矢量）
"""

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import pymol2  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from complex_detect import detect_complex  # noqa: E402
from interactions import analyze_complex_interactions, PRIORITY_ORDER  # noqa: E402
from diagram_2d import _SvgCanvas, _hex_rgba, _blend_hex, _load_font, _fmt_res, _int_resi, _pocket_colors, _draw_title  # noqa: E402


def compute_trajectory_frequencies(
    pdb_files: List[str],
    forced_type: str = "auto",
    receptor: Optional[str] = None,
    partner: Optional[str] = None,
    ligand: Optional[str] = None,
    max_frames: int = 50,
) -> Dict:
    """分析多帧 PDB（或多 state 单文件）的残基接触出现频率（%）。"""
    paths = [Path(x).resolve() for x in pdb_files if x and Path(x).exists()]
    if not paths:
        raise FileNotFoundError("找不到任何可用的轨迹 PDB 文件。")

    pair_counts: Dict[Tuple[str, str, str], int] = {}
    pair_dist_sum: Dict[Tuple[str, str, str], float] = {}
    rec_nodes: Dict[str, Dict] = {}
    par_nodes: Dict[str, Dict] = {}
    total_frames = 0
    ctype = forced_type

    with pymol2.PyMOL() as pm:
        cmd = pm.cmd
        if len(paths) == 1:
            cmd.load(str(paths[0]), "traj_obj")
            n_states = max(1, int(cmd.count_states("traj_obj")))
            n_use = min(n_states, max_frames)
            cinfo = detect_complex(cmd, "traj_obj", str(paths[0]), forced_type=forced_type, receptor_chain=receptor, partner_chain=partner, ligand_resn=ligand)
            ctype = cinfo["complex_type"]
            is_lig = (ctype == "ligand")
            for st in range(1, n_use + 1):
                ana = analyze_complex_interactions(cmd, cinfo["receptor_sel"], cinfo["partner_sel"], is_ligand=is_lig, include_near_miss=False, state=st)
                rec_nodes.update(ana["rec_nodes"])
                par_nodes.update(ana["par_nodes"])
                seen_frame = set()
                for e in ana["edges"]:
                    key = (e["rec"], e["par"], e["kind"])
                    if key in seen_frame:
                        continue
                    seen_frame.add(key)
                    pair_counts[key] = pair_counts.get(key, 0) + 1
                    pair_dist_sum[key] = pair_dist_sum.get(key, 0.0) + float(e["dist"])
                total_frames += 1
        else:
            for p in paths[:max_frames]:
                cmd.reinitialize()
                cmd.load(str(p), "traj_obj")
                cinfo = detect_complex(cmd, "traj_obj", str(p), forced_type=forced_type, receptor_chain=receptor, partner_chain=partner, ligand_resn=ligand)
                ctype = cinfo["complex_type"]
                ana = analyze_complex_interactions(cmd, cinfo["receptor_sel"], cinfo["partner_sel"], is_ligand=(ctype == "ligand"), include_near_miss=False, state=1)
                rec_nodes.update(ana["rec_nodes"])
                par_nodes.update(ana["par_nodes"])
                seen_frame = set()
                for e in ana["edges"]:
                    key = (e["rec"], e["par"], e["kind"])
                    if key in seen_frame:
                        continue
                    seen_frame.add(key)
                    pair_counts[key] = pair_counts.get(key, 0) + 1
                    pair_dist_sum[key] = pair_dist_sum.get(key, 0.0) + float(e["dist"])
                total_frames += 1

    records = []
    for (rk, pk, kd), cnt in pair_counts.items():
        pct = round(100.0 * cnt / max(1, total_frames), 1)
        mean_d = round(pair_dist_sum[(rk, pk, kd)] / max(1, cnt), 2)
        records.append({
            "rec": rk,
            "par": pk,
            "kind": kd,
            "frames": cnt,
            "total_frames": total_frames,
            "freq_pct": pct,
            "mean_dist_A": mean_d,
        })
    records.sort(key=lambda r: (-r["freq_pct"], -PRIORITY_ORDER.get(r["kind"], 0), r["mean_dist_A"]))
    return {"complex_type": ctype, "total_frames": total_frames, "records": records, "rec_nodes": rec_nodes, "par_nodes": par_nodes}


def render_frequency_heatmap(freq_data: Dict, out_png: Path, out_svg: Path, style_2d_id: str = "nature_crisp_2d", title: str = "Trajectory Contact Frequency", W: int = 1040, H: int = 760) -> Dict:
    styles_2d = json.loads((SKILL_ROOT / "config" / "styles_2d.json").read_text(encoding="utf-8"))["styles"]
    st = styles_2d.get(style_2d_id, styles_2d["nature_crisp_2d"])
    ss = 2
    records = freq_data["records"]
    rec_nodes = freq_data["rec_nodes"]
    par_nodes = freq_data["par_nodes"]
    total_f = freq_data["total_frames"]

    # 按总出现频率选 Top 15 受体残基 × Top 15 伴侣残基
    r_sum, p_sum = {}, {}
    cell_best: Dict[Tuple[str, str], Dict] = {}
    for rec in records:
        r_sum[rec["rec"]] = r_sum.get(rec["rec"], 0.0) + rec["freq_pct"]
        p_sum[rec["par"]] = p_sum.get(rec["par"], 0.0) + rec["freq_pct"]
        ck = (rec["rec"], rec["par"])
        if ck not in cell_best or rec["freq_pct"] > cell_best[ck]["freq_pct"]:
            cell_best[ck] = rec

    rec_keys = sorted(r_sum, key=lambda k: -r_sum[k])[:15]
    par_keys = sorted(p_sum, key=lambda k: -p_sum[k])[:15]
    rec_keys.sort(key=lambda k: (rec_nodes[k]["chain"], _int_resi(rec_nodes[k]["resi"])))
    par_keys.sort(key=lambda k: (par_nodes[k]["chain"], _int_resi(par_nodes[k]["resi"])))

    nr, nc = max(1, len(par_keys)), max(1, len(rec_keys))
    img = Image.new("RGBA", (W * ss, H * ss), _hex_rgba(st["bg"]))
    draw = ImageDraw.Draw(img, "RGBA")
    svg = _SvgCanvas(W, H, st["bg"], st["card_border"])
    draw.rounded_rectangle([2, 2, W * ss - 2, H * ss - 2], radius=14 * ss, outline=_hex_rgba(st["card_border"]), width=int(1.6 * ss))
    _draw_title(draw, svg, title, f"Multi-Frame Contact Persistence · {total_f} frames analyzed · {len(records)} residue-pair contacts", st, W, ss)

    ml, mr, mt, mb = 132, 128, 130, 140
    cell = min((W - ml - mr) / nc, (H - mt - mb) / nr, 48.0)
    gw, gh = cell * nc, cell * nr
    gx = ml + ((W - ml - mr) - gw) / 2
    gy = mt + ((H - mt - mb) - gh) / 2
    gap = max(2.2, cell * 0.09)

    f_val = _load_font(max(9, int(cell * 0.28)) * ss, bold=True)
    f_lbl = _load_font(10.8 * ss, bold=True)

    low_hx = st["grid_empty"]
    high_hx = st["chain_a_color"]
    for ri, pk in enumerate(par_keys):
        for ci, rk in enumerate(rec_keys):
            x = gx + ci * cell + gap / 2
            y = gy + ri * cell + gap / 2
            wc = cell - gap
            rec = cell_best.get((rk, pk))
            if not rec:
                svg.rect(x, y, wc, wc, fill=low_hx, rx=5)
                draw.rounded_rectangle([x * ss, y * ss, (x + wc) * ss, (y + wc) * ss], radius=5 * ss, fill=_hex_rgba(low_hx))
                continue
            t = max(0.08, min(1.0, rec["freq_pct"] / 100.0))
            col = _blend_hex(low_hx, high_hx, t)
            svg.rect(x, y, wc, wc, fill=col, rx=5)
            draw.rounded_rectangle([x * ss, y * ss, (x + wc) * ss, (y + wc) * ss], radius=5 * ss, fill=_hex_rgba(col))
            txt = f"{int(round(rec['freq_pct']))}%"
            tc = "#FFFFFF" if t >= 0.48 else st["title_color"]
            svg.text(x + wc / 2, y + wc / 2, txt, fill=tc, size=max(8.5, cell * 0.25), weight="bold")
            bv = draw.textbbox((0, 0), txt, font=f_val)
            draw.text(((x + wc / 2) * ss - (bv[2] - bv[0]) / 2 - bv[0], (y + wc / 2) * ss - (bv[3] - bv[1]) / 2 - bv[1]), txt, fill=_hex_rgba(tc), font=f_val)

    # 边缘平均稳定性小柱条（右侧 & 顶部）
    for ri, pk in enumerate(par_keys):
        vals = [cell_best[(rk, pk)]["freq_pct"] for rk in rec_keys if (rk, pk) in cell_best]
        score = sum(vals) / max(1, len(rec_keys))
        bw = max(4.0, min(64.0, score * 0.9))
        bx, by, bh = gx + gw + 14, gy + ri * cell + gap * 1.4, cell - gap * 2.8
        svg.rect(bx, by, bw, bh, fill=st["chain_b_color"], rx=3, opacity=0.82)
        draw.rounded_rectangle([bx * ss, by * ss, (bx + bw) * ss, (by + bh) * ss], radius=3 * ss, fill=_hex_rgba(st["chain_b_color"], 210))

    # 轴标签
    for ri, pk in enumerate(par_keys):
        m = par_nodes[pk]
        lbl = "LIG" if pk == "LIG" else _fmt_res(m["resn"], m["resi"], m["chain"], "chain")
        yc = gy + ri * cell + cell / 2
        svg.text(gx - 12, yc, lbl, fill=st["title_color"], size=10.8, weight="bold", anchor="end")
        bb = draw.textbbox((0, 0), lbl, font=f_lbl)
        draw.text(((gx - 12) * ss - (bb[2] - bb[0]), yc * ss - (bb[3] - bb[1]) / 2 - bb[1]), lbl, fill=_hex_rgba(st["title_color"]), font=f_lbl)

    for ci, rk in enumerate(rec_keys):
        m = rec_nodes[rk]
        lbl = _fmt_res(m["resn"], m["resi"], m["chain"], "chain")
        xc = gx + ci * cell + cell / 2
        svg.text(xc, gy + gh + 18, lbl, fill=st["title_color"], size=10.5, weight="bold", anchor="end", rotate=-42)
        bb = draw.textbbox((0, 0), lbl, font=f_lbl)
        tmp = Image.new("RGBA", (bb[2] - bb[0] + 6, bb[3] - bb[1] + 6), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((3 - bb[0], 3 - bb[1]), lbl, fill=_hex_rgba(st["title_color"]), font=f_lbl)
        rot = tmp.rotate(42, expand=True, resample=Image.Resampling.BICUBIC)
        img.alpha_composite(rot, dest=(int(xc * ss - rot.width + 6 * ss), int((gy + gh + 14) * ss)))

    # 色阶图例条（0% -> 100%）
    cb_w, cb_h = 260, 14
    cx0, cy0 = (W - cb_w) / 2, H - 34
    for i in range(60):
        u = i / 59.0
        col = _blend_hex(low_hx, high_hx, u)
        svg.rect(cx0 + u * cb_w, cy0, cb_w / 59 + 1, cb_h, fill=col, rx=0)
        draw.rectangle([(cx0 + u * cb_w) * ss, cy0 * ss, (cx0 + u * cb_w + cb_w / 59 + 1) * ss, (cy0 + cb_h) * ss], fill=_hex_rgba(col))
    svg.text(cx0 - 10, cy0 + cb_h / 2, "0%", fill=st["subtitle_color"], size=10.5, anchor="end")
    svg.text(cx0 + cb_w + 10, cy0 + cb_h / 2, "100% persistence", fill=st["subtitle_color"], size=10.5, anchor="start")
    f_lg = _load_font(10.5 * ss, bold=False)
    draw.text(((cx0 - 28) * ss, (cy0 - 1) * ss), "0%", fill=_hex_rgba(st["subtitle_color"]), font=f_lg)
    draw.text(((cx0 + cb_w + 10) * ss, (cy0 - 1) * ss), "100% persistence", fill=_hex_rgba(st["subtitle_color"]), font=f_lg)

    final_img = img.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(str(out_png), dpi=(240, 240))
    out_svg.write_text(svg.finish(), encoding="utf-8")
    return {"png": str(out_png), "svg": str(out_svg), "rows": len(par_keys), "cols": len(rec_keys)}


def export_freq_tsv(freq_data: Dict, out_tsv: Path) -> Path:
    out_tsv.parent.mkdir(parents=True, exist_ok=True)
    with out_tsv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["rec", "par", "kind", "frames", "total_frames", "freq_pct", "mean_dist_A"])
        for r in freq_data["records"]:
            w.writerow([r["rec"], r["par"], r["kind"], r["frames"], r["total_frames"], r["freq_pct"], r["mean_dist_A"]])
    return out_tsv


def main():
    p = argparse.ArgumentParser(description="Multi-frame / MD trajectory contact persistence heatmap")
    p.add_argument("--inputs", required=True, help="单文件多 MODEL PDB 或逗号分隔多帧 PDB 路径")
    p.add_argument("--type", dest="ctype", default="auto", choices=["auto", "peptide", "ligand", "antibody", "ppi"])
    p.add_argument("--style-2d", default="nature_crisp_2d")
    p.add_argument("--max-frames", type=int, default=50)
    p.add_argument("--outdir", default="./pymol_output")
    p.add_argument("--name", default="traj_contacts")
    a = p.parse_args()
    out_p = Path(a.outdir).resolve()
    out_p.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    fd = compute_trajectory_frequencies([x.strip() for x in a.inputs.split(",") if x.strip()], forced_type=a.ctype, max_frames=a.max_frames)
    tsv_p = export_freq_tsv(fd, out_p / f"{a.name}_freq.tsv")
    hm = render_frequency_heatmap(fd, out_p / f"{a.name}_freq_map.png", out_p / f"{a.name}_freq_map.svg", style_2d_id=a.style_2d, title=f"Contact Persistence · {a.name}")
    print(json.dumps({"ok": True, "frames": fd["total_frames"], "records": len(fd["records"]), "tsv": str(tsv_p), **hm, "elapsed_sec": round(time.time() - t0, 2)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
