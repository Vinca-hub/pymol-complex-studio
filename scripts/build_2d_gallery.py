# -*- coding: utf-8 -*-
"""
批量实测（v2.1 出版级 2D 模块）：
1. 8 套顶刊 2D 皮肤 × 4 类复合物 = 32 张真实 2D 图（同步生成 .svg + .png）
   - ligand：RDKit Maestro 口袋轮廓色带（jmc_ligplot_2d 使用经典 LigPlot+ 红睫毛弧）
   - peptide：RDKit 真实氨基酸 2D 化学结构展开图（DimPlot 风格，含主链氢键 (bb)）
   - antibody / ppi：Nature/Cell 级界面接触矩阵热图（含 Hotspot 边缘柱状图）
2. 额外生成 6 张跨形态真实对比图（_modes/），供展台实时切换 --mode-2d 预览
3. 重渲 v2_dual_3d_2d / v2_triad_3d_2d 联拼主图（保留现有 v2_capsule_inline / v2_custom_colors）
"""

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import pymol2  # noqa: E402
from complex_detect import detect_complex  # noqa: E402
from diagram_2d import generate_2d_diagram  # noqa: E402
from render_complex import render_one  # noqa: E402

SAMPLES = {
    "peptide": ("1YCR.pdb", "MDM2 – p53 Peptide (1YCR)"),
    "ligand": ("1T46.pdb", "c-Kit – Imatinib (1T46)"),
    "antibody": ("1VFB.pdb", "D1.3 Fv – Lysozyme (1VFB)"),
    "ppi": ("1BRS.pdb", "Barnase – Barstar (1BRS)"),
}


