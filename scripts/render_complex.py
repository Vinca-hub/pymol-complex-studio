# -*- coding: utf-8 -*-
"""
pymol-complex-studio 统一 CLI 渲染入口（v2.0）：
- 30 种顶刊 3D 风格 × 15 套配色板 × 配体/受体自由取色 × 4 类复合物自动识别
- 4 种标注模式（callout_outer / capsule_inline / native / none）+ 全自定义字体/底色/边框/引线/字号/格式
- 8 套顶刊 2D 相互作用图双输出（无损 .svg + 高清 .png）+ dual_3d_2d / triad_3d_2d 联拼主图
- 同步输出：高清 PNG + 多面板主图 + 可手动微调 .pse + 可复现 .pml + metadata.json
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import pymol2  # noqa: E402
from PIL import Image  # noqa: E402
from complex_detect import detect_complex  # noqa: E402
from style_engine import load_configs, apply_style, compute_smart_camera  # noqa: E402
from compose_figure import compose_multi_panel  # noqa: E402
from smart_labels import project_points, annotate_image_with_callouts  # noqa: E402
from diagram_2d import generate_2d_diagram  # noqa: E402
from export_report import export_contacts_tsv, export_interactive_report_html  # noqa: E402
from interactions import analyze_complex_interactions, resolve_cutoffs  # noqa: E402
from interaction_backends import run_interaction_backend  # noqa: E402
import importlib.util  # noqa: E402

AUTO_2D_STYLE = {
    "jmc_medchem_pocket": "jmc_ligplot_2d",
    "baker_rfd": "baker_pastel_2d",
    "cell_cylindrical": "morandi_2d",
    "chimerax_soft": "morandi_2d",
    "okabe_colorblind": "okabe_colorblind_2d",
    "dark_cover_glow": "dark_cover_2d",
    "blueprint_cyanotype": "blueprint_cyanotype_2d",
    "ink_blueprint": "monochrome_ink_2d",
}


def parse_args():
    p = argparse.ArgumentParser(description="PyMOL 顶刊复合物美化与 2D/3D 联拼出图工具")
    p.add_argument("--config", default=None, help="统一 JSON 参数文件（见 config/render_spec.example.json；CLI 显式参数优先级更高）")
    p.add_argument("--input", default=None, help="输入 PDB / mmCIF 文件路径")
    p.add_argument("--style", default="nature_crisp", help="3D 风格 ID（见 config/styles.json）")
    p.add_argument("--style-2d", dest="style_2d", default=None, help="2D 交互图风格 ID（默认跟随 3D 风格自动配对）")
    p.add_argument("--mode-2d", dest="mode_2d", default="auto", choices=["auto", "maestro", "ligplot", "contact_map", "chord", "chem_res"], help="2D 图形态：小分子 maestro/ligplot；大分子 contact_map/chord/chem_res")
    p.add_argument("--palette", default=None, help="配色板 ID（留空使用风格默认）")
    p.add_argument("--layout", default="single", choices=["single", "global_inset", "triad_openbook", "quad_full", "dual_3d_2d", "triad_3d_2d"])
    p.add_argument("--diagram-2d", dest="diagram_2d", action="store_true", help="即使在非 2D 布局中也额外导出独立 2D 交互图 (.svg/.png)")
    p.add_argument("--export-contacts", dest="export_contacts", action="store_true", help="导出机读接触明细表 <stem>.contacts.tsv（含 near-miss）")
    p.add_argument("--report-html", dest="report_html", action="store_true", help="导出离线零 CDN 单文件交互报告 <stem>_report.html（含滑块与双向高亮）")
    p.add_argument("--type", dest="ctype", default="auto", choices=["auto", "peptide", "ligand", "antibody", "ppi"])
    p.add_argument("--receptor", default=None, help="手动指定受体链 ID")
    p.add_argument("--partner", default=None, help="手动指定伴侣/多肽链 ID")
    p.add_argument("--ligand", default=None, help="手动指定小分子配体 resn")
    p.add_argument("--antibody-h", default=None, help="抗体重链 ID")
    p.add_argument("--antibody-l", default=None, help="抗体轻链 ID")
    p.add_argument("--antigen", default=None, help="抗原链 ID")
    p.add_argument("--keep-all-chains", action="store_true", help="不裁剪多套生物单元拷贝")
    p.add_argument("--overlays", default=None, help="逗号分隔叠加层，如 hbonds,saltbridge,pi_stack,hotspots,labels；传 none 关闭")
    p.add_argument("--bg", default=None, help="背景颜色 Hex 或 transparent（默认跟随风格）")
    # 自由角色颜色覆盖
    p.add_argument("--receptor-color", dest="receptor_color", default=None, help="自定义受体 Hex 色，如 #CBD5E1")
    p.add_argument("--partner-color", dest="partner_color", default=None, help="自定义多肽/伴侣/抗原 Hex 色")
    p.add_argument("--ligand-color", dest="ligand_color", default=None, help="自定义小分子配体碳原子 Hex 色")
    p.add_argument("--hotspot-color", dest="hotspot_color", default=None, help="自定义热点残基 Hex 色")
    p.add_argument("--cdr-color", dest="cdr_color", default=None, help="自定义抗体 CDR Hex 色")
    p.add_argument("--epitope-color", dest="epitope_color", default=None, help="自定义抗原表位 Hex 色")
    # 全自定义标注参数
    p.add_argument("--label-mode", dest="label_mode", default="callout_outer", choices=["callout_outer", "capsule_inline", "plain_text", "native", "none"])
    p.add_argument("--label-panels", dest="label_panels", default=None, help="多面板中需标字的面板ID（逗号分隔）")
    p.add_argument("--label-format", dest="label_format", default="short", choices=["short", "chain", "oneletter"])
    p.add_argument("--label-color", dest="label_color", default=None, help="自定义标签文字色 Hex")
    p.add_argument("--label-bg", dest="label_bg", default=None, help="自定义胶囊背景色 Hex 或 transparent")
    p.add_argument("--label-border", dest="label_border", default=None, help="自定义胶囊边框色 Hex 或 none")
    p.add_argument("--label-line-color", dest="label_line_color", default=None, help="自定义引导线与锚点颜色 Hex")
    p.add_argument("--label-size", dest="label_size", type=float, default=1.0, help="标签字号倍率（默认 1.0）")
    # 关键残基与距离阈值（v2.3 Input Contract）
    p.add_argument("--key-residues", dest="key_residues", default=None, help="强制展示并标字的关键残基，逗号分隔，如 A:54,A:72,B:23")
    p.add_argument("--exclude-residues", dest="exclude_residues", default=None, help="排除不标字的残基，逗号分隔，如 A:12,A:99")
    p.add_argument("--max-labels", dest="max_labels", type=int, default=5, help="自动标字最大数量（默认 5）")
    p.add_argument("--pocket-cutoff", dest="pocket_cutoff", type=float, default=None, help="关键残基挑选距离阈值 Å（默认 4.5）")
    p.add_argument("--hotspot-cutoff", dest="hotspot_cutoff", type=float, default=None, help="热点残基距离阈值 Å（默认 4.5）")
    p.add_argument("--hbond-cutoff", dest="hbond_cutoff", type=float, default=None, help="氢键阈值 Å（默认 3.5）")
    p.add_argument("--saltbridge-cutoff", dest="saltbridge_cutoff", type=float, default=None, help="盐桥阈值 Å（默认 4.0）")
    p.add_argument("--hydrophobic-cutoff", dest="hydrophobic_cutoff", type=float, default=None, help="疏水接触阈值 Å（默认 3.9）")
    p.add_argument("--pi-cutoff", dest="pi_cutoff", type=float, default=None, help="π-π 堆积环心阈值 Å（默认 5.6）")
    p.add_argument("--halogen-cutoff", dest="halogen_cutoff", type=float, default=None, help="卤键阈值 Å（默认 3.8）")
    p.add_argument("--cation-pi-cutoff", dest="cation_pi_cutoff", type=float, default=None, help="阳离子-π 阈值 Å（默认 6.0）")
    p.add_argument("--metal-cutoff", dest="metal_cutoff", type=float, default=None, help="金属配位阈值 Å（默认 2.8）")
    p.add_argument("--water-cutoff", dest="water_cutoff", type=float, default=None, help="水桥单侧阈值 Å（默认 3.5）")
    # 相互作用检测后端与自定义脚本钩子
    p.add_argument("--interaction-backend", dest="interaction_backend", default="auto", choices=["auto", "builtin", "plip", "custom_json"], help="交互检测后端：auto/builtin/plip/custom_json")
    p.add_argument("--interactions-file", dest="interactions_file", default=None, help="custom_json 后端导入的 .json/.tsv 路径")
    p.add_argument("--custom-pml", dest="custom_pml", default=None, help="渲染前执行的自定义 .pml 脚本路径（仅运行可信本地脚本）")
    p.add_argument("--custom-py", dest="custom_py", default=None, help="渲染前执行的自定义 Python 钩子 apply_hook(cmd, complex_info, metadata)")
    # 导出规格
    p.add_argument("--dpi", type=int, default=300, help="导出 DPI（推荐 300 或 600）")
    p.add_argument("--width-cm", type=float, default=None, help="输出物理宽度（cm）")
    p.add_argument("--outdir", default="./pymol_output", help="输出目录")
    p.add_argument("--name", default=None, help="输出文件前缀")
    p.add_argument("--title", default=None, help="多面板主图顶部标题")
    p.add_argument("--gallery-mode", action="store_true", help="画廊预览模式（固定适中分辨率提速）")
    return p.parse_args()


def _merge_config_into_args(args):
    cfg_path = getattr(args, "config", None)
    if not cfg_path:
        return args
    cp = Path(cfg_path).resolve()
    if not cp.exists():
        raise FileNotFoundError(f"找不到配置文件: {cp}")
    cfg = json.loads(cp.read_text(encoding="utf-8-sig"))
    flat = {
        "input": cfg.get("input"), "ctype": cfg.get("type"), "style": cfg.get("style"),
        "palette": cfg.get("palette"), "layout": cfg.get("layout"), "style_2d": cfg.get("style_2d"),
        "mode_2d": cfg.get("mode_2d"), "dpi": cfg.get("dpi"), "width_cm": cfg.get("width_cm"),
        "bg": cfg.get("bg"), "interaction_backend": cfg.get("interaction_backend"),
        "interactions_file": cfg.get("interactions_file"),
        "export_contacts": cfg.get("export_contacts"), "report_html": cfg.get("report_html"),
    }
    roles = cfg.get("roles") or {}
    flat.update({k: roles.get(k) for k in ("receptor", "partner", "ligand", "antibody_h", "antibody_l", "antigen")})
    lbl = cfg.get("label") or {}
    flat.update({"label_mode": lbl.get("mode"), "label_format": lbl.get("format"), "label_color": lbl.get("color"), "label_bg": lbl.get("bg"), "label_border": lbl.get("border"), "label_line_color": lbl.get("line_color"), "label_size": lbl.get("size")})
    res_c = cfg.get("residues") or {}
    if res_c.get("key_residues"):
        flat["key_residues"] = ",".join(res_c["key_residues"]) if isinstance(res_c["key_residues"], list) else str(res_c["key_residues"])
    if res_c.get("exclude_residues"):
        flat["exclude_residues"] = ",".join(res_c["exclude_residues"]) if isinstance(res_c["exclude_residues"], list) else str(res_c["exclude_residues"])
    if res_c.get("max_labels") is not None:
        flat["max_labels"] = int(res_c["max_labels"])
    if cfg.get("overlays") is not None:
        ov = cfg["overlays"]
        flat["overlays"] = ",".join(ov) if isinstance(ov, list) else str(ov)
    cf = cfg.get("cutoffs") or {}
    for k, attr in [("hbond", "hbond_cutoff"), ("saltbridge", "saltbridge_cutoff"), ("hydrophobic", "hydrophobic_cutoff"), ("pi_stack", "pi_cutoff"), ("halogen", "halogen_cutoff"), ("cation_pi", "cation_pi_cutoff"), ("metal", "metal_cutoff"), ("water_bridge", "water_cutoff"), ("hotspot", "hotspot_cutoff"), ("pocket", "pocket_cutoff")]:
        if cf.get(k) is not None:
            flat[attr] = float(cf[k])
    hooks = cfg.get("hooks") or {}
    flat["custom_pml"] = hooks.get("custom_pml")
    flat["custom_py"] = hooks.get("custom_py")
    # 仅在 CLI 为 None 或默认空值时填充 JSON 值
    for attr, val in flat.items():
        if val is None:
            continue
        cur = getattr(args, attr, None)
        if cur is None or (attr in ("style", "layout", "ctype", "mode_2d", "label_mode", "label_format", "interaction_backend", "dpi", "max_labels", "label_size") and cur == _CLI_DEFAULTS.get(attr)):
            setattr(args, attr, val)
        elif attr in ("export_contacts", "report_html") and cur is False and val is True:
            setattr(args, attr, True)
    return args


_CLI_DEFAULTS = {
    "style": "nature_crisp", "layout": "single", "ctype": "auto", "mode_2d": "auto",
    "label_mode": "callout_outer", "label_format": "short", "interaction_backend": "auto",
    "dpi": 300, "max_labels": 5, "label_size": 1.0,
}


def _run_user_hooks(cmd, cinfo: Dict, hook_meta: Dict, custom_pml: Optional[str], custom_py: Optional[str], pml_log: Optional[list] = None) -> List[str]:
    ran = []
    if custom_pml:
        pp = Path(custom_pml).resolve()
        if not pp.exists():
            raise FileNotFoundError(f"找不到 custom-pml 脚本: {pp}")
        txt = pp.read_text(encoding="utf-8-sig")
        for line in txt.splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                cmd.do(s)
        ran.append(f"pml:{pp.name}")
        if pml_log is not None:
            pml_log.append(f"# --- custom_pml: {pp.name} ---")
            pml_log.extend(txt.splitlines())
    if custom_py:
        pyp = Path(custom_py).resolve()
        if not pyp.exists():
            raise FileNotFoundError(f"找不到 custom-py 钩子: {pyp}")
        spec = importlib.util.spec_from_file_location("_pcs_user_hook", str(pyp))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if not hasattr(mod, "apply_hook"):
            raise AttributeError(f"custom-py 钩子必须定义 apply_hook(cmd, complex_info, metadata): {pyp}")
        mod.apply_hook(cmd, cinfo, hook_meta)
        ran.append(f"py:{pyp.name}")
        if pml_log is not None:
            pml_log.append(f"# --- custom_py applied: {pyp.name} ---")
    return ran


def render_one(args) -> dict:
    t0 = time.time()
    args = _merge_config_into_args(args)
    if not getattr(args, "input", None):
        raise ValueError("必须提供 --input 或在 --config JSON 中指定 input 字段。")
    styles_db, palettes_db, layouts_db = load_configs(SKILL_ROOT)
    style_id = args.style
    if style_id not in styles_db["styles"]:
        raise ValueError(f"未知风格 ID: {style_id}")
    style_cfg = styles_db["styles"][style_id]

    palette_id = args.palette or style_cfg.get("default_palette", "baker_pastel")
    if palette_id not in palettes_db["palettes"]:
        raise ValueError(f"未知配色板 ID: {palette_id}")
    palette_cfg = palettes_db["palettes"][palette_id]

    layout_cfg = layouts_db["layouts"][args.layout]
    in_path = Path(args.input).resolve()
    if not in_path.exists():
        raise FileNotFoundError(f"找不到输入结构文件: {in_path}")

    outdir = Path(args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    stem = args.name or f"{in_path.stem}_{style_id}"

    # 解析 overlays
    if args.overlays is None:
        overlays = None
    elif args.overlays.strip().lower() in ("", "none"):
        overlays = []
    else:
        overlays = [x.strip() for x in args.overlays.split(",") if x.strip()]

    role_overrides = {
        k: v
        for k, v in {
            "receptor": getattr(args, "receptor_color", None),
            "partner": getattr(args, "partner_color", None),
            "ligand": getattr(args, "ligand_color", None),
            "hotspot": getattr(args, "hotspot_color", None),
            "cdr": getattr(args, "cdr_color", None),
            "epitope": getattr(args, "epitope_color", None),
        }.items()
        if v
    }

    label_mode = getattr(args, "label_mode", "callout_outer")
    label_format = getattr(args, "label_format", "short")
    label_style = {
        "color": getattr(args, "label_color", None),
        "bg": getattr(args, "label_bg", None),
        "border": getattr(args, "label_border", None),
        "line_color": getattr(args, "label_line_color", None),
        "scale": getattr(args, "label_size", 1.0),
    }

    label_panels_arg = getattr(args, "label_panels", None)
    if label_panels_arg:
        label_target_panels = {x.strip() for x in label_panels_arg.split(",") if x.strip()}
    elif len(layout_cfg["panels"]) == 1:
        label_target_panels = {"overview"}
    elif "zoom" in layout_cfg["panels"]:
        label_target_panels = {"zoom"}
    else:
        label_target_panels = {"overview"}

    use_native_for_png = (label_mode == "native")
    use_2d_overlay_for_png = label_mode in ("callout_outer", "capsule_inline", "plain_text")
    want_contacts = bool(getattr(args, "export_contacts", False))
    want_report = bool(getattr(args, "report_html", False))
    want_2d = bool(getattr(args, "diagram_2d", False)) or ("diagram2d" in layout_cfg["panels"]) or want_report
    style_2d_id = getattr(args, "style_2d", None) or AUTO_2D_STYLE.get(style_id, "nature_crisp_2d")

    try:
        rel_in = os.path.relpath(in_path, outdir).replace("\\", "/")
    except ValueError:
        # 跨盘符（如 Windows C: vs D:）无法生成相对路径时回退为绝对路径
        rel_in = in_path.as_posix()

    pml_log = [
        "# Auto-generated by pymol-complex-studio",
        f"# Style: {style_id} ({style_cfg['name_cn']}) | Palette: {palette_id} | Layout: {args.layout}",
        "reinitialize",
        f"load {rel_in}, complex_raw",
    ]

    cutoffs = resolve_cutoffs({
        "hbond": getattr(args, "hbond_cutoff", None),
        "saltbridge": getattr(args, "saltbridge_cutoff", None),
        "hydrophobic": getattr(args, "hydrophobic_cutoff", None),
        "pi_stack": getattr(args, "pi_cutoff", None),
        "halogen": getattr(args, "halogen_cutoff", None),
        "cation_pi": getattr(args, "cation_pi_cutoff", None),
        "metal": getattr(args, "metal_cutoff", None),
        "water_bridge": getattr(args, "water_cutoff", None),
        "hotspot": getattr(args, "hotspot_cutoff", None),
        "pocket": getattr(args, "pocket_cutoff", None),
    })
    key_res_raw = getattr(args, "key_residues", None)
    excl_res_raw = getattr(args, "exclude_residues", None)
    residue_spec = {
        "key_residues": [x.strip() for x in key_res_raw.split(",") if x.strip()] if key_res_raw else [],
        "exclude_residues": [x.strip() for x in excl_res_raw.split(",") if x.strip()] if excl_res_raw else [],
        "max_labels": int(getattr(args, "max_labels", 5) or 5),
    }
    int_backend = getattr(args, "interaction_backend", "auto")
    int_file = getattr(args, "interactions_file", None)
    custom_pml = getattr(args, "custom_pml", None)
    custom_py = getattr(args, "custom_py", None)

    is_cyanotype = (style_cfg.get("post_process") == "cyanotype")
    effective_bg_override = "#FFFFFF" if is_cyanotype else args.bg

    diagram_2d_info = None
    hooks_ran = []
    interaction_data = None
    with pymol2.PyMOL() as pm:
        cmd = pm.cmd
        pymol_ver = cmd.get_version()[0]
        obj_name = "complex_raw"
        cmd.load(str(in_path), obj_name)

        cinfo = detect_complex(
            cmd=cmd,
            obj_name=obj_name,
            pdb_path=str(in_path),
            forced_type=args.ctype,
            receptor_chain=args.receptor,
            partner_chain=args.partner,
            ligand_resn=args.ligand,
            antibody_h=args.antibody_h,
            antibody_l=args.antibody_l,
            antigen_chain=args.antigen,
            keep_all_chains=args.keep_all_chains,
        )
        cinfo["active_obj"] = obj_name

        # 统一执行相互作用后端（builtin / plip / custom_json / auto）
        interaction_data = run_interaction_backend(
            backend=int_backend,
            cmd=cmd,
            pdb_path=str(in_path),
            rec_sel=cinfo["receptor_sel"],
            par_sel=cinfo["partner_sel"],
            is_ligand=(cinfo.get("complex_type") == "ligand"),
            cutoffs=cutoffs,
            interactions_file=int_file,
            pymol_py=sys.executable,
            include_near_miss=True,
        )

        apply_res = apply_style(
            cmd=cmd,
            style_cfg=style_cfg,
            palette_cfg=palette_cfg,
            complex_info=cinfo,
            obj_name=obj_name,
            overlays=overlays,
            bg_override=effective_bg_override,
            gallery_mode=args.gallery_mode,
            pml_log=pml_log,
            enable_native_labels=use_native_for_png,
            role_overrides=role_overrides,
            label_format=label_format,
            cutoffs=cutoffs,
            residue_spec=residue_spec,
            precomputed_interactions=interaction_data,
        )

        if args.gallery_mode:
            px_w, px_h = 960, 720
        else:
            w_cm = float(args.width_cm or layout_cfg.get("default_width_cm", 12.5))
            if len(layout_cfg["panels"]) == 1:
                px_w = int(round(w_cm / 2.54 * args.dpi))
                px_h = int(round(px_w / float(layout_cfg.get("aspect_ratio", 1.333))))
            else:
                px_w, px_h = 1600, 1200

        panel_paths = {}
        panel_annotations = {}
        views_saved = {}

        # 若需要 2D 相互作用图，直接在当前已加载对象上提取几何并导出 .svg + .png（+ TSV / HTML 报告）
        contacts_tsv_path = None
        report_html_path = None
        if want_2d:
            d2d_png = outdir / f"{stem}_diagram2d.png"
            d2d_svg = outdir / f"{stem}_diagram2d.svg"
            diagram_2d_info = generate_2d_diagram(
                cmd=cmd,
                complex_info=cinfo,
                out_png=d2d_png,
                out_svg=d2d_svg,
                style_2d_id=style_2d_id,
                title=f"{in_path.stem} · 2D Interaction Map",
                label_format=label_format,
                mode_2d=getattr(args, "mode_2d", "auto"),
                width=1000,
                height=750,
                cutoffs=cutoffs,
                precomputed_interactions=interaction_data,
            )
            if "diagram2d" in layout_cfg["panels"]:
                panel_paths["diagram2d"] = d2d_png
            all_contacts = diagram_2d_info.pop("all_contacts", [])
            if want_contacts or want_report:
                contacts_tsv_path = export_contacts_tsv(all_contacts, outdir / f"{stem}.contacts.tsv")
            if want_report:
                report_html_path = export_interactive_report_html(
                    svg_path=d2d_svg,
                    contacts=all_contacts,
                    title=f"{in_path.stem} · 2D Interaction Report",
                    meta_summary={
                        "complex_type": cinfo.get("complex_type"),
                        "mode_2d": diagram_2d_info.get("mode"),
                        "style_2d": diagram_2d_info.get("style_2d"),
                        "method": diagram_2d_info.get("method", "geometric_rule_based"),
                    },
                    out_html=outdir / f"{stem}_report.html",
                )
        elif want_contacts:
            contacts_tsv_path = export_contacts_tsv(interaction_data.get("all_contacts", []), outdir / f"{stem}.contacts.tsv")

        pymol_panels = [pid for pid in layout_cfg["panels"] if pid != "diagram2d"]
        for idx, pid in enumerate(pymol_panels):
            if idx > 0:
                cmd.delete("surf_openbook_a")
                cmd.delete("surf_openbook_b")
                cmd.reinitialize()
                cmd.load(str(in_path), obj_name)
                apply_res = apply_style(
                    cmd=cmd,
                    style_cfg=style_cfg,
                    palette_cfg=palette_cfg,
                    complex_info=cinfo,
                    obj_name=obj_name,
                    overlays=overlays,
                    bg_override=effective_bg_override,
                    gallery_mode=args.gallery_mode,
                    pml_log=None,
                    enable_native_labels=use_native_for_png,
                    role_overrides=role_overrides,
                    label_format=label_format,
                    cutoffs=cutoffs,
                    residue_spec=residue_spec,
                    precomputed_interactions=interaction_data,
                )

            # 仅当布局含独立 zoom 面板时才强制 overview 为全景（dual_3d_2d 中口袋风直接显示大特写更清晰！）
            cam_info = compute_smart_camera(
                cmd, cinfo, style_cfg, panel_id=pid, apply_result=apply_res,
                force_global=("zoom" in layout_cfg["panels"] and pid == "overview"),
            )
            if custom_pml or custom_py:
                hooks_ran = _run_user_hooks(cmd, cinfo, {"style": style_id, "panel": pid, "cutoffs": cutoffs}, custom_pml, custom_py, pml_log=pml_log if idx == 0 else None)
            scene_view = list(cmd.get_view())
            views_saved[pid] = cam_info

            if pid == "overview":
                pml_log.append(f"set_view {tuple(round(v, 4) for v in scene_view)}")

            out_panel = outdir / (f"{stem}.png" if len(layout_cfg["panels"]) == 1 else f"{stem}_{pid}.png")
            cmd.ray(px_w, px_h)
            cmd.png(str(out_panel), dpi=args.dpi)
            panel_paths[pid] = out_panel

            cands = apply_res.get("overlays", {}).get("label_candidates", [])
            if use_2d_overlay_for_png and pid in label_target_panels and cands:
                pts_2d = project_points([c["coord"] for c in cands], scene_view, px_w, px_h)
                panel_annotations[pid] = [
                    {"text": c["text"], "px": pt[0], "py": pt[1], "score": c["score"]}
                    for c, pt in zip(cands, pts_2d)
                ]

        # 保存带可拖动 PyMOL 原生标签的 .pse 会话
        cmd.delete("surf_openbook_a")
        cmd.delete("surf_openbook_b")
        cmd.reinitialize()
        cmd.load(str(in_path), obj_name)
        apply_style(
            cmd=cmd,
            style_cfg=style_cfg,
            palette_cfg=palette_cfg,
            complex_info=cinfo,
            obj_name=obj_name,
            overlays=overlays,
            bg_override=effective_bg_override,
            gallery_mode=args.gallery_mode,
            pml_log=None,
            enable_native_labels=(label_mode != "none"),
            role_overrides=role_overrides,
            label_format=label_format,
            cutoffs=cutoffs,
            residue_spec=residue_spec,
            precomputed_interactions=interaction_data,
        )
        compute_smart_camera(cmd, cinfo, style_cfg, panel_id="overview", apply_result=apply_res)
        if custom_pml or custom_py:
            _run_user_hooks(cmd, cinfo, {"style": style_id, "panel": "pse", "cutoffs": cutoffs}, custom_pml, custom_py, pml_log=None)
        pse_path = outdir / f"{stem}.pse"
        cmd.save(str(pse_path))

    pml_log.append(f"# png {stem}.png, width={px_w}, height={px_h}, dpi={args.dpi}, ray=1")
    pml_path = outdir / f"{stem}.pml"
    pml_path.write_text("\n".join(pml_log) + "\n", encoding="utf-8")

    if is_cyanotype:
        import numpy as np
        for pid, pp in list(panel_paths.items()):
            if pid == "diagram2d":
                continue
            arr = np.asarray(Image.open(pp).convert("RGB"), dtype=np.float32)
            lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0
            t = np.clip(1.0 - lum, 0.0, 1.0)[..., None]
            bg_c = np.array([13.0, 43.0, 69.0], dtype=np.float32)
            ln_c = np.array([242.0, 248.0, 255.0], dtype=np.float32)
            out = np.clip(bg_c * (1.0 - t) + ln_c * t, 0, 255).astype(np.uint8)
            Image.fromarray(out).save(str(pp), dpi=(args.dpi, args.dpi))
        apply_res["bg_hex"] = "#0D2B45"
        apply_res["bg_is_dark"] = True

    label_accent = label_style.get("line_color") or ("#00E5FF" if apply_res["bg_is_dark"] else palette_cfg.get("roles", {}).get("outline", "#343C48"))

    final_figure = panel_paths.get("overview")
    if len(layout_cfg["panels"]) == 1:
        if use_2d_overlay_for_png and panel_annotations.get("overview"):
            im = Image.open(final_figure).convert("RGBA")
            annotate_image_with_callouts(
                im,
                anchors=panel_annotations["overview"],
                bg_hex=apply_res["bg_hex"],
                accent_hex=label_accent,
                mode=label_mode,
                label_style=label_style,
            )
            if apply_res["bg_transparent"]:
                im.save(str(final_figure), dpi=(args.dpi, args.dpi))
            else:
                im.convert("RGB").save(str(final_figure), dpi=(args.dpi, args.dpi))
    else:
        comp_path = outdir / f"{stem}_panel_{args.layout}.png"
        compose_multi_panel(
            panel_paths=panel_paths,
            layout_cfg=layout_cfg,
            output_path=comp_path,
            bg_hex=apply_res["bg_hex"],
            width_cm=args.width_cm,
            dpi=args.dpi,
            title=args.title,
            coloring_mode=style_cfg.get("coloring_mode", "role"),
            electrostatics_info=apply_res.get("coloring", {}).get("electrostatics"),
            panel_annotations=panel_annotations if use_2d_overlay_for_png else None,
            label_accent_hex=label_accent,
            label_mode=label_mode,
            label_style=label_style,
        )
        final_figure = comp_path

    metadata = {
        "input": str(in_path),
        "style": style_id,
        "style_name_cn": style_cfg["name_cn"],
        "style_2d": style_2d_id if want_2d else None,
        "palette": palette_id,
        "role_overrides": role_overrides,
        "label_mode": label_mode,
        "label_format": label_format,
        "label_style": label_style,
        "layout": args.layout,
        "pymol_version": pymol_ver,
        "interaction_backend_requested": int_backend,
        "interaction_backend_used": interaction_data.get("method", "geometric_rule_based") if interaction_data else "none",
        "cutoffs": cutoffs,
        "residue_spec": residue_spec,
        "hooks_ran": hooks_ran,
        "interactions_method": interaction_data.get("method", "geometric_rule_based") if interaction_data else "geometric_rule_based",
        "complex_info": cinfo,
        "render_result": apply_res,
        "diagram_2d": diagram_2d_info,
        "views": views_saved,
        "outputs": {
            "final_figure": str(final_figure),
            "panels": {k: str(v) for k, v in panel_paths.items()},
            "pse": str(pse_path),
            "pml": str(pml_path),
            "contacts_tsv": str(contacts_tsv_path) if contacts_tsv_path else None,
            "report_html": str(report_html_path) if report_html_path else None,
        },
        "elapsed_sec": round(time.time() - t0, 2),
    }
    meta_path = outdir / f"{stem}_metadata.json"
    meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "style": style_id, "layout": args.layout, "final_figure": str(final_figure), "elapsed_sec": metadata["elapsed_sec"]}, ensure_ascii=False))
    return metadata


if __name__ == "__main__":
    a = parse_args()
    render_one(a)
