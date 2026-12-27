---
name: pymol-complex-studio
description: Publication-ready PyMOL beautification and multi-panel figure toolkit covering protein-peptide, protein-ligand docking, antibody-antigen, and protein-protein complexes. Includes 30 locally verified styles, 15 curated palettes, an interactive bilingual style gallery with live multi-panel previewer (12 real composite demos), zero-overlap outer callout residue labels, and editable .pse + reproducible .pml exports.
---

# pymol-complex-studio

## When to Use
- Polishing molecular docking results or macromolecular complexes (**peptide / small-molecule ligand / antibody-antigen / protein-protein**).
- Letting the user preview and pick from curated top-journal visual styles before rendering.
- Producing **high-DPI PNG + auto-composed multi-panel main figures + editable `.pse` + reproducible `.pml`**.

## Cross-Platform PyMOL Discovery
Do not hardcode a machine-specific path. Check **core dependencies only** first (does **not** check or mention PLIP):

```bash
python "<SKILL_DIR>/scripts/check_deps.py" --stage core
python "<SKILL_DIR>/scripts/find_pymol.py"
```

Set `PYMOL_PYTHON` to override automatic discovery (e.g., Windows/macOS/Linux Conda environments). The script prefers an environment equipped with `pymol2`, `Pillow`, `NumPy`, `RDKit`, and `pdb2pqr`.

## Workflow

0. **Two-Stage On-Demand Dependency Check**
   - **Stage 1 (Always, core only):** Run `python "<SKILL_DIR>/scripts/check_deps.py" --stage core` to check `PyMOL`, `NumPy`, `Pillow`, and `RDKit`. Do **not** probe or propose installing PLIP yet. If `core_ready` is `false`, report the missing packages and estimated time (`1–3 min` via `conda-forge`) and obtain explicit user confirmation before running `--install-pymol --yes` (creates an isolated `pymol_studio` conda env).
   - **Stage 2 (Lazy, PLIP only when needed):**
     - If the user **already provides** `--key-residues` or `--interactions-file`, **skip PLIP completely** and proceed directly to rendering.
     - Only if the user **does not** provide key residues and wants automatic interaction/hotspot detection, run `python "<SKILL_DIR>/scripts/check_deps.py" --stage plip`. If `plip_found` is `true`, use `--interaction-backend plip`; otherwise offer a clear choice: **(a)** zero-install built-in geometry rules (`builtin`, instant), or **(b)** user-approved installation into an isolated `plip` conda env (`--install-plip --yes`, ~2–5 min, never modifies the existing PyMOL env).

1. **Interactive Style Selection (Q&A)**
   - If the user has **not** picked a style yet, direct them to open `<SKILL_DIR>/docs/index.html` in a browser to compare all 30 verified 3D styles and 8 2D interaction styles and copy a customized prompt. Then confirm in one concise turn per [qa_flow.md](references/qa_flow.md): input PDB/mmCIF & chain roles, style ID, palette/overlays, and layout/DPI.
   - If the user **already pasted a prompt** from the gallery with an input structure, proceed directly to rendering.

