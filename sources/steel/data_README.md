# Data

One row per indentation.

| File | Content |
|---|---|
| `training/data_ISE_n.csv` | training data: steels e212, e426, e841 |
| `validation/<material>_results_n.csv` | all indentations of e212, e426, e841, the fourth steel (`steel_spec`) and fused silica (`glass`) |

## Columns

| Column | Meaning |
|---|---|
| `N` | record number (training file) |
| `Material`, `Subfolder`, `Test` | indentation identifier |
| `Class` | material |
| `Target_Load` | nominal maximum load (mN) |
| `Pmax_mN` | maximum load (mN) |
| `h_max` | maximum depth (nm) |
| `Stiffness_mN_nm` | unloading stiffness S (mN/nm) |
| `H_GPa` | Oliver–Pharr hardness (GPa) |
| `Er_GPa` | reduced modulus (GPa) |
| `E_GPa` | Young's modulus, ν = 0.3 (GPa); not used |
| `hc_nm` | contact depth (nm) |
| `Ac_um2` | contact area (µm²) |
| `Fit_A`, `Fit_hf_nm`, `Fit_m`, `Fit_R_Squared` | unloading fit P = A (h − h_f)^m (SI units) and its R² |
| `Epsilon` | geometry factor ε |
| `Fit_hf/hmax`, `hc / hmax`, `H_GPa / Er_GPa`, `Pmax_mN/(Stiffness_mN_nm**2)` | ratios (P/S² in nm²/mN) |
| `W_tot_pJ`, `W_el_pJ`, `W_p_pJ` | total, elastic and plastic work (pJ) |
| `Plasticity_Index` | W_p / W_tot |
| `Fit_n_load` | loading exponent n |
| `Perfect_H_GPa` | target: 350 mN reference hardness of the steel (GPa) |
| `File_Path` | raw-curve file name (identifier only) |

Records with non-finite `H_GPa` or `hc_nm` are not used.
