# Source-Level Verification of Record Linkage, Specimen Weighting, and Contact-Mechanics Metadata in Archived Nanoindentation Data

Supplementary data and code for a Brief Communication prepared for *Integrating Materials and Manufacturing Innovation*.

This archive contains the inputs, numerical tables and plotting code for the four analyses. [Release v1.0.0](https://github.com/YiMoHuiYou/nanoindentation-source-verification/releases/tag/v1.0.0) provides the supplementary methods and tables (ESM_1.pdf) and the self-contained data and code archive (ESM_2_Supplementary_data_and_code.zip). The files below reproduce the manuscript results and figures.

## Reproduce the results and figures

```bash
pip install -r requirements.txt
python -B verify.py
python -B code/figures.py
```

- `python -B verify.py` checks the SHA-256 digests of the files listed in the package manifest (`SHA256.json`), recomputes all four repository audits from scratch (`code/analyze_archives.py`), checks the displayed headline statistics and selected output row counts.
- `python -B code/figures.py` regenerates `Fig1`, `Fig2`, `Fig3`, and `FigS1` in PDF and 600-dpi PNG/TIFF, with vector EPS for the three main figures inside `artwork/`.

## Files for each analysis

| Manuscript / ESM_1 item | Source inputs (`sources/`) | Verification / output tables (`results/`) |
|---|---|---|
| §2.2, §3.1, Fig. 1, Table S-III (V–Si–B record linkage & 5-fold CV) | `sources/vsib/hardness.xlsx`, `binary_sections.zip`, `ternary_sections.zip`, `model training.py` | `results/vsib_links.csv`, `results/vsib_comparison.csv` |
| §2.3, §3.2, Fig. 2, Table S-IV (Steel reference blocks load conditioning) | `sources/steel/data_ISE_n.csv` | `results/steel_block_load.csv` (21 cells), `results/steel_load_mixtures.csv` (7 loads) |
| §2.4, §3.3, Fig. 3, Table 1, Tables S-II & S-V (MPEA specimen weighting, pre-image eligibility, key & scale substitutions, EP3088C duplicate tuples) | `sources/mpea/NanoIndent Results.csv`, `catalogue_stage_crosswalk.csv`, `mpea_sites.csv`, `thumbs_cache/EP3077A_2_600X_Thumbs.db` | `results/mpea_specimens.csv`, `results/mpea_table1_audit.csv`, `results/mpea_ep3088c_duplicates.csv`, `results/audit_summary.json` |
| §3.3, Section S4, Fig. S-1 (Cached `256 × 182` BSE previews from `Thumbs.db`) | `sources/mpea/thumbs_cache/EP3077A_2_600X_Thumbs.db` (MD5 `4157214fc68e5aaf962c365b56522669`) | `artwork/FigS1.pdf`, `artwork/FigS1.png`, `results/audit_summary.json` |
| §2.5, §3.4, Eq. (1), Section S5, Table S-VI (Granite Oliver–Pharr modulus reconstruction across 595 indents) | `sources/granite/Berkovich_*.xlsx`, `Cube corner_*.xlsx` (6 workbooks) | `results/granite_workbooks.csv`, `results/granite_595_indents.csv` |

## Data sources and licenses

All four upstream public datasets are redistributed or excerpted strictly under their Creative Commons Attribution 4.0 International (`CC BY 4.0`) terms (with accompanying MIT software license notice preserved for the steel repository). Full bibliographic citations and DataCite license records are documented in `source_attribution.md`.
