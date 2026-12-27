# -*- coding: utf-8 -*-
"""
批量渲染与对比拼图矩阵生成器（Phase 3，借鉴 BGI-SynBio/PyMOL-PUB 思路）：
- 支持 --input-dir <folder>（自动扫描 *.pdb/*.cif）或 --inputs a.pdb,b.pdb,...
- 统一风格/配色/布局批量出图，同步产出 batch_summary.tsv 与自动拼接的 batch_grid.png
"""

import argparse
import csv
import json
import math
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import List

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from render_complex import render_one  # noqa: E402


def _load_font(size: int, bold: bool = False):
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


def build_batch_grid(items: List[dict], out_png: Path, title: str, cols: int = 3):
    ok_items = [x for x in items if x.get("ok") and x.get("final_figure") and Path(x["final_figure"]).exists()]
    if not ok_items:
        return None
    cols = max(1, min(cols, len(ok_items)))
    rows = math.ceil(len(ok_items) / cols)
    cell_w, cell_h, pad, top_h = 640, 500, 18, 72
    W = cols * cell_w + (cols + 1) * pad
    H = top_h + rows * cell_h + (rows + 1) * pad
    canvas = Image.new("RGB", (W, H), "#FFFFFF")
    dr = ImageDraw.Draw(canvas)
    dr.text((pad, 18), title, fill="#0F172A", font=_load_font(30, bold=True))
    f_lbl = _load_font(18, bold=True)
    f_sub = _load_font(14, bold=False)

    for idx, it in enumerate(ok_items):
        r, c = divmod(idx, cols)
        x0 = pad + c * (cell_w + pad)
        y0 = top_h + pad + r * (cell_h + pad)
        dr.rounded_rectangle([x0, y0, x0 + cell_w, y0 + cell_h], radius=12, fill="#FFFFFF", outline="#CBD5E1", width=2)
        im = Image.open(it["final_figure"]).convert("RGB")
        sc = min((cell_w - 20) / im.width, (cell_h - 62) / im.height)
        nw, nh = max(1, int(im.width * sc)), max(1, int(im.height * sc))
        canvas.paste(im.resize((nw, nh), Image.LANCZOS), (x0 + (cell_w - nw) // 2, y0 + 10 + (cell_h - 62 - nh) // 2))
        dr.text((x0 + 14, y0 + cell_h - 46), it["stem"], fill="#0F172A", font=f_lbl)
        dr.text((x0 + 14, y0 + cell_h - 24), f"{it['style']} · {it['complex_type']} · {it['elapsed_sec']}s", fill="#64748B", font=f_sub)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out_png), dpi=(220, 220))
    return out_png


def main():
    p = argparse.ArgumentParser(description="Batch render PDB/mmCIF complexes into a unified comparison grid")
    p.add_argument("--input-dir", default=None, help="扫描该目录下全部 *.pdb/*.cif")
    p.add_argument("--inputs", default=None, help="逗号分隔多个结构路径")
    p.add_argument("--style", default="nature_crisp")
    p.add_argument("--palette", default=None)
    p.add_argument("--layout", default="single", choices=["single", "global_inset", "triad_openbook", "quad_full", "dual_3d_2d", "triad_3d_2d"])
    p.add_argument("--label-mode", default="callout_outer", choices=["callout_outer", "capsule_inline", "plain_text", "native", "none"])
    p.add_argument("--type", dest="ctype", default="auto", choices=["auto", "peptide", "ligand", "antibody", "ppi"])
    p.add_argument("--cols", type=int, default=3)
    p.add_argument("--dpi", type=int, default=180)
    p.add_argument("--limit", type=int, default=24)
    p.add_argument("--outdir", default="./pymol_batch_output")
    a = p.parse_args()

    files = []
    if a.inputs:
        files.extend(Path(x.strip()).resolve() for x in a.inputs.split(",") if x.strip())
    if a.input_dir:
        d = Path(a.input_dir).resolve()
        for pat in ("*.pdb", "*.cif"):
            files.extend(sorted(d.glob(pat)))
    files = [f for f in files if f.exists()][: a.limit]
    if not files:
        raise SystemExit("未找到可批量渲染的 PDB/mmCIF 文件。")

    out_p = Path(a.outdir).resolve()
    out_p.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    summary = []
    for f in files:
        ns = SimpleNamespace(
            input=str(f), style=a.style, style_2d=None, mode_2d="auto", palette=a.palette,
            layout=a.layout, diagram_2d=("2d" in a.layout), export_contacts=False, report_html=False, ctype=a.ctype,
            receptor=None, partner=None, ligand=None, antibody_h=None, antibody_l=None, antigen=None,
            keep_all_chains=False, overlays=None, bg=None,
            receptor_color=None, partner_color=None, ligand_color=None, hotspot_color=None, cdr_color=None, epitope_color=None,
            label_mode=a.label_mode, label_panels=None, label_format="short",
            label_color=None, label_bg=None, label_border=None, label_line_color=None, label_size=1.0,
            dpi=a.dpi, width_cm=13.5, outdir=str(out_p / f.stem), name=f.stem, title=None, gallery_mode=False,
        )
        try:
            meta = render_one(ns)
            summary.append({
                "stem": f.stem, "file": f.name, "ok": True, "style": a.style,
                "complex_type": meta["complex_info"]["complex_type"],
                "final_figure": meta["outputs"]["final_figure"],
                "elapsed_sec": meta["elapsed_sec"], "error": "",
            })
        except Exception as exc:
            summary.append({"stem": f.stem, "file": f.name, "ok": False, "style": a.style, "complex_type": "", "final_figure": "", "elapsed_sec": 0.0, "error": str(exc)})

    tsv = out_p / "batch_summary.tsv"
    with tsv.open("w", encoding="utf-8", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=["stem", "file", "ok", "style", "complex_type", "final_figure", "elapsed_sec", "error"], delimiter="\t")
        w.writeheader()
        w.writerows(summary)
    grid = build_batch_grid(summary, out_p / "batch_grid.png", f"Batch Comparison · {a.style} ({len(summary)} complexes)", cols=a.cols)
    print(json.dumps({"ok": True, "count": len(summary), "passed": sum(1 for x in summary if x["ok"]), "grid": str(grid) if grid else None, "tsv": str(tsv), "elapsed_sec": round(time.time() - t0, 2)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