def main():
    t0 = time.time()
    s2d_db = json.loads((SKILL_ROOT / "config" / "styles_2d.json").read_text(encoding="utf-8"))
    s2d_ids = sorted(s2d_db["styles"].keys(), key=lambda k: s2d_db["styles"][k].get("order", 99))
    out_2d = SKILL_ROOT / "assets" / "gallery_2d"
    out_2d.mkdir(parents=True, exist_ok=True)
    sample_dir = SKILL_ROOT / "assets" / "sample_pdbs"
    old_manifest_p = out_2d / "manifest_2d.json"
    old_v2 = json.loads(old_manifest_p.read_text(encoding="utf-8")).get("v2_demos", {}) if old_manifest_p.exists() else {}
    manifest_2d = {"results": {}, "mode_demos": {}, "v2_demos": dict(old_v2)}

    # 1. 4 类 × 8 套默认 2D 图
    for ctype, (fn, title) in SAMPLES.items():
        cdir = out_2d / ctype
        cdir.mkdir(parents=True, exist_ok=True)
        manifest_2d["results"][ctype] = {}
        pdb_p = sample_dir / fn
        with pymol2.PyMOL() as pm:
            pm.cmd.load(str(pdb_p), "complex_raw")
            cinfo = detect_complex(pm.cmd, "complex_raw", pdb_path=str(pdb_p), forced_type=ctype)
            for sid in s2d_ids:
                res = generate_2d_diagram(
                    cmd=pm.cmd,
                    complex_info=cinfo,
                    out_png=cdir / f"{sid}.png",
                    out_svg=cdir / f"{sid}.svg",
                    style_2d_id=sid,
                    title=f"{title} · {s2d_db['styles'][sid]['name_en']}",
                    label_format="short",
                    mode_2d="auto",
                    width=1000,
                    height=750,
                )
                manifest_2d["results"][ctype][sid] = {
                    "ok": True,
                    "png": f"gallery_2d/{ctype}/{sid}.png",
                    "svg": f"gallery_2d/{ctype}/{sid}.svg",
                    "mode": res["mode"],
                    "edges": res.get("edges", res.get("lines", 0)),
                }
        print(f"[2D OK] {ctype} -> 8 styles generated")

    # 2. 跨形态对比样图（供展台 --mode-2d 实时切换真实预览）
    modes_dir = out_2d / "_modes"
    modes_dir.mkdir(parents=True, exist_ok=True)
    mode_jobs = [
        ("ligand", "maestro", "nature_crisp_2d"),
        ("ligand", "ligplot", "jmc_ligplot_2d"),
        ("peptide", "chem_res", "baker_pastel_2d"),
        ("peptide", "contact_map", "nature_crisp_2d"),
        ("peptide", "chord", "okabe_colorblind_2d"),
        ("antibody", "chord", "nature_crisp_2d"),
        ("ppi", "chord", "okabe_colorblind_2d"),
    ]
    with pymol2.PyMOL() as pm:
        for ctype, mode, sid in mode_jobs:
            fn, title = SAMPLES[ctype]
            pdb_p = sample_dir / fn
            pm.cmd.reinitialize()
            pm.cmd.load(str(pdb_p), "complex_raw")
            cinfo = detect_complex(pm.cmd, "complex_raw", pdb_path=str(pdb_p), forced_type=ctype)
            key = f"{ctype}__{mode}"
            res = generate_2d_diagram(
                cmd=pm.cmd,
                complex_info=cinfo,
                out_png=modes_dir / f"{key}.png",
                out_svg=modes_dir / f"{key}.svg",
                style_2d_id=sid,
                title=title,
                label_format="short",
                mode_2d=mode,
                width=1000,
                height=750,
            )
            manifest_2d["mode_demos"][key] = {
                "ok": True,
                "ctype": ctype,
                "mode": mode,
                "style_2d": sid,
                "png": f"gallery_2d/_modes/{key}.png",
                "svg": f"gallery_2d/_modes/{key}.svg",
            }
            print(f"[MODE OK] {key}")

    # 3. 重渲涉及 2D 图的 2 张联拼主图（dual_3d_2d / triad_3d_2d）
    demo_dir = SKILL_ROOT / "assets" / "gallery" / "_demos"
    demo_dir.mkdir(parents=True, exist_ok=True)
    demos = [
        ("v2_dual_3d_2d", SimpleNamespace(
            input=str(sample_dir / "1T46.pdb"), style="jmc_medchem_pocket", style_2d="nature_crisp_2d", mode_2d="maestro", palette=None,
            layout="dual_3d_2d", diagram_2d=True, ctype="ligand",
            receptor=None, partner=None, ligand=None, antibody_h=None, antibody_l=None, antigen=None,
            keep_all_chains=False, overlays=None, bg=None,
            receptor_color=None, partner_color=None, ligand_color=None, hotspot_color=None, cdr_color=None, epitope_color=None,
            label_mode="capsule_inline", label_panels=None, label_format="short",
            label_color=None, label_bg=None, label_border=None, label_line_color=None, label_size=1.0,
            dpi=180, width_cm=17.5, outdir=str(demo_dir), name="v2_dual_3d_2d", title="c-Kit – Imatinib (1T46) · 3D Pocket + RDKit 2D Maestro", gallery_mode=False,
        )),
        ("v2_triad_3d_2d", SimpleNamespace(
            input=str(sample_dir / "1YCR.pdb"), style="baker_rfd", style_2d="baker_pastel_2d", mode_2d="chem_res", palette=None,
            layout="triad_3d_2d", diagram_2d=True, ctype="peptide",
            receptor=None, partner=None, ligand=None, antibody_h=None, antibody_l=None, antigen=None,
            keep_all_chains=False, overlays=None, bg=None,
            receptor_color=None, partner_color=None, ligand_color=None, hotspot_color=None, cdr_color=None, epitope_color=None,
            label_mode="callout_outer", label_panels=None, label_format="short",
            label_color=None, label_bg=None, label_border=None, label_line_color=None, label_size=1.0,
            dpi=180, width_cm=19.5, outdir=str(demo_dir), name="v2_triad_3d_2d", title="MDM2 – p53 (1YCR) · 3D Overview + Close-up + RDKit DimPlot", gallery_mode=False,
        )),
    ]

    for key, ns in demos:
        meta = render_one(ns)
        fin = Path(meta["outputs"]["final_figure"]).name
        manifest_2d["v2_demos"][key] = {"ok": True, "final_figure": f"assets/gallery/_demos/{fin}", "elapsed_sec": meta["elapsed_sec"]}
        for ext_k in ("pse",):
            pp = Path(meta["outputs"][ext_k])
            if pp.exists():
                pp.unlink()
        for _, pv in meta["outputs"]["panels"].items():
            pp = Path(pv)
            if pp.exists() and pp.name != fin:
                pp.unlink()
        mj = demo_dir / f"{key}_metadata.json"
        if mj.exists():
            mj.unlink()
        print(f"[V2 DEMO OK] {key} -> {fin}")

    (out_2d / "manifest_2d.json").write_text(json.dumps(manifest_2d, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"=== V2.1 2D + MODES + 3D+2D DEMOS DONE in {round(time.time() - t0, 1)}s ===")


if __name__ == "__main__":
    main()
