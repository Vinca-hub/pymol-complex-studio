# Skill 内置问答与作图前输入规范（Input Contract · v2.3）

本规范明确规定 **`pymol-complex-studio` 作图前需要确认的输入项**（支持“懒人全默认一键出图”，也支持“专家全参数精细控制”）。

---

## 0. 两阶段按需依赖检查（通用化必走闸门）

### 阶段 1｜必备核心检查（每次启动必跑，不提 PLIP）
```bash
python "<SKILL_DIR>/scripts/check_deps.py" --stage core
```
- 仅检测必备核心：**`PyMOL` + `NumPy` + `Pillow` + `RDKit`**；
- 若 `core_ready` 为 `false`，先向用户展示缺失项与预计耗时（`conda-forge` 约 1–3 分钟），**经用户明确同意后**再执行：
  `python "<SKILL_DIR>/scripts/check_deps.py" --install-pymol --yes`（装入独立 `pymol_studio` 环境，不碰用户原有环境）。

### 阶段 2｜确认是否需要 PLIP（仅在用户未提供关键残基时按需触发）
- **若用户已提供 `--key-residues` 或外部接触表 `--interactions-file`** → **直接跳过 PLIP 检查与安装**，立即开始渲染。
- **若用户未提供关键残基**且需要自动识别非共价作用力/热点时，才运行：
  ```bash
  python "<SKILL_DIR>/scripts/check_deps.py" --stage plip
  ```
  - 已装 PLIP → 可直接用 `--interaction-backend plip`；
  - 未装 PLIP → 明确给用户二选一：
    1. **直接用零安装内置几何规则（`builtin`，秒出图）**；
    2. **经用户同意后装入独立 `plip` conda 环境（约 2–5 分钟，含 `openbabel`）**：`python "<SKILL_DIR>/scripts/check_deps.py" --install-plip --yes`。

---

## 1. 作图前输入清单（必填 1 项 + 选填 5 组）

| 分组 | 字段 / CLI 参数 | 默认值（用户未指定时） | 说明 |
|---|---|---|---|
| **必填** | `--input`（或 `--config spec.json`） | *必须提供* | `.pdb` / `.cif` 路径（参考模板：[render_spec.example.json](../config/render_spec.example.json)） |
| **选填 1｜链角色** | `--type`、`--receptor`、`--partner`、`--ligand`、`--antibody-h/-l`、`--antigen` | `auto` 自动识别 | 多链对称晶体可加 `--keep-all-chains` 关闭自动裁剪 |
| **选填 2｜关键残基** | `--key-residues`、`--exclude-residues`、`--pocket-cutoff`、`--max-labels` | `4.5 Å` 内自动选 Top `5` | 手动传如 `A:54,A:72,B:23` 强制展示并标字；支持排除不想标的残基 |
| **选填 3｜作用力与距离阈值** | `--overlays` + `--hbond-cutoff` 等 | 氢键 `3.5` / 盐桥 `4.0` / 疏水 `3.9` / π–π `5.6` / 卤键 `3.8` / 阳离子–π `6.0` / 金属 `2.8` / 水桥 `3.5` Å | 可按需增删 8 类作用，阈值全可覆盖，3D/2D/TSV/HTML 100% 同步 |
| **选填 4｜检测后端** | `--interaction-backend`、`--interactions-file` | `auto`（有 PLIP 用 PLIP，无则 `builtin`） | 可选 `builtin` / `plip` / `custom_json`（支持外部 PLIP/ProLIF/Maestro 导出的 JSON 或 TSV） |
| **选填 5｜视觉与脚本钩子** | `--style`、`--palette`、`--layout`、`--label-mode`、`--dpi`、`--custom-pml`、`--custom-py` | `nature_crisp` / `callout_outer` / `300 dpi` | `--label-mode` 支持 `callout_outer` / `capsule_inline` / `plain_text` / `native` / `none`；可挂自定义 `.pml` 或 `.py` 钩子 |

---

## 2. 三条交互分支

### 分支 A：用户尚未选定参数
1. 展示可视化展台入口：本地 `<SKILL_DIR>/docs/index.html` 或在线 `https://vinca-hub.github.io/pymol-complex-studio/`（**30 种 3D 风格热门置顶 + 8 套 2D 皮肤 + 实时多面板预览**）。
2. 用 **1 轮简洁问答** 确认：
   - **Q1**：输入 `.pdb/.cif` 路径（及是否手动指定链/配体）；
   - **Q2**：喜欢的 3D/2D 风格与布局（单图 / 双联 / 三联翻书 / 四联 / `dual_3d_2d` / `triad_3d_2d`）及标注模式（外环引线 / 胶囊 / 纯文字无修饰）；
   - **Q3**：关键残基与相互作用（自动按默认阈值挑选，还是指定 `--key-residues`、增删氢键/盐桥/卤键/金属/水桥、改距离阈值或用 PLIP 后端？）；
   - **Q4**：是否需要 `.contacts.tsv`、离线交互式 `--report-html` 报告，或挂自定义 `.pml` / `.py` 精修脚本？（回复“全默认”即可直接渲染。）

### 分支 B：用户已粘贴展台口令或提供 `spec.json`
- 解析参数跳过冗余提问；仅在缺少结构路径或链角色存在歧义时补问 1 句。
- 渲染完成后交付：**最终主图 PNG + 分面板 PNG + `.pse` + `.pml` + `metadata.json`**（以及按需导出的 `.svg` / `.contacts.tsv` / `_report.html`），并诚实披露：
  - 实际使用的 `interaction_backend_used`（`plip_xml` / `geometric_rule_based` / `custom_file`）；
  - 实际应用的 `cutoffs` 与识别到的链/关键残基；
  - `apbs_electrostatic` 是否回退、`alphafold_plddt` 是否为真实 pLDDT。

### 分支 C：成图后快速迭代
支持自然语言微调（如“把氢键阈值收到 `3.2 Å`，只标 `Leu54,Tyr100` 改成纯文字模式”“挂上 `custom_view.pml` 重出 600 DPI”），保留其余参数不变直接重渲。
