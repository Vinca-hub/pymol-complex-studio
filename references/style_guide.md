# PyMOL 顶刊复合物风格指南与参数速查

本指南配套 `config/styles.json`（**30 种 3D 风格**）、`config/styles_2d.json`（**8 套 2D 交互图风格**）、`config/palettes.json`（**15 套配色板**）与 `config/layouts.json`（**6 种布局**），适用于 **蛋白-多肽 / 小分子对接 / 抗体-抗原 / 蛋白-蛋白** 四类结构。

## 1. 首批 15 种核心招牌风格速查

> 说明：下表列出首批 15 种经典预设，完整 **30 种 3D 风格与 8 套 2D 风格** 请以 [config/styles.json](../config/styles.json)、[config/styles_2d.json](../config/styles_2d.json) 或交互展台 [docs/index.html](../docs/index.html) 为准。

| # | 风格 ID | 中文名 | 参考刊物/来源 | 核心技术特征 | 最推荐用途 |
|---|---|---|---|---|---|
| 1 | `nature_crisp` | Nature 锐利描边风 | Nature / Science / NSMB | `ray_trace_mode=1` + 适中阴影 + 利落描边 | 所有正文主图万金油 |
| 2 | `baker_rfd` | Baker Lab 剪纸哑光风 | Baker Lab / RFdiffusion | 零高光 + AO + 暖沙受体 + 橙色热点 | 多肽设计、PPI、AIDD |
| 3 | `chimerax_soft` | ChimeraX 柔光陶泥风 | UCSF ChimeraX / Cryo-EM | 强 AO (`scale=25`) + 极低镜面反射 | 复杂大复合物、表面凹凸 |
| 4 | `goodsell` | Goodsell 水彩插画风 | Molecule of the Month | `ray_trace_mode=3` + 零阴影 + VDW 球 | 科普、综述、Graphical Abstract |
| 5 | `cell_cylindrical` | Cell 圆柱螺旋莫兰迪风 | Cell / Molecular Cell | `cartoon_cylindrical_helices=1` + 低饱和莫兰迪 | 螺旋丰富的受体/复合物 |
| 6 | `alabaster_porcelain` | 白瓷极简聚焦风 | Nature / Cell 综述 | 全受体极浅灰白瓷 + 单一高对比焦点 | 突出突变热点或唯一配体 |
| 7 | `frosted_glass` | 磨砂玻璃透视风 | 通用包络透视 | `transparency=0.65` + `two_sided_lighting=1` | 深埋口袋、内部残基透视 |
| 8 | `dark_cover_glow` | 暗黑封面微光风 | Nature / Cell Cover | `#090D16` 黑底 + 荧光青/金/品红 + 雾化景深 | 封面投稿、海报、PPT |
| 9 | `glossy_studio` | 光泽摄影棚 3D 风 | 顶刊 TOC / 汇报 | `ray_trace_mode=0` + 高 `specular`/`shininess` | 汇报封面、产品/课题主视觉 |
| 10 | `jmc_medchem_pocket` | JMC 药化口袋精绘风 | J. Med. Chem. / ACS | 无重影 + 球棍配体 + 彩色虚线区分作用力 | 小分子对接、SAR 解释 |
| 11 | `yrb_interface` | YRB 疏水-电荷联合风 | Hagemans et al. 2015 | 黄(纯碳)/红(D,E)/蓝(K,R)/白(极性) | PPI / 抗体 / 多肽互补面 |
| 12 | `apbs_electrostatic` | APBS 真实静电势风 | Nature / Cell 静电标准 | 红(-5)→白→蓝(+5 kT/e)，内置降级保护 | 电荷互补、核酸/口袋极性 |
| 13 | `alphafold_plddt` | AlphaFold 置信度风 | AFDB / ColabFold / AF3 | 官方四段置信度色（兼容 0–1 和 0–100） | 预测模型质量展示 |
| 14 | `spotlight_cutaway` | 聚光灯剖面透视风 | 深腔剖面标准 | `clip slab` + `ray_interior_color` 实心截面 | 深埋配体、穿膜通道、口袋 |
| 15 | `ink_blueprint` | 纯黑白钢笔线稿风 | 示意图 / 专利 | `ray_trace_mode=2` 极细黑白线稿 | TOC 草图、黑白印刷、矢量描摹 |

## 2. 配色无障碍与审稿规范

- 投稿 *Nature* / *Science* / *Cell* 主图时，优先选择 `okabe_ito`（标有 ★色盲友好）或 `alabaster` / `monochrome_ink`。
- 使用 `apbs_electrostatic` 时，请务必在 `metadata.json` 中核对 `electrostatics_method`：
  - `apbs`：真实 Poisson-Boltzmann 求解（单位 kT/e）；
  - `vacuum_fallback` 或 `charge_residue_fallback`：已降级，**论文图注中严禁写成 APBS！**
- 使用 `alphafold_plddt` 时，请核对 `plddt_is_true`：若为实验晶体结构（`false`），应表述为 “colored by crystallographic B-factor”。
- 抗体-抗原自动高亮的 CDR 区间使用常见 Kabat/Chothia 窗口近似，正式投稿前请结合 ANARCI / IMGT 编号精确微调 `.pml` 或 `.pse`。

## 3. 常用扩展参数

- 期刊标准栏宽：单栏 `8.5 cm`、半宽 `12.5 cm`、双栏 `17.5 cm`；
- DPI：正文位图 `300 DPI`，含细线/小标签建议 `600 DPI`；
- 手工精修：打开输出的 `.pse` 会话文件即可直接旋转微调视角、拖动标签、修改 `role_*` 命名选择集颜色。
