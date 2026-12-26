# -*- coding: utf-8 -*-
"""
增量/全量画廊与 12 张完整多面板矩阵实测脚本：
用法：
  python scripts/build_gallery.py peptide,ligand,antibody,ppi,demos   # 全量
  python scripts/build_gallery.py --styles s1,s2 --types peptide,ppi  # 仅补测指定风格
  python scripts/build_gallery.py --suite                             # 仅补测 12 张多面板交互矩阵中缺失项
"""

import argparse
import json
import sys
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from render_complex import render_one  # noqa: E402
from style_engine import load_configs  # noqa: E402
import pymol2  # noqa: E402

SAMPLE_MAP = {
    "peptide": ("1YCR.pdb", "MDM2–p53 (1YCR)", "peptide"),
    "ligand": ("1T46.pdb", "c-Kit–Imatinib (1T46)", "ligand"),
    "antibody": ("1VFB.pdb", "D1.3 Fv–Lysozyme (1VFB)", "antibody"),
    "ppi": ("1BRS.pdb", "Barnase–Barstar (1BRS)", "ppi"),
}

# 4 类复合物 × 3 种多面板布局 = 12 张顶刊级真实多面板主图矩阵
MULTIPANEL_SUITE = [
    # (key, ctype, layout_id, pdb_fn, style_id, title)
    ("peptide__global_inset", "peptide", "global_inset", "1YCR.pdb", "nature_crisp", "MDM2 – p53 (1YCR) · Nature Crisp"),
    ("peptide__triad_openbook", "peptide", "triad_openbook", "1YCR.pdb", "baker_rfd", "MDM2 – p53 (1YCR) · Baker Cutout + Open-book"),
    ("peptide__quad_full", "peptide", "quad_full", "1YCR.pdb", "eisenberg_hydrophobicity", "MDM2 – p53 (1YCR) · Hydrophobicity Analysis"),

    ("ligand__global_inset", "ligand", "global_inset", "1T46.pdb", "jmc_medchem_pocket", "c-Kit – Imatinib (1T46) · JMC MedChem Style"),
    ("ligand__triad_openbook", "ligand", "triad_openbook", "1T46.pdb", "spotlight_cutaway", "c-Kit – Imatinib (1T46) · Cavity Cutaway + Open-book"),
    ("ligand__quad_full", "ligand", "quad_full", "1T46.pdb", "apbs_electrostatic", "c-Kit – Imatinib (1T46) · Electrostatic Pocket"),

    ("antibody__global_inset", "antibody", "global_inset", "1VFB.pdb", "nat_biotech_cdr", "D1.3 Fv – Lysozyme (1VFB) · Immuno Epitope"),
    ("antibody__triad_openbook", "antibody", "triad_openbook", "1VFB.pdb", "okabe_colorblind", "D1.3 Fv – Lysozyme (1VFB) · Colorblind-Safe Open-book"),
    ("antibody__quad_full", "antibody", "quad_full", "1VFB.pdb", "yrb_interface", "D1.3 Fv – Lysozyme (1VFB) · YRB Epitope/Paratope"),

    ("ppi__global_inset", "ppi", "global_inset", "1BRS.pdb", "cell_cylindrical", "Barnase – Barstar (1BRS) · Cell Cylindrical"),
    ("ppi__triad_openbook", "ppi", "triad_openbook", "1BRS.pdb", "dark_cover_glow", "Barnase – Barstar (1BRS) · Dark Cover Open-book"),
    ("ppi__quad_full", "ppi", "quad_full", "1BRS.pdb", "yrb_interface", "Barnase – Barstar (1BRS) · YRB Interface Analysis"),
]


def parse_cli():
    p = argparse.ArgumentParser()
    p.add_argument("positional", nargs="?", default=None, help="兼容旧语法：peptide,ligand,antibody,ppi,demos")
    p.add_argument("--types", default=None, help="逗号分隔复合物类型")
    p.add_argument("--styles", default=None, help="仅渲染指定风格 ID（逗号分隔）")
    p.add_argument("--suite", action="store_true", help="渲染 12 张多面板交互矩阵（自动跳过已存在项）")
    p.add_argument("--force-suite", action="store_true", help="强制重渲全部 12 张多面板交互矩阵")
    return p.parse_args()


