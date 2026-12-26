---
name: pymol-complex-studio
description: Publication-ready PyMOL beautification and multi-panel figure toolkit covering protein-peptide, protein-ligand docking, antibody-antigen, and protein-protein complexes. Includes 15 locally verified styles, 12 curated palettes, an interactive bilingual style gallery, zero-overlap outer callout residue labels, automated multi-panel composition (Global+Inset / Open-book / Quad Full), and editable .pse + reproducible .pml exports.
---

# pymol-complex-studio

## When to Use
- Polishing molecular docking results or macromolecular complexes (**peptide / small-molecule ligand / antibody-antigen / protein-protein**).
- Letting the user preview and pick from curated top-journal visual styles before rendering.
- Producing **high-DPI PNG + auto-composed multi-panel main figures + editable `.pse` + reproducible `.pml`**.

## Cross-Platform PyMOL Discovery
Do not hardcode a machine-specific path. Locate the best local PyMOL Python interpreter first:

```bash
python "<SKILL_DIR>/scripts/find_pymol.py"
```

Set `PYMOL_PYTHON` to override automatic discovery (e.g., Windows/macOS/Linux Conda environments). The script prefers an environment equipped with `pymol2`, `Pillow`, `NumPy`, and `pdb2pqr`.

## Workflow

1. **Interactive Style Selection (Q&A)**
   - If the user has **not** picked a style yet, direct them to open `<SKILL_DIR>/docs/index.html` (or `<SKILL_DIR>/assets/panel.html`) in a browser to compare all 15 verified styles and copy a customized prompt. Then confirm in one concise turn per [qa_flow.md](references/qa_flow.md): input PDB/mmCIF & chain roles, style ID, palette/overlays, and layout/DPI.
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
