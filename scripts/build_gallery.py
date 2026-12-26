# -*- coding: utf-8 -*-
"""
批量实测全部 15 种风格 × 4 类经典复合物（共 60 张图）+ 多面板拼图验证：
- 输出到 assets/gallery/<complex_type>/<style_id>.png
- 生成 assets/gallery/manifest.json（包含每种风格的本地实测状态、耗时、降级标记）
- 同时额外渲染 3 个多面板主图样例（global_inset / triad_openbook / quad_full）供验收
"""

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
    "peptide":  ("1YCR.pdb", "MDM2–p53 (1YCR)", "peptide"),
    "ligand":   ("1T46.pdb", "c-Kit–Imatinib (1T46)", "ligand"),
    "antibody": ("1VFB.pdb", "D1.3 Fv–Lysozyme (1VFB)", "antibody"),
    "ppi":      ("1BRS.pdb", "Barnase–Barstar (1BRS)", "ppi"),
}


def main():
    only_types = None
    if len(sys.argv) > 1:
        only_types = [x.strip() for x in sys.argv[1].split(",") if x.strip()]

    styles_db, palettes_db, layouts_db = load_configs(SKILL_ROOT)
    gallery_root = SKILL_ROOT / "assets" / "gallery"
    gallery_root.mkdir(parents=True, exist_ok=True)
    sample_dir = SKILL_ROOT / "assets" / "sample_pdbs"

    manifest_path = gallery_root / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "results": {}, "samples": {}, "multipanel_demos": {}}

    style_ids = sorted(styles_db["styles"].keys(), key=lambda k: styles_db["styles"][k]["order"])
    t_all = time.time()
    ok_cnt = 0
    fail_cnt = 0

    for ctype, (fn, label, forced_t) in SAMPLE_MAP.items():
        if only_types and ctype not in only_types:
            continue
        pdb_path = sample_dir / fn
        if not pdb_path.exists():
            print(f"[SKIP] Missing {pdb_path}")
            continue
        manifest["samples"][ctype] = {"pdb": fn, "label": label}
        manifest["results"].setdefault(ctype, {})
        cdir = gallery_root / ctype
        cdir.mkdir(parents=True, exist_ok=True)

        for sid in style_ids:
            try:
                args = SimpleNamespace(
                    input=str(pdb_path),
                    style=sid,
                    palette=None,
                    layout="single",
                    ctype=forced_t,
                    receptor=None,
                    partner=None,
                    ligand=None,
                    antibody_h=None,
                    antibody_l=None,
                    antigen=None,
                    keep_all_chains=False,
                    overlays=None,
                    bg=None,
                    dpi=150,
                    width_cm=None,
                    outdir=str(cdir),
                    name=sid,
                    title=None,
                    gallery_mode=True,
                )
                meta = render_one(args)
                # 只保留画廊 PNG 与 metadata，减轻冗余大文件（但在 multi-panel demo 会保留 .pse/.pml 并验证回放）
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
                # 删除画廊中冗余的大体积中间 .pse/.pml，保留 demo 目录里的完整包
                if pse_p.exists():
                    pse_p.unlink()
                if pml_p.exists():
                    pml_p.unlink()
                ok_cnt += 1
            except Exception as e:
                fail_cnt += 1
                manifest["results"][ctype][sid] = {
                    "ok": False,
                    "error": str(e),
                    "trace": traceback.format_exc()[-500:],
                }
                print(f"[FAIL] {ctype}/{sid}: {e}")

        # 实时落盘
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # 额外实测 3 种多面板主图 + 验证 .pse 会话可被 PyMOL 重新加载无报错！
    if not only_types or "demos" in only_types:
        demo_dir = gallery_root / "_demos"
        demo_dir.mkdir(parents=True, exist_ok=True)
        demos = [
            ("global_inset", "1T46.pdb", "ligand", "jmc_medchem_pocket", "c-Kit – Imatinib (1T46) · JMC MedChem Style"),
            ("triad_openbook", "1YCR.pdb", "peptide", "baker_rfd", "MDM2 – p53 Peptide (1YCR) · Baker Cutout + Open-book"),
            ("quad_full", "1BRS.pdb", "ppi", "yrb_interface", "Barnase – Barstar (1BRS) · YRB Interface Analysis"),
        ]
        for layout_id, pdb_fn, ctype, sid, ttl in demos:
            try:
                args = SimpleNamespace(
                    input=str(sample_dir / pdb_fn),
                    style=sid,
                    palette=None,
                    layout=layout_id,
                    ctype=ctype,
                    receptor=None,
                    partner=None,
                    ligand=None,
                    antibody_h=None,
                    antibody_l=None,
                    antigen=None,
                    keep_all_chains=False,
                    overlays=None,
                    bg=None,
                    dpi=200,
                    width_cm=17.5,
                    outdir=str(demo_dir),
                    name=f"demo_{layout_id}",
                    title=ttl,
                    gallery_mode=False,
                )
                meta = render_one(args)
                # 实测重新打开 .pse 验证可编辑性！
                pse_ok = False
                pse_atoms = 0
                with pymol2.PyMOL() as pm:
                    pm.cmd.load(meta["outputs"]["pse"])
                    pse_atoms = pm.cmd.count_atoms("all")
                    pse_ok = pse_atoms > 0
                manifest["multipanel_demos"][layout_id] = {
                    "ok": True,
                    "final_figure": meta["outputs"]["final_figure"],
                    "pse": meta["outputs"]["pse"],
                    "pml": meta["outputs"]["pml"],
                    "pse_reload_ok": pse_ok,
                    "pse_atoms": pse_atoms,
                    "elapsed_sec": meta["elapsed_sec"],
                }
                print(f"[DEMO OK] {layout_id} -> pse_reload={pse_ok} ({pse_atoms} atoms)")
            except Exception as e:
                manifest["multipanel_demos"][layout_id] = {"ok": False, "error": str(e)}
                print(f"[DEMO FAIL] {layout_id}: {e}")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"=== GALLERY DONE: ok={ok_cnt}, fail={fail_cnt}, total_sec={round(time.time() - t_all, 1)} ===")


if __name__ == "__main__":
    main()
