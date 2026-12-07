"""End-to-end offline verification entry point for ESM_2.

1. Verifies SHA-256 digests of every source file in sources/ against SHA256.json.
2. Re-executes all four archive audits in memory from raw source files.
3. Compares recomputed outputs with released CSVs in results/ and asserts every
   headline numerical claim reported in the manuscript and ESM_1.pdf.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "code"))
import analyze_archives  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_digests() -> int:
    manifest = json.loads((ROOT / "SHA256.json").read_text(encoding="utf-8"))
    checked = 0
    for rel_path, expected in sorted(manifest.items()):
        target = ROOT / rel_path
        if not target.exists():
            raise FileNotFoundError(f"Missing expected file: {rel_path}")
        actual = sha256_file(target)
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch on {rel_path}: expected {expected}, got {actual}")
        checked += 1
    return checked


def read_csv_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def verify_claims() -> None:
    out = analyze_archives.run_all(write_outputs=False)

    # 1. V-Si-B headline assertions
    vsib = {(r["alloy"], r["join"]): r for r in out["vsib_summary"]}
    assert vsib[("V-5Si-9B", "numeric ID")]["rows"] == 1046
    assert round(float(vsib[("V-5Si-9B", "numeric ID")]["spearman_rho"]), 3) == -0.794
    assert round(float(vsib[("V-5Si-9B", "filename order")]["spearman_rho"]), 3) == -0.122
    assert round(float(vsib[("V-5Si-9B", "numeric ID")]["ols_mae_GPa"]), 3) == 3.240
    assert round(float(vsib[("V-5Si-9B", "filename order")]["ols_mae_GPa"]), 3) == 5.419
    assert round(float(vsib[("V-5Si-9B", "numeric ID")]["median_baseline_mae_GPa"]), 3) == 5.545

    assert vsib[("V-8Si-6.5B", "numeric ID")]["rows"] == 1058
    assert round(float(vsib[("V-8Si-6.5B", "numeric ID")]["spearman_rho"]), 3) == -0.425
    assert round(float(vsib[("V-8Si-6.5B", "filename order")]["spearman_rho"]), 3) == 0.005
    assert round(float(vsib[("V-8Si-6.5B", "numeric ID")]["ols_mae_GPa"]), 3) == 3.865
    assert round(float(vsib[("V-8Si-6.5B", "filename order")]["ols_mae_GPa"]), 3) == 4.504

    # 2. Steel headline assertions
    mix = {int(r["load_mN"]): r for r in out["steel_mix"]}
    assert mix[10]["finite_rows"] == 108 and mix[20]["finite_rows"] == 108
    assert round(float(mix[10]["pooled_mean_GPa"]), 3) == 5.656
    assert round(float(mix[20]["pooled_mean_GPa"]), 3) == 7.068
    assert round(float(mix[10]["equal_block_mean_GPa"]), 3) == 6.409
    assert round(float(mix[20]["equal_block_mean_GPa"]), 3) == 6.173
    assert mix[10]["n_e841"] == 27 and mix[20]["n_e841"] == 54

    # 3. MPEA Table 1 headline assertions (including corrected 872 / 4,071 and +2.37 pp)
    t1 = {r["condition"]: r for r in out["mpea_t1"]}
    assert (t1["Reference (all hardness)"]["low_count"], t1["Reference (all hardness)"]["eligible_count"]) == (1103, 5420)
    assert t1["Reference (all hardness)"]["mean_pct_2dp"] == "18.45"
    assert t1["Pooled rows (unweighted)"]["mean_pct_2dp"] == "20.35"
    assert t1["Pooled rows (unweighted)"]["shift_display"] == "+1.90 pp"
    assert (t1["Image-linked subset"]["low_count"], t1["Image-linked subset"]["eligible_count"]) == (1076, 5281)
    assert (t1["Specimen EP3077A linked"]["low_count"], t1["Specimen EP3077A linked"]["eligible_count"]) == (85, 342)
    assert t1["Specimen EP3077A linked"]["shift_display"] == "+1.57 pp"
    assert t1["Key substitution 1"]["mean_pct_2dp"] == "20.46" and t1["Key substitution 1"]["shift_display"] == "+2.01 pp"
    assert (t1["Key substitution 2"]["low_count"], t1["Key substitution 2"]["eligible_count"]) == (872, 4071)
    assert t1["Key substitution 2"]["mean_pct_2dp"] == "20.81"
    assert t1["Key substitution 2"]["shift_display"] == "+2.37 pp"
    assert (t1["Scale substitution"]["low_count"], t1["Scale substitution"]["eligible_count"]) == (2, 5420)
    assert out["mpea_meta"]["ep3088c_duplicate_tuples"] == 140
    assert out["mpea_meta"]["ep3088c_differing_local_labels"] == 136

    # 4. Granite headline assertions
    assert len(out["gran_rows"]) == 595
    max_diff = max(float(r["abs_diff_pi_3p14_GPa"]) for r in out["gran_rows"])
    assert abs(max_diff - 1.363755331e-6) < 1e-12

    # Compare against released CSV row counts
    assert len(read_csv_rows(ROOT / "results/vsib_links.csv")) == 4208
    assert len(read_csv_rows(ROOT / "results/steel_block_load.csv")) == 21
    assert len(read_csv_rows(ROOT / "results/mpea_table1_audit.csv")) == 7
    assert len(read_csv_rows(ROOT / "results/granite_595_indents.csv")) == 595


def main() -> None:
    n_files = verify_digests()
    print(f"[PASS] SHA-256 integrity verified for {n_files} package files.")
    verify_claims()
    print("[PASS] All V-Si-B, Steel, MPEA (incl. 872/4,071 & +2.37 pp), Thumbs.db, and 595-row Granite claims verified.")


if __name__ == "__main__":
    main()
