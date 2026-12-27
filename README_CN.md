# pymol-complex-studio（PyMOL 美化作图）

> **面向顶刊标准的 PyMOL 分子对接与复合物美化作图 Skill & CLI 工具箱**。全覆盖 **蛋白-多肽 / 小分子对接 / 抗体-抗原 / 蛋白-蛋白** 四类复合物，内置 **30 种本地实测 3D 风格 + 8 套 2D 相互作用图风格**、**15 套顶刊配色板**、**外环引线 / 防碰撞胶囊残基标注**、**自由取色**、**多面板主图自动拼接**，每次运行同步导出 **高清 PNG + 矢量 SVG + 可手调 `.pse` + 可复现 `.pml`**。

[English](README.md) · **简体中文**

[![PyMOL](https://img.shields.io/badge/PyMOL-2.5%2B%20%2F%203.x-0b6bcb)](https://pymol.org/)
[![Styles](https://img.shields.io/badge/实测风格-30%20×%204%20类复合物-137333)](https://vinca-hub.github.io/pymol-complex-studio/)
[![License: MIT](https://img.shields.io/badge/License-MIT-slate.svg)](LICENSE)

👉 **[在线中英双语交互风格展台](https://vinca-hub.github.io/pymol-complex-studio/)** ·（[本地文件：`docs/index.html`](docs/index.html)）

![30 种顶刊实测 PyMOL 风格总览](docs/hero_grid.png)

---

## 核心特性

- **4 类复合物自动识别**：蛋白-多肽（`1YCR`）、小分子对接（`1T46`）、抗体-抗原（`1VFB`）、蛋白-蛋白（`1BRS`），自动过滤缓冲液/离子并聚焦多拷贝对称结构中最紧的结合链对。
- **30 种招牌风格 × 15 套顶刊配色板（共 120 张真实渲染画廊图）**：涵盖光影材质、几何表征（MolScript 哑铃飘带、极简细管、甘草棒、ACS 球棍、线框网格、点云包络）、表面属性（YRB、Eisenberg 疏水性、APBS/库仑静电势、AlphaFold pLDDT、B-factor Putty、柔和 N→C 彩虹、空腔壳）、专题场景（JMC 药化口袋、免疫表位、Okabe-Ito 色盲无障碍、聚光灯剖面）与封面线稿（暗黑微光、黑白线稿、工程青晒蓝图）。
- **交互式多面板实时预览器（12 张真实实测多面板图）**：在 [在线展台](https://vinca-hub.github.io/pymol-complex-studio/) 中切换复合物类型 / 布局（单图 / 双联 / 三联 / 四联）/ 风格即可立即看到真实合成主图或实时联动布局示意。
- **外环引线式零遮挡残基标注（`smart_labels.py`）**：经本地实测校验的 PyMOL 正交/透视 3D→2D 精确投影（最大误差 ≤ 1.5 px），自动按分子轮廓左右外环分栏排布，2× 超采样抗锯齿折线引导线，双联/四联默认仅在局部放大图上标注；导出的 `.pse` 中仍保留可手工拖动微调的 PyMOL 原生标签。
- **标注与配色全自由定制（v2.0）**：支持 **外环引线式（`callout_outer`）**、**贴近残基防碰撞胶囊式（`capsule_inline`）** 与 **纯文字无修饰防遮挡（`plain_text`：零底色/零边框/零引线，自动避开结构落位到空白区）** 自由切换，自定义文字色、胶囊底色、边框色、引线色、字号倍率及格式（`Leu54` / `Leu54(A)` / `L54`）；支持自由指定 **受体 / 伴侣 / 配体 / 热点 / CDR / 表位** Hex 颜色。
- **顶刊多风格 2D 相互作用图模块（5 种学术形态 · 8 套皮肤 · SVG 矢量 + PNG 双输出）**：小分子采用 **RDKit** 标准 2D 化学式描绘，内置 **Schrödinger Maestro 分色口袋轮廓色带（`maestro`）** 与经典 **LigPlot+ 红睫毛弧（`ligplot`）**；多肽默认采用 **RDKit 真实氨基酸化学残基展开图（`chem_res`，含主链氢键 `(bb)` 标注）**；抗体/PPI 默认采用 *Nature/Cell* 级 **界面接触矩阵热图（`contact_map`，含 Hotspot 边缘柱条）** 与可选 **环形弦图（`chord`）**；支持 `--mode-2d` 切换与 **`dual_3d_2d` / `triad_3d_2d`** 3D+2D 联拼主图。
- **多面板主图自动拼接**：内置 `single`、`global_inset`（双联）、`triad_openbook`（三联翻书）、`quad_full`（四联主图）、`dual_3d_2d`、`triad_3d_2d`，自动绘制虚线放大框、面板标号 `a`–`d` 与底部色标图例。
- **可复现交付 & 交互式报告**：同步生成高清 PNG、多面板主图、矢量 SVG、`.pse` 会话、`.pml` 脚本与 `metadata.json`；支持 `--export-contacts`（机读 `.contacts.tsv`）与 **`--report-html`**（零 CDN 离线单文件交互报告：含 **`2.5–4.5 Å` 阈值滑块**、SVG ↔ 表格双向悬停高亮、统计图及 CSV/SVG/3× PNG 导出）。
- **扩展相互作用、输入规范与钩子（v2.2–v2.3）**：内置几何规则检测 **卤键 / 阳离子–π / 金属配位 / 水桥**；明确 **作图前输入规范**（`config/render_spec.example.json`），支持 **`--key-residues` / `--exclude-residues` / 各类作用力距离阈值全可配**、**`--interaction-backend auto|builtin|plip|custom_json`**（探测已装 PLIP 或导入外部 TSV/JSON）、**`--custom-pml` / `--custom-py` 渲染前钩子** 及两阶段只读依赖检查器 **`scripts/check_deps.py`**（启动仅跑 `--stage core` 检查必备依赖，未提供关键残基时才按需跑 `--stage plip`；仅在用户确认 `--yes` 后于独立 conda 环境安装）；配套突变对比、多 Pose 叠合、轨迹频率热图、批量对比网格与 `.skill` 自动打包。

![多面板自动拼图实测效果](docs/hero_multipanel.png)

---

## 完整工作流程

```mermaid
flowchart TD
    S0["阶段 0: check_deps.py --stage core"] --> C0{"核心依赖齐备?"}
    C0 -- 否 --> I0["确认后建独立 pymol_studio 环境"]
    C0 -- 是 --> S1["阶段 1: 选风格与输入规范 (qa_flow.md)"]
    I0 --> S1

    S1 --> C1{"已给关键残基或接触表?"}
    C1 -- 是 --> S2["阶段 2: 结构加载与自动识别"]
    C1 -- 否 --> P0["按需跑 --stage plip"]
    P0 -- 已装 --> S2
    P0 -- 未装 --> P1["二选一: 内置 builtin 或独立装 plip"]
    P1 --> S2

    S2 --> S3["阶段 3: 统一相互作用计算 (8 类作用力)"]
    S3 --> S4["阶段 4: RDKit 2D 图与离线 HTML 报告"]
    S3 --> S5["阶段 5: PyMOL 3D 渲染与钩子脚本"]
    S4 --> S6["阶段 6: 防遮挡标注与多面板自动拼图"]
    S5 --> S6
    S6 --> S7["阶段 7: 输出 PNG/SVG/.pse/.pml/metadata.json"]
```

| 阶段 | 核心脚本 | 主要职责与可选分支 |
|---|---|---|
| **0. 两阶段依赖检查** | `scripts/check_deps.py`、`find_pymol.py` | 必查 `--stage core`（`PyMOL / NumPy / Pillow / RDKit`）；仅在未给 `--key-residues` 或 `--interactions-file` 且需自动分析时按需跑 `--stage plip` |
| **1. 选风格与确认参数** | `docs/index.html`、`references/qa_flow.md` | 浏览器选风格复制口令，或传 `--config render_spec.json`（模板：`config/render_spec.example.json`；CLI 覆盖 JSON） |
| **2. 结构解析** | `render_complex.py`、`complex_detect.py` | headless `pymol2` 真实加载 `.pdb/.cif`，自动判别 `peptide / ligand / antibody / ppi`（支持手动指定链与 `--keep-all-chains`） |
| **3. 相互作用计算** | `interaction_backends.py`、`interactions.py` | 支持 `auto / builtin / plip / custom_json`；一次计算 8 类作用力（氢键、盐桥、疏水、π–π、卤键、阳离子–π、金属、水桥），供 3D/2D/TSV/HTML 共用 |
| **4. 2D 图与报告** | `diagram_2d.py`、`export_report.py` | RDKit 绘制 `maestro / ligplot / chem_res` 或输出 `contact_map / chord`（`.png + .svg`）；按需导出 `.contacts.tsv` 与离线交互式 `_report.html` |
| **5. 3D 逐面板渲染** | `style_engine.py`、`electrostatic.py` | 应用风格、配色与自定义角色颜色，计算智能镜头，在 `ray` 前执行可选 `--custom-pml / --custom-py` 钩子，真实 `cmd.ray()` 出图 |
| **6. 标注与拼图** | `smart_labels.py`、`compose_figure.py` | 精确 3D→2D 投影防遮挡标注（`callout_outer / capsule_inline / plain_text / native`），按顶刊栏宽与 DPI 自动合成 `single / global_inset / triad_openbook / quad_full / dual_3d_2d / triad_3d_2d` |
| **7. 交付与透明披露** | `render_complex.py` | 输出主图 PNG、分面板 PNG、可拖标签 `.pse`、相对路径 `.pml` 及审计用 `_metadata.json`（披露后端、阈值、静电降级与 pLDDT 标记） |

> **主流程外独立分析脚本**：突变对比 / 多结构叠合（`scripts/analysis_views.py`）· 多帧轨迹接触频率热图（`scripts/trajectory_contacts.py`）· 批量多姿态对比网格（`scripts/batch_render.py`）。

---

## 快速上手

### 1. 作为 AI Agent Skill 使用

将本项目放到对应 Agent 的 skills 目录：

- **Antigravity**：`~/.gemini/config/skills/pymol-complex-studio`（或 `<工作区>/.agents/skills/pymol-complex-studio`）
- **Claude Code**：`~/.claude/skills/pymol-complex-studio`
- **Codex**：`~/.codex/skills/pymol-complex-studio`

用浏览器打开 `docs/index.html` 浏览并对比风格，点击 **「复制 Agent 定制口令」**，连同你的 `.pdb / .cif` 路径发给 Agent 即可。

### 2. 直接命令行运行（无需 Agent）

```powershell
# 自动探测本地 PyMOL Python（也可通过环境变量 PYMOL_PYTHON 指定）
$pymolPy = python scripts/find_pymol.py

& $pymolPy scripts/render_complex.py `
  --input assets/sample_pdbs/1T46.pdb `
  --style jmc_medchem_pocket `
  --layout global_inset `
  --type ligand `
  --label-mode callout_outer `
  --dpi 300 `
  --outdir ./pymol_output
```

### 3. 重新生成画廊与 GitHub 展台

```powershell
& $pymolPy scripts/build_gallery.py
python scripts/build_showcase.py
```

---

## 透明性说明

- **APBS 降级披露**：当本机 `apbs` 无法启动（如 Windows 缺 `MSVCR120.dll`）时，自动切换为 `pdb2pqr`（AMBER 部分电荷）+ NumPy 连续库仑静电势 OpenDX 网格，并在 `metadata.json`、面板徽章和底部色标条中明确标注 `coulomb_pqr_fallback`。
- **AlphaFold pLDDT**：对于晶体结构（非 pLDDT 置信度），`metadata.json` 中 `plddt_is_true` 为 `false`，按 B-factor 连续渐变着色。
- **抗体 CDR 范围**：自动高亮使用常见 Kabat/Chothia 窗口近似，正式投稿前请结合 ANARCI / IMGT 编号在 `.pse`/`.pml` 中精修。

---

## 致谢与协议

- 样例结构来自公开 **RCSB PDB**：`1YCR`、`1T46`、`1VFB`、`1BRS`。
- YRB 原子级着色参考 **Hagemans et al. (2015)**, *Front. Mol. Biosci.* 2:56。
- 采用 [MIT License](LICENSE) 开源。