def main():
    cli = parse_cli()
    only_types = None
    if cli.types:
        only_types = [x.strip() for x in cli.types.split(",") if x.strip()]
    elif cli.positional:
        only_types = [x.strip() for x in cli.positional.split(",") if x.strip()]
    only_styles = [x.strip() for x in cli.styles.split(",") if x.strip()] if cli.styles else None

    styles_db, _, _ = load_configs(SKILL_ROOT)
    gallery_root = SKILL_ROOT / "assets" / "gallery"
    gallery_root.mkdir(parents=True, exist_ok=True)
    sample_dir = SKILL_ROOT / "assets" / "sample_pdbs"
    manifest_path = gallery_root / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {"generated_at": "", "results": {}, "samples": {}, "multipanel_demos": {}, "multipanel_suite": {}}
    manifest.setdefault("multipanel_suite", {})
    manifest["generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")

    style_ids = sorted(styles_db["styles"].keys(), key=lambda k: styles_db["styles"][k]["order"])
    if only_styles:
        style_ids = [s for s in style_ids if s in only_styles]

    t_all = time.time()
    ok_cnt = 0
    fail_cnt = 0

    run_gallery = not (cli.suite or cli.force_suite) or bool(only_styles or only_types)
    if run_gallery:
        for ctype, (fn, label, forced_t) in SAMPLE_MAP.items():
            if only_types and ctype not in only_types:
                continue
            pdb_path = sample_dir / fn
            if not pdb_path.exists():
                continue
            manifest["samples"][ctype] = {"pdb": fn, "label": label}
            manifest["results"].setdefault(ctype, {})
            cdir = gallery_root / ctype
            cdir.mkdir(parents=True, exist_ok=True)

            for sid in style_ids:
                try:
                    meta = render_one(SimpleNamespace(
                        input=str(pdb_path), style=sid, palette=None, layout="single", ctype=forced_t,
                        receptor=None, partner=None, ligand=None, antibody_h=None, antibody_l=None, antigen=None,
                        keep_all_chains=False, overlays=None, bg=None, dpi=150, width_cm=None,
                        outdir=str(cdir), name=sid, title=None, label_mode="callout_outer", label_panels=None,
                        gallery_mode=True,
                    ))
                    pse_p = Path(meta["outputs"]["pse"])
                    pml_p = Path(meta["outputs"]["pml"])
                    elec = meta["render_result"].get("coloring", {}).get("electrostatics")
                    plddt = meta["render_result"].get("coloring", {}).get("plddt")
                    manifest["results"][ctype][sid] = {
                        "ok": True,
                        "image": f"gallery/{ctype}/{sid}.png",
                        "elapsed_sec": meta["elapsed_sec"],
                        "pymol_version": meta["pymol_version"],
                        "pse_exists": pse_p.exists() and pse_p.stat().st_size > 1000,
                        "pml_exists": pml_p.exists() and pml_p.stat().st_size > 100,
                        "skipped_settings": meta["render_result"].get("skipped_settings", []),
                        "electrostatics_method": (elec or {}).get("method"),
                        "electrostatics_fallback": (elec or {}).get("fallback_from_apbs"),
                        "plddt_is_true": (plddt or {}).get("is_true_plddt"),
                        "notes": meta["complex_info"].get("notes", []),
                    }
                    if pse_p.exists():
                        pse_p.unlink()
                    if pml_p.exists():
                        pml_p.unlink()
                    meta_json = cdir / f"{sid}_metadata.json"
                    if meta_json.exists():
                        meta_json.unlink()
                    ok_cnt += 1
                except Exception as e:
                    fail_cnt += 1
                    manifest["results"][ctype][sid] = {"ok": False, "error": str(e), "trace": traceback.format_exc()[-500:]}
                    print(f"[FAIL] {ctype}/{sid}: {e}")
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # 12 张完整多面板矩阵
    if cli.suite or cli.force_suite or (only_types and "demos" in only_types):
        demo_dir = gallery_root / "_demos"
        demo_dir.mkdir(parents=True, exist_ok=True)
        existing_reuse = {
            "ligand__global_inset": demo_dir / "demo_global_inset_panel_global_inset.png",
            "peptide__triad_openbook": demo_dir / "demo_triad_openbook_panel_triad_openbook.png",
            "ppi__quad_full": demo_dir / "demo_quad_full_panel_quad_full.png",
        }
        for key, ctype, layout_id, pdb_fn, sid, ttl in MULTIPANEL_SUITE:
            stem = f"suite_{key}"
            target_png = demo_dir / f"{stem}_panel_{layout_id}.png"
            # 复用已验收的 3 张高质量 Demo，除非显式 --force-suite
            if not cli.force_suite and key in existing_reuse and existing_reuse[key].exists():
                ep = existing_reuse[key]
                manifest["multipanel_suite"][key] = {
                    "ok": True, "ctype": ctype, "layout": layout_id, "style": sid, "title": ttl,
                    "final_figure": f"assets/gallery/_demos/{ep.name}",
                    "reused": True,
                }
                print(f"[SUITE REUSE] {key} -> {ep.name}")
                continue
            if not cli.force_suite and target_png.exists():
                manifest["multipanel_suite"][key] = {
                    "ok": True, "ctype": ctype, "layout": layout_id, "style": sid, "title": ttl,
                    "final_figure": f"assets/gallery/_demos/{target_png.name}",
                    "reused": True,
                }
                print(f"[SUITE CACHED] {key}")
                continue
            try:
                meta = render_one(SimpleNamespace(
                    input=str(sample_dir / pdb_fn), style=sid, palette=None, layout=layout_id, ctype=ctype,
                    receptor=None, partner=None, ligand=None, antibody_h=None, antibody_l=None, antigen=None,
                    keep_all_chains=False, overlays=None, bg=None, dpi=180, width_cm=17.5,
                    outdir=str(demo_dir), name=stem, title=ttl, label_mode="callout_outer", label_panels=None,
                    gallery_mode=False,
                ))
                pse_ok = False
                pse_atoms = 0
                with pymol2.PyMOL() as pm:
                    pm.cmd.load(meta["outputs"]["pse"])
                    pse_atoms = pm.cmd.count_atoms("all")
                    pse_ok = pse_atoms > 0
                # 记录相对路径（避免泄露本机路径）
                fin_name = Path(meta["outputs"]["final_figure"]).name
                manifest["multipanel_suite"][key] = {
                    "ok": True, "ctype": ctype, "layout": layout_id, "style": sid, "title": ttl,
                    "final_figure": f"assets/gallery/_demos/{fin_name}",
                    "pse_reload_ok": pse_ok, "pse_atoms": pse_atoms,
                    "elapsed_sec": meta["elapsed_sec"],
                }
                # 清理冗余大体积中间 .pse / 分面板 png（本地保留最终拼接图与 .pml）
                p_pse = Path(meta["outputs"]["pse"])
                if p_pse.exists():
                    p_pse.unlink()
                for pk, pv in meta["outputs"]["panels"].items():
                    pp = Path(pv)
                    if pp.exists() and pp.name != fin_name:
                        pp.unlink()
                mj = demo_dir / f"{stem}_metadata.json"
                if mj.exists():
                    mj.unlink()
                print(f"[SUITE OK] {key} -> pse_reload={pse_ok} ({pse_atoms} atoms, {meta['elapsed_sec']}s)")
                ok_cnt += 1
            except Exception as e:
                fail_cnt += 1
                manifest["multipanel_suite"][key] = {"ok": False, "error": str(e)}
                print(f"[SUITE FAIL] {key}: {e}")
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"=== DONE: ok={ok_cnt}, fail={fail_cnt}, total_sec={round(time.time() - t_all, 1)} ===")


if __name__ == "__main__":
    main()
