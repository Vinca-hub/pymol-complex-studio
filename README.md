# pymol-complex-studio

> **Publication-ready PyMOL beautification & multi-panel figure toolkit** for AI coding agents and command-line structural biologists. Covers **protein–peptide**, **small-molecule docking**, **antibody–antigen**, and **protein–protein** complexes with **15 verified top-journal styles**, **12 curated palettes**, **zero-overlap outer callout labels**, and full **PNG + `.pse` + `.pml`** exports.

**English** · [简体中文](README_CN.md)

[![PyMOL](https://img.shields.io/badge/PyMOL-2.5%2B%20%2F%203.x-0b6bcb)](https://pymol.org/)
[![Styles](https://img.shields.io/badge/Verified%20Styles-15%20×%204%20Complexes-137333)](docs/index.html)
[![License: MIT](https://img.shields.io/badge/License-MIT-slate.svg)](LICENSE)

👉 **[Live Interactive Bilingual Style Gallery](https://vinca-hub.github.io/pymol-complex-studio/)** · ([Local file: `docs/index.html`](docs/index.html))

![15 Publication-Ready PyMOL Styles](docs/hero_grid.png)

---

## Key Features

- **4 Complex Types Auto-Detected**: Protein–peptide (`1YCR`), small-molecule docking (`1T46`), antibody–antigen (`1VFB`), and protein–protein (`1BRS`) — including automatic trimming of symmetric biological-unit copies.
- **15 Verified Styles × 12 Curated Palettes**: From *Nature Crisp*, *Baker Lab Cutout*, *ChimeraX Soft AO*, *David Goodsell Toon*, *Cell Cylindrical*, and *JMC MedChem Pocket* to *YRB Interface*, *Electrostatic Surface*, *AlphaFold pLDDT*, *Spotlight Cutaway*, *Dark Cover Glow*, and *Ink Blueprint*.
- **Zero-Overlap Outer Callout Residue Labels (`smart_labels.py`)**: Exact PyMOL `get_view()` 3D→2D projection (verified ≤ 1.5 px error in both orthoscopic and perspective modes), silhouette-aware left/right outer placement, non-crossing 2× supersampled elbow leaders, and smart multi-panel placement (labels only on close-up panels by default). Editable native PyMOL labels remain preserved inside `.pse`.
- **Automated Multi-Panel Composition**: Built-in Pillow layouts for `single`, `global_inset` (2-panel), `triad_openbook` (3-panel), and `quad_full` (4-panel) with dashed zoom boxes, crisp panel tags (`a`–`d`), and color legends.
- **Full Reproducibility**: Every run outputs **high-DPI PNG + composed figure + editable `.pse` session + reproducible `.pml` script + `metadata.json`**.

![Automated Multi-Panel Composition Demos](docs/hero_multipanel.png)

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

## Style Catalog (15 Core Presets)

| # | Style ID | Name | Reference Aesthetic | Best For |
|---|---|---|---|---|
| 1 | `nature_crisp` | Nature Crisp | Nature / Science / NSMB | General manuscript main figures |
| 2 | `baker_rfd` | Baker Cutout | Baker Lab / IPD / RFdiffusion | Designed peptides, PPI, hotspots |
| 3 | `chimerax_soft` | ChimeraX Soft | UCSF ChimeraX / Cryo-EM | Deep crevices & large complexes |
| 4 | `goodsell` | Goodsell Toon | David Goodsell · Molecule of the Month | Reviews, outreach, TOC graphics |
| 5 | `cell_cylindrical` | Cell Cylindrical | Cell / Molecular Cell | Helix-rich receptors & complexes |
| 6 | `alabaster_porcelain` | Alabaster Focus | Minimalist Nature / Cell reviews | Single-site / mutation spotlight |
| 7 | `frosted_glass` | Frosted Glass | Two-sided envelope rendering | Buried pockets & internal folds |
| 8 | `dark_cover_glow` | Dark Cover Glow | Nature / Cell cover posters | Covers, posters, slide openers |
| 9 | `glossy_studio` | Glossy Studio | TOC / presentation 3D | Talks, graphical abstracts |
| 10 | `jmc_medchem_pocket` | JMC MedChem | J. Med. Chem. / ACS | Ligand docking & SAR figures |
| 11 | `yrb_interface` | YRB Interface | Hagemans et al. (2015) | PPI / antibody / peptide interfaces |
| 12 | `apbs_electrostatic` | APBS Electrostatic | Nature / Cell ESP standard | Charge complementarity* |
| 13 | `alphafold_plddt` | AlphaFold pLDDT | AFDB / ColabFold / AF3 | Predicted model confidence† |
| 14 | `spotlight_cutaway` | Spotlight Cutaway | Pocket cross-section slab | Deep cavities & channels |
| 15 | `ink_blueprint` | Ink Blueprint | Monochrome line drawing | Schematics, patents, tracing |

*\*Honest Fallback Note*: When local `apbs` cannot run (e.g., missing Windows `MSVCR120.dll`), `electrostatic.py` automatically falls back to a smooth AMBER PQR Coulombic potential OpenDX grid and explicitly marks `coulomb_pqr_fallback` in `metadata.json` and the figure legend bar.  
*†* For crystallographic PDBs whose B-factor column is not pLDDT, `plddt_is_true` is recorded as `false` and a continuous B-factor gradient is applied.

---

## Credits & License

- Sample structures in `assets/sample_pdbs/` are public entries from the **RCSB Protein Data Bank**: `1YCR`, `1T46`, `1VFB`, `1BRS`.
- YRB coloring follows **Hagemans et al. (2015)**, *Frontiers in Molecular Biosciences* 2:56.
- Licensed under the [MIT License](LICENSE).