2. **Run Unified CLI**
   ```bash
   PYMOL_PY=$(python "<SKILL_DIR>/scripts/find_pymol.py")
   "$PYMOL_PY" "<SKILL_DIR>/scripts/render_complex.py" \
     --input "<complex.pdb|.cif>" \
     --style "<style_id>" \
     --palette "<optional_palette_id>" \
     --layout "<single|global_inset|triad_openbook|quad_full>" \
     --type "<auto|peptide|ligand|antibody|ppi>" \
     --overlays "<hbonds,saltbridge,pi_stack,hotspots,labels or none>" \
     --label-mode "<callout_outer|native|none>" \
     --bg "<optional #FFFFFF or transparent>" \
     --dpi 300 \
     --width-cm 17.5 \
     --outdir "./pymol_output"
   ```

   Optional custom role colors & label styling (v2.0):
   - `--receptor-color "#DCE7F3" --partner-color "#E87A3E" --ligand-color "#2E9E6B"` (`--hotspot-color`, `--cdr-color`, `--epitope-color`)
   - `--label-mode <callout_outer|capsule_inline|plain_text|native|none>` (outer elbow leaders, inline collision-avoiding capsules, bare zero-decoration plain text avoiding structures, or native)
   - `--label-format <short|chain|oneletter>` (`Leu54` / `Leu54(A)` / `L54`)
   - `--label-color "#0F172A" --label-bg "#FEF3C7EE" --label-border "#D97706" --label-line-color "#B45309" --label-size 1.0`
   - `--diagram-2d --style-2d <nature_crisp_2d|jmc_ligplot_2d|baker_pastel_2d|morandi_2d|okabe_colorblind_2d|dark_cover_2d|blueprint_cyanotype_2d|monochrome_ink_2d> --mode-2d <auto|maestro|ligplot|chem_res|contact_map|chord>` (RDKit 2D chemistry for ligand Maestro/LigPlot+ & peptide DimPlot; Contact Map heatmap & Circular Chord for antibody/PPI; dual SVG + PNG; combine with `--layout dual_3d_2d` or `triad_3d_2d`)
   - `--overlays <hbonds,saltbridge,pi_stack,hydrophobic,halogen,cation_pi,metal,water_bridge,hotspots,labels>` (geometric rule-based by default, or PLIP / custom file via `--interaction-backend`)
   - **Input Contract & Hooks (v2.3)**:
     - Two-stage dependency check (read-only by default; ask user before `--install-pymol/--install-plip --yes`): `python "<SKILL_DIR>/scripts/check_deps.py" --stage core` (required core only); run `--stage plip` **only** when the user does not provide `--key-residues` or `--interactions-file`
     - Config file: `--config render_spec.json` (template: [config/render_spec.example.json](config/render_spec.example.json); CLI overrides JSON)
     - Explicit key residues & cutoffs: `--key-residues A:54,B:23 --exclude-residues A:12 --pocket-cutoff 4.5 --max-labels 5 --hbond-cutoff 3.5 --saltbridge-cutoff 4.0 --hydrophobic-cutoff 3.9 --pi-cutoff 5.6 --halogen-cutoff 3.8 --cation-pi-cutoff 6.0 --metal-cutoff 2.8 --water-cutoff 3.5`
     - Pluggable backends: `--interaction-backend <auto|builtin|plip|custom_json> [--interactions-file contacts.json|.tsv]`
     - Custom hooks (run only user-trusted local scripts before `ray` & `.pse` save): `--custom-pml tweaks.pml --custom-py hook.py` (hook signature: `apply_hook(cmd, complex_info, metadata)`)
   - `--export-contacts` & `--report-html` (exports `<stem>.contacts.tsv` + offline interactive HTML report with `2.5–4.5 Å` slider, SVG↔table hover linking, charts & CSV/SVG/PNG export)

   Special Analysis & Batch Modes:
   - Mutation comparison: `python scripts/analysis_views.py --mode mutation --wt wt.pdb --mut mut.pdb --site A:54 --outdir ./out`
   - Multi-structure / docking overlay + RMSD: `python scripts/analysis_views.py --mode overlay --inputs a.pdb,b.pdb,c.pdb --outdir ./out`
   - Multi-frame trajectory contact persistence heatmap: `python scripts/trajectory_contacts.py --inputs traj.pdb --outdir ./out`
   - Batch comparison grid: `python scripts/batch_render.py --input-dir ./poses --style nature_crisp --cols 3 --outdir ./batch_out`

   Optional manual role flags:
   - `--receptor A --partner B` (peptide / PPI)
   - `--receptor A --ligand STI` (small-molecule docking)
   - `--antibody-h B --antibody-l A --antigen C` (antibody-antigen)
   - `--keep-all-chains` (disable automatic best-dimer trimming for symmetric multi-copy PDBs)

3. **Report Outputs & Scientific Caveats Honestly**
   - Return paths to the final PNG, individual panel PNGs, `.pse` session, and `.pml` script.
   - Always inspect `metadata.json` and disclose:
     - Detected chains / ligand assignment;
     - Whether `apbs_electrostatic` used real `apbs` or fell back to `coulomb_pqr_fallback` / `charge_residue_fallback`;
     - Whether `alphafold_plddt` detected real pLDDT scores (`plddt_is_true`) or mapped crystallographic B-factors;
     - Any `skipped_settings`.

## Directory Reference
- Styles: [config/styles.json](config/styles.json)
- Palettes: [config/palettes.json](config/palettes.json)
- Multi-panel layouts: [config/layouts.json](config/layouts.json)
- Style & accessibility guide: [references/style_guide.md](references/style_guide.md)
- Interactive Q&A guide: [references/qa_flow.md](references/qa_flow.md)
