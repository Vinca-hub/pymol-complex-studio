# pymol-complex-studio

> **Publication-ready PyMOL beautification & multi-panel figure toolkit** for AI coding agents and command-line structural biologists. Covers **protein–peptide**, **small-molecule docking**, **antibody–antigen**, and **protein–protein** complexes with **30 verified 3D styles**, **8 matching 2D interaction styles**, **15 curated palettes**, **zero-overlap outer callout / capsule labels**, and full **PNG + SVG + `.pse` + `.pml`** exports.

**English** · [简体中文](README_CN.md)

[![PyMOL](https://img.shields.io/badge/PyMOL-2.5%2B%20%2F%203.x-0b6bcb)](https://pymol.org/)
[![Styles](https://img.shields.io/badge/Verified%20Styles-30%20×%204%20Complexes-137333)](https://vinca-hub.github.io/pymol-complex-studio/)
[![License: MIT](https://img.shields.io/badge/License-MIT-slate.svg)](LICENSE)

👉 **[Live Interactive Bilingual Style Gallery](https://vinca-hub.github.io/pymol-complex-studio/)** · ([Local file: `docs/index.html`](docs/index.html))

![30 Publication-Ready PyMOL Styles](docs/hero_grid.png)

---

## Key Features

- **4 Complex Types Auto-Detected**: Protein–peptide (`1YCR`), small-molecule docking (`1T46`), antibody–antigen (`1VFB`), and protein–protein (`1BRS`) — including automatic trimming of symmetric biological-unit copies.
- **30 Verified Styles × 15 Curated Palettes**: From *Nature Crisp*, *Baker Cutout*, *ChimeraX Soft*, *Goodsell Toon*, *Cell Cylindrical*, *MolScript Fancy*, *Wireframe Mesh*, *Dot Cloud*, and *ACS Ball & Stick* to *YRB Interface*, *Eisenberg Hydrophobicity*, *APBS/Coulomb ESP*, *AlphaFold pLDDT*, *B-factor Putty*, *Cavity Shell*, *Nat. Biotechnol. Epitope*, *Okabe-Ito Colorblind-Safe*, *Dark Cover Glow*, and *Cyanotype Blueprint*.
- **Interactive Multi-Panel Live Previewer**: **12 real pre-rendered multi-panel figures** (4 complex types × 3 layouts) plus instant live layout mockup switching inside `docs/index.html` whenever you pick any of the 30 styles and toggle `single` / `global_inset` / `triad_openbook` / `quad_full`.
- **Zero-Overlap Outer Callout Residue Labels (`smart_labels.py`)**: Exact PyMOL `get_view()` 3D→2D projection (verified ≤ 1.5 px error in both orthoscopic and perspective modes), silhouette-aware left/right outer placement, non-crossing 2× supersampled elbow leaders, and smart multi-panel placement (labels only on close-up panels by default). Editable native PyMOL labels remain preserved inside `.pse`.
- **Full Color & Label Customization (v2.0)**: Freely override receptor, partner/peptide, ligand, hotspot, CDR, and epitope colors via `--receptor-color / --partner-color / --ligand-color` (or live HTML5 color pickers in the gallery). Choose between **outer elbow callouts (`callout_outer`)**, **inline collision-avoiding capsules (`capsule_inline`)**, **pure bare text avoiding structures (`plain_text` — no box, border, or leader)**, native PyMOL labels, or none — with custom text, pill fill, border, leader color, font scale, and label format (`Leu54` / `Leu54(A)` / `L54`).
- **2D Interaction Diagram Module (5 Academic Modes · 8 Matching Themes · Dual SVG + PNG)**: Uses built-in **RDKit** 2D depiction (`MolDraw2DCairo` / `MolDraw2DSVG`) for textbook-grade **Maestro pocket ribbon** & classic **LigPlot+** small-molecule diagrams and **DimPlot-style chemical residue interfaces (`chem_res`)** for peptides; plus zero-dependency **Contact Map heatmaps** (with marginal Hotspot bars) and **Circular Chord diagrams** for antibodies and PPIs — with one-click **`dual_3d_2d`** and **`triad_3d_2d`** composite layouts (`--mode-2d auto|maestro|ligplot|chem_res|contact_map|chord`).
- **Automated Multi-Panel Composition**: Built-in Pillow layouts for `single`, `global_inset` (2-panel), `triad_openbook` (3-panel), `quad_full` (4-panel), `dual_3d_2d`, and `triad_3d_2d` with dashed zoom boxes, crisp panel tags (`a`–`d`), and color legends.
- **Full Reproducibility**: Every run outputs **high-DPI PNG + composed figure + editable `.pse` session + reproducible `.pml` script + `metadata.json`** — plus optional **`.contacts.tsv`** and zero-CDN **interactive HTML report (`--report-html`)** with a live `2.5–4.5 Å` distance slider and bidirectional SVG↔table hover highlighting.
- **Extended Interactions & Analysis Suites (v2.2–v2.3)**: Geometric rule-based detection (no PLIP/MDAnalysis required) for **H-bonds, salt bridges, π–π stacking, hydrophobic contacts, halogen bonds, cation–π, metal coordination, and water bridges** — with full **Input Contract** (`config/render_spec.example.json`), custom **`--key-residues` / `--exclude-residues` / per-interaction distance cutoffs**, pluggable **`--interaction-backend auto|builtin|plip|custom_json`**, custom **`--custom-pml` / `--custom-py` hooks**, and two-stage read-only dependency checker **`scripts/check_deps.py`** (`--stage core` first; `--stage plip` lazily only when key residues are not provided; optional isolated conda install only with `--yes`). Includes standalone CLIs for **mutation comparison**, **multi-pose overlay & RMSD**, **multi-frame contact persistence heatmaps**, **batch comparison grids**, CI validation, and `.skill` release packaging.

![Automated Multi-Panel Composition Demos](docs/hero_multipanel.png)

---

## End-to-End Workflow

```mermaid
flowchart TD
    S0["Stage 0: check_deps.py --stage core"] --> C0{"Core deps ready?"}
    C0 -- No --> I0["Confirm & create isolated pymol_studio env"]
    C0 -- Yes --> S1["Stage 1: Style & Input Contract (qa_flow.md)"]
    I0 --> S1

    S1 --> C1{"Key residues or contacts provided?"}
    C1 -- Yes --> S2["Stage 2: Structure Load & Auto-Detect"]
    C1 -- No --> P0["Lazy check: --stage plip"]
    P0 -- Found --> S2
    P0 -- Missing --> P1["Choice: built-in rules or isolated plip env"]
    P1 --> S2

    S2 --> S3["Stage 3: Unified Interactions (8 Types)"]
    S3 --> S4["Stage 4: RDKit 2D Diagram & HTML Report"]
    S3 --> S5["Stage 5: PyMOL 3D Ray-Trace & User Hooks"]
    S4 --> S6["Stage 6: Zero-Overlap Labels & Composition"]
    S5 --> S6
    S6 --> S7["Stage 7: PNG / SVG / .pse / .pml / metadata.json"]
```

| Stage | Scripts | Responsibility & Options |
|---|---|---|
| **0. Two-Stage Dep Check** | `scripts/check_deps.py`, `find_pymol.py` | Always run `--stage core` (`PyMOL / NumPy / Pillow / RDKit`); run `--stage plip` only when `--key-residues` and `--interactions-file` are omitted |
| **1. Style & Contract** | `docs/index.html`, `references/qa_flow.md` | Pick a style & copy prompt, or supply `--config render_spec.json` (template: `config/render_spec.example.json`; CLI overrides JSON) |
| **2. Structure Detection** | `render_complex.py`, `complex_detect.py` | Headless `pymol2` loads `.pdb/.cif` and classifies `peptide / ligand / antibody / ppi` (manual roles & `--keep-all-chains` supported) |
| **3. Interactions** | `interaction_backends.py`, `interactions.py` | `auto / builtin / plip / custom_json` computes 8 interaction types once (H-bond, salt bridge, hydrophobic, π–π, halogen, cation–π, metal, water bridge) for 3D, 2D, TSV & HTML |
| **4. 2D Map & Report** | `diagram_2d.py`, `export_report.py` | RDKit `maestro / ligplot / chem_res` or `contact_map / chord` (`.png + .svg`), optional `.contacts.tsv` & offline interactive `_report.html` |
| **5. 3D Panel Rendering** | `style_engine.py`, `electrostatic.py` | Applies style, palette, custom role colors & smart camera; runs optional `--custom-pml / --custom-py` hooks before `cmd.ray()` |
| **6. Labels & Layout** | `smart_labels.py`, `compose_figure.py` | Exact 3D→2D projection (`callout_outer / capsule_inline / plain_text / native`) and journal-sized `single / global_inset / triad_openbook / quad_full / dual_3d_2d / triad_3d_2d` composition |
| **7. Outputs & Caveats** | `render_complex.py` | Writes final PNG, panel PNGs, editable `.pse` (with draggable labels), relative-path `.pml`, and `metadata.json` disclosing backend, cutoffs & any fallbacks |

> **Standalone analysis utilities**: Mutation & multi-pose overlay (`scripts/analysis_views.py`) · Multi-frame trajectory contact heatmap (`scripts/trajectory_contacts.py`) · Batch pose comparison grid (`scripts/batch_render.py`).

---

## Quick Start

### 1. As an AI Agent Skill (Antigravity / Claude Code / Codex)

Clone or copy this folder into your agent's skills directory:

- **Antigravity**: `~/.gemini/config/skills/pymol-complex-studio` (or `<workspace>/.agents/skills/pymol-complex-studio`)
- **Claude Code**: `~/.claude/skills/pymol-complex-studio`
- **OpenAI Codex**: `~/.codex/skills/pymol-complex-studio`

Then open `docs/index.html` in a browser, choose a style, click **Copy Agent Prompt**, and paste it along with your PDB/mmCIF path.

### 2. Direct CLI Usage (No Agent Needed)

```bash
# Auto-detect your local PyMOL Python (supports PATH, Conda, Windows/macOS/Linux, or $PYMOL_PYTHON)
PYMOL_PY=$(python scripts/find_pymol.py)

# Render a 2-panel J. Med. Chem. pocket figure with callout labels
"$PYMOL_PY" scripts/render_complex.py \
  --input assets/sample_pdbs/1T46.pdb \
  --style jmc_medchem_pocket \
  --layout global_inset \
  --type ligand \
  --label-mode callout_outer \
  --dpi 300 \
  --outdir ./pymol_output
```

On Windows PowerShell:

```powershell
$pymolPy = python scripts/find_pymol.py
& $pymolPy scripts/render_complex.py --input assets/sample_pdbs/1YCR.pdb --style baker_rfd --layout triad_openbook --dpi 300 --outdir ./pymol_output
```

### 3. Rebuild Gallery & Interactive Showcase

```bash
"$PYMOL_PY" scripts/build_gallery.py
python scripts/build_showcase.py
```

---

## Style Catalog (30 Core Presets)

| # | Style ID | Name | Group | Best For |
|---|---|---|---|---|
| 1 | `nature_crisp` | Nature Crisp | Lighting/Material | General manuscript figures |
| 2 | `baker_rfd` | Baker Cutout | Lighting/Material | Designed peptides, PPI, hotspots |
| 3 | `chimerax_soft` | ChimeraX Soft | Lighting/Material | Deep crevices & large complexes |
| 4 | `goodsell` | Goodsell Toon | Lighting/Material | Reviews, outreach, TOC graphics |
| 5 | `cell_cylindrical` | Cell Cylindrical | Geometry | Helix-rich receptors & complexes |
| 6 | `alabaster_porcelain` | Alabaster Focus | Lighting/Material | Single-site / mutation spotlight |
| 7 | `frosted_glass` | Frosted Glass | Lighting/Material | Buried pockets & internal folds |
| 8 | `dark_cover_glow` | Dark Cover Glow | Cover/Ink | Covers, posters, slide openers |
| 9 | `glossy_studio` | Glossy Studio | Lighting/Material | Talks, graphical abstracts |
| 10 | `jmc_medchem_pocket` | JMC MedChem | Specialty | Ligand docking & SAR figures |
| 11 | `yrb_interface` | YRB Interface | Surface/Data | PPI / antibody / peptide interfaces |
| 12 | `apbs_electrostatic` | APBS Electrostatic | Surface/Data | Charge complementarity* |
| 13 | `alphafold_plddt` | AlphaFold pLDDT | Surface/Data | Predicted model confidence† |
| 14 | `spotlight_cutaway` | Spotlight Cutaway | Specialty | Deep cavities & channels |
| 15 | `ink_blueprint` | Ink Blueprint | Cover/Ink | Monochrome line drawing |
| 16 | `molscript_fancy` | MolScript Fancy | Geometry | Classic dumbbell ribbons |
| 17 | `minimal_tube` | Minimal Tube | Geometry | Large multimeric topology |
| 18 | `licorice_dense` | Licorice Pocket | Geometry | Tight pocket steric packing |
| 19 | `ball_and_stick_acs` | ACS Ball & Stick | Geometry | Small-molecule heteroatoms & chirality |
| 20 | `qutemol_cavity` | QuteMol Deep AO | Lighting/Material | Strong AO crevice sculpting |
| 21 | `wireframe_mesh` | Wireframe Mesh | Geometry | Engineering wireframe envelope |
| 22 | `dot_envelope` | Dot Cloud Shell | Geometry | Unobstructed dot-cloud contour |
| 23 | `pastel_ceramic` | Pastel Ceramic | Lighting/Material | Soft satin macaron ceramics |
| 24 | `eisenberg_hydrophobicity` | Hydrophobicity Map | Surface/Data | Eisenberg (1984) surface polarity |
| 25 | `bfactor_putty` | B-factor Putty | Surface/Data | Dual width+color flexibility |
| 26 | `rainbow_pastel` | Pastel Topology | Surface/Data | Desaturated N→C chain gradient |
| 27 | `pocket_cavity_shell` | Cavity Shell | Surface/Data | Inner binding cavity highlight |
| 28 | `nat_biotech_cdr` | Immuno Epitope | Specialty | Antibody CDRs & antigen epitope |
| 29 | `okabe_colorblind` | Colorblind-Safe | Specialty | Okabe-Ito accessible manuscripts |
| 30 | `blueprint_cyanotype` | Cyanotype Blueprint | Cover/Ink | Prussian-blue white-line poster |

*\*Honest Fallback Note*: When local `apbs` cannot run (e.g., missing Windows `MSVCR120.dll`), `electrostatic.py` automatically falls back to a smooth AMBER PQR Coulombic potential OpenDX grid and explicitly marks `coulomb_pqr_fallback` in `metadata.json` and the figure legend bar.  
*†* For crystallographic PDBs whose B-factor column is not pLDDT, `plddt_is_true` is recorded as `false` and a continuous B-factor gradient is applied.

---

## Credits & License

- Sample structures in `assets/sample_pdbs/` are public entries from the **RCSB Protein Data Bank**: `1YCR`, `1T46`, `1VFB`, `1BRS`.
- YRB coloring follows **Hagemans et al. (2015)**, *Frontiers in Molecular Biosciences* 2:56.
- Licensed under the [MIT License](LICENSE).
