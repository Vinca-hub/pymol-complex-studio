# -*- coding: utf-8 -*-
"""
批量实测：
1. 8 套顶刊 2D 相互作用图风格 × 4 类复合物 = 32 张真实 2D 图（同步生成 .svg + .png）
2. 4 张 v2.0 特色实测样例：
   - capsule_inline 贴近残基胶囊标注（1T46）
   - 自定义配体/受体/标注颜色（1YCR：雾蓝受体 + 暖金多肽 + 琥珀胶囊红字）
   - dual_3d_2d 联拼（1T46：左 3D JMC 口袋 + 右 2D LigPlot+ 矢量图）
   - triad_3d_2d 联拼（1YCR：a 3D 总览 + b 3D 特写 + c 2D 二分交互网络）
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
    s2d_ids = sorted(s2d_db["styles"].keys(), key=lambda k: s2d_db["styles"][k]["order"])
    out_2d = SKILL_ROOT / "assets" / "gallery_2d"
    out_2d.mkdir(parents=True, exist_ok=True)
    sample_dir = SKILL_ROOT / "assets" / "sample_pdbs"
    manifest_2d = {"results": {}, "v2_demos": {}}

    # 1. 4 类 × 8 套 2D 图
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
                    width=960,
                    height=720,
                )
                manifest_2d["results"][ctype][sid] = {
                    "ok": True,
                    "png": f"gallery_2d/{ctype}/{sid}.png",
                    "svg": f"gallery_2d/{ctype}/{sid}.svg",
                    "mode": res["mode"],
                    "edges": res["edges"],
                }
        print(f"[2D OK] {ctype} -> 8 styles generated")

    # 2. v2.0 特色实测：胶囊标注 / 自定义取色 / 3D+2D 联拼
    demo_dir = SKILL_ROOT / "assets" / "gallery" / "_demos"
    demo_dir.mkdir(parents=True, exist_ok=True)

    demos = [
        ("v2_capsule_inline", SimpleNamespace(
            input=str(sample_dir / "1T46.pdb"), style="jmc_medchem_pocket", style_2d=None, palette=None,
            layout="single", diagram_2d=False, ctype="ligand",
            receptor=None, partner=None, ligand=None, antibody_h=None, antibody_l=None, antigen=None,
            keep_all_chains=False, overlays=None, bg=None,
            receptor_color=None, partner_color=None, ligand_color=None, hotspot_color=None, cdr_color=None, epitope_color=None,
            label_mode="capsule_inline", label_panels=None, label_format="short",
            label_color="#0F172A", label_bg="#FEF3C7EE", label_border="#D97706", label_line_color="#B45309", label_size=1.0,
            dpi=180, width_cm=14.0, outdir=str(demo_dir), name="v2_capsule_inline", title=None, gallery_mode=False,
        )),
        ("v2_custom_colors", SimpleNamespace(
            input=str(sample_dir / "1YCR.pdb"), style="baker_rfd", style_2d=None, palette=None,
            layout="single", diagram_2d=False, ctype="peptide",
            receptor=None, partner=None, ligand=None, antibody_h=None, antibody_l=None, antigen=None,
            keep_all_chains=False, overlays="hbonds,hotspots,labels", bg="#FFFFFF",
            receptor_color="#DCE7F3", partner_color="#E87A3E", ligand_color=None, hotspot_color="#B91C1C", cdr_color=None, epitope_color=None,
            label_mode="callout_outer", label_panels=None, label_format="chain",
            label_color="#FFFFFF", label_bg="#1E3A5FEE", label_border="#0F172A", label_line_color="#1E3A5F", label_size=1.05,
            dpi=180, width_cm=14.0, outdir=str(demo_dir), name="v2_custom_colors", title=None, gallery_mode=False,
        )),
        ("v2_dual_3d_2d", SimpleNamespace(
            input=str(sample_dir / "1T46.pdb"), style="jmc_medchem_pocket", style_2d="jmc_ligplot_2d", palette=None,
            layout="dual_3d_2d", diagram_2d=True, ctype="ligand",
            receptor=None, partner=None, ligand=None, antibody_h=None, antibody_l=None, antigen=None,
            keep_all_chains=False, overlays=None, bg=None,
            receptor_color=None, partner_color=None, ligand_color=None, hotspot_color=None, cdr_color=None, epitope_color=None,
            label_mode="capsule_inline", label_panels=None, label_format="short",
            label_color=None, label_bg=None, label_border=None, label_line_color=None, label_size=1.0,
            dpi=180, width_cm=17.5, outdir=str(demo_dir), name="v2_dual_3d_2d", title="c-Kit – Imatinib (1T46) · 3D Pocket + 2D LigPlot+", gallery_mode=False,
        )),
        ("v2_triad_3d_2d", SimpleNamespace(
            input=str(sample_dir / "1YCR.pdb"), style="baker_rfd", style_2d="baker_pastel_2d", palette=None,
            layout="triad_3d_2d", diagram_2d=True, ctype="peptide",
            receptor=None, partner=None, ligand=None, antibody_h=None, antibody_l=None, antigen=None,
            keep_all_chains=False, overlays=None, bg=None,
            receptor_color=None, partner_color=None, ligand_color=None, hotspot_color=None, cdr_color=None, epitope_color=None,
            label_mode="callout_outer", label_panels=None, label_format="short",
            label_color=None, label_bg=None, label_border=None, label_line_color=None, label_size=1.0,
            dpi=180, width_cm=19.5, outdir=str(demo_dir), name="v2_triad_3d_2d", title="MDM2 – p53 (1YCR) · 3D Overview + Close-up + 2D Map", gallery_mode=False,
        )),
    ]

    for key, ns in demos:
        meta = render_one(ns)
        fin = Path(meta["outputs"]["final_figure"]).name
        manifest_2d["v2_demos"][key] = {"ok": True, "final_figure": f"assets/gallery/_demos/{fin}", "elapsed_sec": meta["elapsed_sec"]}
        # 清理大体积中间产物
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
    print(f"=== V2 2D + DEMOS DONE in {round(time.time() - t0, 1)}s ===")


if __name__ == "__main__":
    main()
