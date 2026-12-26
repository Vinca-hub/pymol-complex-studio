# Skill 内置问答流程规范（Interactive QA Flow）

当用户调用 `pymol-complex-studio` 时，按以下 3 条分支处理，既避免漏问关键条件，也不打扰已经给出完整口令的用户：

## 分支 A：用户尚未选定风格
1. **先给可视化面板入口**：把 `<SKILL_DIR>/docs/index.html`（或本地 `assets/panel.html`）路径展示给用户，并说明可直接双击打开浏览器预览 15 种实测风格（支持 4 类复合物切换、Before/After 对比与并排对比），选好后可点「复制 Agent 定制口令」发回来。
2. **结构化简短提问**（一次性问清，最多 4 题）：
   - **Q1**：输入结构文件路径，以及复合物类型（蛋白-多肽 / 小分子对接 / 抗体-抗原 / 蛋白-蛋白；是否需要手动指定链 ID 或配体残基名？）；
   - **Q2**：喜欢的风格 ID（如 `baker_rfd`、`jmc_medchem_pocket`、`yrb_interface`、`nature_crisp` 等）；
   - **Q3**：配色板与叠加层（保持风格默认，还是改用 `okabe_ito` 色盲友好、增删氢键/盐桥/π-π/热点/标签？标签默认采用 **`Leu54` 简洁外环引线零遮挡排版** `--label-mode callout_outer`，双联/四联图仅在放大特写图上标字，`.pse` 内保留可拖动原生标签）；
   - **Q4**：输出布局与规格（`single` 单图 / `global_inset` 双联 / `triad_openbook` 三联翻书 / `quad_full` 四联主图；白底或透明；300 或 600 DPI）。

## 分支 B：用户已粘贴面板生成的定制口令
口令示例：
`使用 pymol-complex-studio 渲染： 风格: baker_rfd | 配色: okabe_ito | 类型: peptide | 布局: triad_openbook | 叠加: hbonds,saltbridge,hotspots,labels | 背景: #FFFFFF | 导出: png+pse+pml, 300dpi`

处理方式：
- 解析参数并跳过冗余提问；
- 仅在缺少输入结构路径（或 PDB 含多条歧义链/多配体）时补问 1 句确认链角色；
- 参数齐全后立即调用 `render_complex.py`，并交付：
  1. 最终主图 PNG（及分面板 PNG）；
  2. 可手动微调的 `.pse` 会话；
  3. 可复现的 `.pml` 脚本；
  4. `metadata.json` 中的关键检测/降级提醒（例如 APBS 是否降级、是否自动裁剪了多拷贝链）。

## 分支 C：成图后快速迭代
支持用户自然语言反馈，如：
- “换成 `dark_cover_glow` 风格重出一张封面版”
- “把标签去掉、加上 π-π 堆积虚线”
- “配体换成 Okabe-Ito 配色并改成四联图”
只需保留其他参数不变，替换相应 CLI 参数重新调用即可。
