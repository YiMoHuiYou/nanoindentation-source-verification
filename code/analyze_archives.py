"""Deterministic offline audit of four public nanoindentation archives.

Recomputes every table, correlation, prediction error, aggregation contrast,
field-substitution shift, thumbnail verification, and Oliver-Pharr identity
reported in the main manuscript and Electronic Supplementary Material (ESM_1).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import struct
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import mean

import numpy as np
from openpyxl import load_workbook
from PIL import Image
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
RESULTS = ROOT / "results"

HOLDOUT_SPECIMENS = [
    "EP3076D", "EP3077A", "EP3077B", "EP3077C", "EP3080A",
    "EP3086C", "EP3086D", "EP3087A", "EP3088A", "EP3088B",
    "EP3088C", "EP3088D", "EP3089B",
]
DEV_SPECIMENS = ["EP3076C", "EP3077D", "EP3087B", "EP3089A"]


def nfmt(x: float, digits: int = 8) -> str:
    return f"{x:.{digits}f}"


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def spearman_corr(x: np.ndarray, y: np.ndarray) -> float:
    return float(np.corrcoef(rankdata(x), rankdata(y))[0, 1])


# ---------------------------------------------------------------------------
# 1. V-Si-B alloys: numeric indent ID vs. lexicographical filename sort
# ---------------------------------------------------------------------------
def audit_vsib() -> tuple[list[dict], list[dict]]:
    wb = load_workbook(SOURCES / "vsib/hardness.xlsx", read_only=True, data_only=True)
    cases = [
        ("V-5Si-9B", "V-5Si-9B two phase", SOURCES / "vsib/binary_sections.zip"),
        ("V-8Si-6.5B", "V-8Si-6.5B three phase", SOURCES / "vsib/ternary_sections.zip"),
    ]
    links: list[dict] = []
    summaries: list[dict] = []

    for alloy, sheet_name, zip_path in cases:
        page = iter(wb[sheet_name].values)
        header = next(page)
        assert header == ("Index", "hardness (Gpa)"), f"Unexpected header: {header}"
        rows = list(page)
        ids = np.array([int(r[0]) for r in rows], dtype=int)
        hardness = np.array([float(r[1]) for r in rows], dtype=float)

        images: dict[int, tuple[str, float, str]] = {}
        crop_dims = set()
        with zipfile.ZipFile(zip_path) as zf:
            for member in zf.namelist():
                m = re.fullmatch(r"(?:binary|ternary)_sections/indent(\d+)\.tif", member)
                if not m:
                    continue
                key = int(m.group(1))
                with Image.open(io.BytesIO(zf.read(member))) as img:
                    crop_dims.add(img.size)
                    arr = np.asarray(img.convert("L"))
                assert key not in images
                digest = hashlib.sha256(arr.tobytes()).hexdigest()
                images[key] = (Path(member).name, float(arr.mean()), digest)

        assert len(set(ids)) == len(ids) and set(ids) == set(images)
        assert np.all(np.isfinite(hardness)) and np.all(hardness > 0)
        assert len(crop_dims) == 1
        w, h_px = next(iter(crop_dims))

        lexical_ids = np.array(sorted(images, key=lambda i: images[i][0]), dtype=int)
        assignments = [("numeric ID", ids), ("filename order", lexical_ids)]
        fingerprints = [np.array([images[i][2] for i in used]) for _, used in assignments]
        distinct_arrays = len({v[2] for v in images.values()})

        for join_label, used_ids in assignments:
            intensity = np.array([images[i][1] for i in used_ids], dtype=float)
            preds = np.zeros_like(hardness)
            bases = np.zeros_like(hardness)
            fold_train_counts = []

            for test_ids in np.array_split(np.sort(ids), 5):
                test_mask = np.isin(ids, test_ids)
                train_mask = ~test_mask
                for fp in fingerprints:
                    train_mask &= ~np.isin(fp, fp[test_mask])
                assert train_mask.any()
                fold_train_counts.append(int(train_mask.sum()))
                design = np.column_stack((np.ones(len(ids)), intensity))
                coef = np.linalg.lstsq(design[train_mask], hardness[train_mask], rcond=None)[0]
                preds[test_mask] = design[test_mask] @ coef
                bases[test_mask] = float(np.median(hardness[train_mask]))

            abs_err = np.abs(preds - hardness)
            base_err = np.abs(bases - hardness)
            for row_id, img_id, hv, xm, err, berr in zip(
                ids, used_ids, hardness, intensity, abs_err, base_err
            ):
                links.append({
                    "alloy": alloy,
                    "join": join_label,
                    "workbook_id": int(row_id),
                    "image_id": int(img_id),
                    "filename": images[int(img_id)][0],
                    "gray_mean": nfmt(xm),
                    "hardness_GPa": nfmt(hv),
                    "abs_error_GPa": nfmt(err),
                    "baseline_abs_error_GPa": nfmt(berr),
                })

            summaries.append({
                "alloy": alloy,
                "crop_pixels": f"{w}x{h_px}",
                "join": join_label,
                "rows": len(ids),
                "matching_IDs": int(np.sum(ids == used_ids)),
                "distinct_pixel_arrays": distinct_arrays,
                "min_fold_train_rows": min(fold_train_counts),
                "max_fold_train_rows": max(fold_train_counts),
                "spearman_rho": nfmt(spearman_corr(intensity, hardness)),
                "ols_mae_GPa": nfmt(float(np.mean(abs_err))),
                "median_baseline_mae_GPa": nfmt(float(np.mean(base_err))),
            })

    return links, summaries


# ---------------------------------------------------------------------------
# 2. Steel reference blocks: block x load conditioning
# ---------------------------------------------------------------------------
def audit_steel() -> tuple[list[dict], list[dict], dict]:
    with (SOURCES / "steel/data_ISE_n.csv").open(encoding="utf-8-sig", newline="") as f:
        raw_rows = list(csv.DictReader(f))

    seen_paths = set()
    cells: dict[tuple[str, int], list[float]] = defaultdict(list)
    by_block: dict[str, list[float]] = defaultdict(list)

    for r in raw_rows:
        fp = r["File_Path"].strip()
        assert fp not in seen_paths, f"Duplicate File_Path: {fp}"
        seen_paths.add(fp)
        assert r["Material"].strip() == r["Class"].strip()
        block = r["Material"].strip().lower()
        load = int(float(r["Target_Load"]))
        raw_h = r["H_GPa"].strip()
        if raw_h and math.isfinite(val := float(raw_h)):
            cells[(block, load)].append(val)
            by_block[block].append(val)

    blocks = ["e212", "e426", "e841"]
    loads = sorted({ld for _, ld in cells})

    cell_rows: list[dict] = []
    for b in blocks:
        for ld in loads:
            arr = np.array(cells[(b, ld)], dtype=float)
            q1, med, q3 = np.quantile(arr, [0.25, 0.50, 0.75])
            cell_rows.append({
                "block": b,
                "load_mN": ld,
                "n": len(arr),
                "q1_GPa": nfmt(float(q1)),
                "median_GPa": nfmt(float(med)),
                "q3_GPa": nfmt(float(q3)),
                "mean_GPa": nfmt(float(arr.mean())),
            })

    mixture_rows: list[dict] = []
    for ld in loads:
        pooled_vals = np.concatenate([np.array(cells[(b, ld)]) for b in blocks])
        block_means = [float(np.mean(cells[(b, ld)])) for b in blocks]
        p_mean = float(np.mean(pooled_vals))
        eq_mean = float(np.mean(block_means))
        mixture_rows.append({
            "load_mN": ld,
            "finite_rows": len(pooled_vals),
            "n_e212": len(cells[("e212", ld)]),
            "n_e426": len(cells[("e426", ld)]),
            "n_e841": len(cells[("e841", ld)]),
            "pooled_mean_GPa": nfmt(p_mean),
            "equal_block_mean_GPa": nfmt(eq_mean),
            "pooled_minus_equal_GPa": nfmt(p_mean - eq_mean),
        })

    all_finite = [v for b in blocks for v in by_block[b]]
    overall = {
        "source_rows": len(raw_rows),
        "finite_rows": len(all_finite),
        "block_counts": {b.upper(): len(by_block[b]) for b in blocks},
        "pooled_mean_GPa": float(np.mean(all_finite)),
        "equal_block_mean_GPa": float(np.mean([np.mean(by_block[b]) for b in blocks])),
    }
    return cell_rows, mixture_rows, overall


# ---------------------------------------------------------------------------
# 3. MPEA archive: specimen weighting, pre-image eligibility, substitutions
# ---------------------------------------------------------------------------
def extract_thumbs_jpegs(db_path: Path) -> dict[str, Image.Image]:
    """Extract embedded 256x182 JPEG previews from a Windows Thumbs.db file."""
    previews: dict[str, Image.Image] = {}
    try:
        import olefile  # type: ignore
        with olefile.OleFileIO(db_path) as ole:
            for entry in ole.listdir():
                raw = ole.openstream(entry).read()
                idx = raw.find(b"\xff\xd8\xff")
                if idx >= 0:
                    with Image.open(io.BytesIO(raw[idx:])) as im:
                        if im.size == (256, 182):
                            previews[entry[-1]] = im.copy()
        return previews
    except ImportError:
        # Pure-Python fallback scan for SOI..EOI JPEG streams inside MS-CFB container
        blob = db_path.read_bytes()
        pos = 0
        k = 0
        while True:
            soi = blob.find(b"\xff\xd8\xff", pos)
            if soi < 0:
                break
            eoi = blob.find(b"\xff\xd9", soi + 3)
            if eoi < 0:
                break
            try:
                with Image.open(io.BytesIO(blob[soi : eoi + 2])) as im:
                    if im.size == (256, 182):
                        previews[f"jpeg_{k}"] = im.copy()
                        k += 1
            except Exception:
                pass
            pos = soi + 3
        return previews


def audit_mpea() -> tuple[list[dict], list[dict], list[dict], dict]:
    with (SOURCES / "mpea/NanoIndent Results.csv").open(encoding="utf-8-sig", newline="") as f:
        csv_rows = list(csv.reader(f))
    hdr0, hdr1 = csv_rows[0], csv_rows[1]
    data_rows = csv_rows[2:]
    assert len(data_rows) == 7385

    s_idx = 0   # Sample
    mag_idx = 1 # Magnification
    p1_idx = 2  # Phase 1 / Phase Name
    pn_idx = 87 # First local-area Phase Name (1-based column 88)
    pa_idx = 88 # First local-area Indent area% (1-based column 89)
    h_idx = 99  # Hardness (GPa)
    hv_idx = 100 # Hv
    er_idx = 101 # Modulus (GPa)
    pm_idx = 102 # Pmax (N)
    dp_idx = 103 # Reporting Depth (nm)

    assert hdr1[s_idx].strip() == "Sample"
    assert hdr0[p1_idx].strip() == "Phase 1" and hdr1[p1_idx].strip() == "Phase Name"
    assert hdr0[pn_idx].strip() == "" and hdr1[pn_idx].strip() == "Phase Name"
    assert hdr1[h_idx].strip() == "Hardness (GPa)"
    assert hdr1[hv_idx].strip() == "Hv"

    # Crosswalk for pre-image eligibility
    with (SOURCES / "mpea/catalogue_stage_crosswalk.csv").open(encoding="utf-8-sig", newline="") as f:
        crosswalk = list(csv.DictReader(f))
    pre_ok = {
        (r["specimen"], r["table_acquisition"]): r["release"] == "1"
        for r in crosswalk
        if r["stage"] == "pre" and r["table_acquisition"]
    }
    with (SOURCES / "mpea/mpea_sites.csv").open(encoding="utf-8-sig", newline="") as f:
        sites = list(csv.DictReader(f))

    # Screen raw CSV rows
    missing_nonfin = zeros = negs = 0
    eligible_by_spec: dict[str, list[list[str]]] = defaultdict(list)
    for row_num, r in enumerate(data_rows, start=3):
        raw_h = r[h_idx].strip()
        try:
            v = float(raw_h)
            if not math.isfinite(v):
                missing_nonfin += 1
                continue
        except ValueError:
            missing_nonfin += 1
            continue
        if v == 0.0:
            zeros += 1
            continue
        if v < 0.0:
            negs += 1
            continue
        eligible_by_spec[r[s_idx].strip()].append([str(row_num)] + r)

    assert (missing_nonfin, zeros, negs) == (26, 6, 1)
    dev_vals = np.array([
        float(rec[1 + h_idx].strip())
        for sp in DEV_SPECIMENS
        for rec in eligible_by_spec[sp]
    ])
    assert len(dev_vals) == 1932
    q20 = float(np.percentile(dev_vals, 20, method="linear"))
    assert abs(q20 - 3.7912) < 1e-9
    cutoff = Decimal("3.7912")

    # Pre-image linked specimen summary from mpea_sites.csv
    linked_by_spec: dict[str, list[bool]] = defaultdict(list)
    all_sites_by_spec: dict[str, list[bool]] = defaultdict(list)
    for r in sites:
        sp = r["specimen"]
        low = Decimal(r["hardness_GPa"]) < cutoff
        all_sites_by_spec[sp].append(low)
        if pre_ok.get((sp, r["acquisition"]), False):
            linked_by_spec[sp].append(low)

    specimen_rows: list[dict] = []
    for partition, sp_list in [("development", DEV_SPECIMENS), ("holdout", HOLDOUT_SPECIMENS)]:
        for sp in sp_list:
            recs = eligible_by_spec[sp]
            lows = [Decimal(rec[1 + h_idx].strip()) < cutoff for rec in recs]
            assert lows == all_sites_by_spec[sp]
            lnk = linked_by_spec[sp]
            specimen_rows.append({
                "partition": partition,
                "specimen": sp,
                "eligible_rows": len(lows),
                "low_rows": sum(lows),
                "low_fraction_pct": nfmt(100.0 * mean(lows), 6),
                "image_linked_rows": len(lnk),
                "image_linked_low_rows": sum(lnk),
                "image_linked_low_fraction_pct": nfmt(100.0 * mean(lnk), 6) if lnk else "",
            })

    # Holdout counterfactuals & Table 1
    holdout_recs = [rec for sp in HOLDOUT_SPECIMENS for rec in eligible_by_spec[sp]]
    assert len(holdout_recs) == 5420

    by_sample: dict[str, list[bool]] = defaultdict(list)
    by_phase1: dict[str, list[bool]] = defaultdict(list)
    by_phasename: dict[str, list[bool]] = defaultdict(list)
    pn_specimens: dict[str, set[str]] = defaultdict(set)
    hv_below = 0
    hv_true_low_retained = 0

    for rec in holdout_recs:
        sp = rec[1 + s_idx].strip()
        low = Decimal(rec[1 + h_idx].strip()) < cutoff
        by_sample[sp].append(low)
        by_phase1[rec[1 + p1_idx].strip()].append(low)
        pn = rec[1 + pn_idx].strip()
        if pn:
            by_phasename[pn].append(low)
            pn_specimens[pn].add(sp)
        if Decimal(rec[1 + hv_idx].strip()) < cutoff:
            hv_below += 1
            if low:
                hv_true_low_retained += 1

    ref_pct = 100.0 * mean(mean(v) for v in by_sample.values())
    total_low = sum(sum(v) for v in by_sample.values())
    pooled_pct = 100.0 * total_low / len(holdout_recs)
    img_pct = 100.0 * mean(mean(linked_by_spec[sp]) for sp in HOLDOUT_SPECIMENS)
    ep77_all_pct = 100.0 * mean(by_sample["EP3077A"])
    ep77_img_pct = 100.0 * mean(linked_by_spec["EP3077A"])
    p1_pct = 100.0 * mean(mean(v) for v in by_phase1.values())
    pn_pct = 100.0 * mean(mean(v) for v in by_phasename.values())
    pn_total = sum(len(v) for v in by_phasename.values())
    pn_low = sum(sum(v) for v in by_phasename.values())
    mixed_pn_rows = sum(len(by_phasename[k]) for k, sset in pn_specimens.items() if len(sset) > 1)
    hv_pct = 100.0 * hv_below / len(holdout_recs)

    table1_rows = [
        {
            "condition": "Reference (all hardness)",
            "scope": "13 specimens (Sample)",
            "source_status": "Reference baseline",
            "low_count": total_low,
            "eligible_count": len(holdout_recs),
            "mean_pct_exact": nfmt(ref_pct, 6),
            "mean_pct_2dp": f"{ref_pct:.2f}",
            "shift_exact": "0.000000",
            "shift_display": "—",
        },
        {
            "condition": "Pooled rows (unweighted)",
            "scope": "All holdout rows",
            "source_status": "Archival sampling imbalance",
            "low_count": total_low,
            "eligible_count": len(holdout_recs),
            "mean_pct_exact": nfmt(pooled_pct, 6),
            "mean_pct_2dp": f"{pooled_pct:.2f}",
            "shift_exact": f"{pooled_pct - ref_pct:+.6f}",
            "shift_display": f"{pooled_pct - ref_pct:+.2f} pp",
        },
        {
            "condition": "Image-linked subset",
            "scope": "13 specimens (Sample)",
            "source_status": "Archival missing pre-image",
            "low_count": sum(sum(linked_by_spec[sp]) for sp in HOLDOUT_SPECIMENS),
            "eligible_count": sum(len(linked_by_spec[sp]) for sp in HOLDOUT_SPECIMENS),
            "mean_pct_exact": nfmt(img_pct, 6),
            "mean_pct_2dp": f"{img_pct:.2f}",
            "shift_exact": f"{img_pct - ref_pct:+.6f}",
            "shift_display": f"{img_pct - ref_pct:+.2f} pp",
        },
        {
            "condition": "Specimen EP3077A linked",
            "scope": "Within EP3077A (vs. 112 / 481)",
            "source_status": "Archival missing pre-image",
            "low_count": sum(linked_by_spec["EP3077A"]),
            "eligible_count": len(linked_by_spec["EP3077A"]),
            "mean_pct_exact": nfmt(ep77_img_pct, 6),
            "mean_pct_2dp": f"{ep77_img_pct:.2f}",
            "shift_exact": f"{ep77_img_pct - ep77_all_pct:+.6f}",
            "shift_display": f"{ep77_img_pct - ep77_all_pct:+.2f} pp",
        },
        {
            "condition": "Key substitution 1",
            "scope": f"{len(by_phase1)} groups (Phase 1 / Phase Name)",
            "source_status": "Counterfactual grouping key",
            "low_count": total_low,
            "eligible_count": len(holdout_recs),
            "mean_pct_exact": nfmt(p1_pct, 6),
            "mean_pct_2dp": f"{p1_pct:.2f}",
            "shift_exact": f"{p1_pct - ref_pct:+.6f}",
            "shift_display": f"{p1_pct - ref_pct:+.2f} pp",
        },
        {
            "condition": "Key substitution 2",
            "scope": f"{len(by_phasename)} groups (local Phase Name)",
            "source_status": "Counterfactual grouping key",
            "low_count": pn_low,
            "eligible_count": pn_total,
            "mean_pct_exact": nfmt(pn_pct, 6),
            "mean_pct_2dp": f"{pn_pct:.2f}",
            "shift_exact": f"{pn_pct - ref_pct:+.6f}",
            "shift_display": f"{pn_pct - ref_pct:+.2f} pp",
        },
        {
            "condition": "Scale substitution",
            "scope": "Hv column (< 3.7912 cutoff)",
            "source_status": "Counterfactual unit mismatch",
            "low_count": hv_below,
            "eligible_count": len(holdout_recs),
            "mean_pct_exact": nfmt(hv_pct, 6),
            "mean_pct_2dp": f"{hv_pct:.2f}",
            "shift_exact": f"{hv_below - total_low:+d}",
            "shift_display": f"{hv_below - total_low:+d} sites",
        },
    ]

    # EP3088C cross-magnification 5-tuple duplicate audit
    ep88_600 = [r for r in eligible_by_spec["EP3088C"] if r[1 + mag_idx].strip() == "600X"]
    ep88_1750 = [r for r in eligible_by_spec["EP3088C"] if r[1 + mag_idx].strip() == "1750X"]
    by_tuple_1750: dict[tuple[str, ...], list[list[str]]] = defaultdict(list)
    for r in ep88_1750:
        tup = tuple(r[1 + idx].strip() for idx in (h_idx, hv_idx, er_idx, pm_idx, dp_idx))
        by_tuple_1750[tup].append(r)

    dup_rows: list[dict] = []
    matched_1750_rownums = set()
    differing_phase_pairs = 0
    for r6 in ep88_600:
        tup = tuple(r6[1 + idx].strip() for idx in (h_idx, hv_idx, er_idx, pm_idx, dp_idx))
        candidates = [c for c in by_tuple_1750.get(tup, []) if c[0] not in matched_1750_rownums]
        if candidates:
            r17 = candidates[0]
            matched_1750_rownums.add(r17[0])
            # Compare local phase/area assignments across columns 87..98
            local_6 = tuple(r6[1 + k].strip() for k in range(87, 99))
            local_17 = tuple(r17[1 + k].strip() for k in range(87, 99))
            diff_local = local_6 != local_17
            if diff_local:
                differing_phase_pairs += 1
            dup_rows.append({
                "csv_row_600X": int(r6[0]),
                "csv_row_1750X": int(r17[0]),
                "hardness_GPa": tup[0],
                "Hv": tup[1],
                "modulus_GPa": tup[2],
                "pmax_N": tup[3],
                "depth_nm": tup[4],
                "phase_600X": r6[1 + pn_idx].strip(),
                "area_pct_600X": r6[1 + pa_idx].strip(),
                "phase_1750X": r17[1 + pn_idx].strip(),
                "area_pct_1750X": r17[1 + pa_idx].strip(),
                "local_labels_differ": int(diff_local),
            })

    assert len(dup_rows) == 140 and differing_phase_pairs == 136

    # Deduplicated EP3088C sensitivity
    ep88_dedup_lows = [
        Decimal(r[1 + h_idx].strip()) < cutoff
        for r in eligible_by_spec["EP3088C"]
        if r[1 + mag_idx].strip() != "600X"
    ]
    dedup_means = [
        mean(ep88_dedup_lows) if sp == "EP3088C" else mean(by_sample[sp])
        for sp in HOLDOUT_SPECIMENS
    ]
    dedup_equal_spec_pct = 100.0 * mean(dedup_means)

    # Thumbs.db preview verification via thumbnail_checks.csv & stream keys
    db_path = SOURCES / "mpea/thumbs_cache/EP3077A_2_600X_Thumbs.db"
    db_md5 = hashlib.md5(db_path.read_bytes()).hexdigest()
    assert db_md5 == "4157214fc68e5aaf962c365b56522669"
    previews = extract_thumbs_jpegs(db_path)
    assert len(previews) >= 2
    with (SOURCES / "mpea/thumbs_cache/thumbnail_checks.csv").open(encoding="utf-8-sig", newline="") as f:
        tchecks = list(csv.DictReader(f))
    pre_stream_corrs = [
        float(r["best_correlation"])
        for r in tchecks
        if r["key"] == "256_3c4279df80eed72f" and r["matched_expected"] == "True"
    ]
    ep77_post_row = next(
        r for r in tchecks if r["folder"] == "EP3077A/2_600X" and r["key"] == "256_45fc397547cad998"
    )
    assert len(pre_stream_corrs) == 7

    meta = {
        "raw_rows": len(data_rows),
        "screened_out": {"missing_or_nonfinite": missing_nonfin, "zero": zeros, "negative": negs},
        "development_rows": len(dev_vals),
        "development_q20_GPa": 3.7912,
        "holdout_rows": len(holdout_recs),
        "phase_name_dropped_rows": len(holdout_recs) - pn_total,
        "phase_name_mixed_specimen_rows": mixed_pn_rows,
        "hv_true_low_retained": hv_true_low_retained,
        "ep3088c_duplicate_tuples": len(dup_rows),
        "ep3088c_differing_local_labels": differing_phase_pairs,
        "ep3088c_dedup_equal_specimen_pct": round(dedup_equal_spec_pct, 6),
        "thumbs_db_figshare_id": 46787827,
        "thumbs_db_md5": db_md5,
        "thumbs_256x182_streams_found": len(previews),
        "thumbs_pre_key_verified_folders": len(pre_stream_corrs),
        "thumbs_pre_key_min_corr": round(min(pre_stream_corrs), 4),
        "thumbs_pre_key_max_corr": round(max(pre_stream_corrs), 4),
        "thumbs_ep3077a_post_corr": round(float(ep77_post_row["best_correlation"]), 4),
    }
    return specimen_rows, table1_rows, dup_rows, meta


# ---------------------------------------------------------------------------
# 4. Granite mineral workbooks: Oliver-Pharr contact-mechanics audit
# ---------------------------------------------------------------------------
def audit_granite() -> tuple[list[dict], list[dict]]:
    wb_summaries: list[dict] = []
    indent_rows: list[dict] = []

    for xlsx in sorted((SOURCES / "granite").glob("*.xlsx")):
        raw_bytes = xlsx.read_bytes()
        sha = hashlib.sha256(raw_bytes).hexdigest()
        wb = load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        ws = wb.active
        all_rows = list(ws.values)
        a2_text = str(all_rows[1][0]).strip() if len(all_rows) > 1 and all_rows[1][0] else ""
        hdr_row_idx = next(
            i for i, r in enumerate(all_rows)
            if r and r[2] is not None and "Er" in str(r[2])
        )
        col_c_hdr = str(all_rows[hdr_row_idx][2]).strip()

        ratios = []
        diffs_314 = []
        for excel_row, r in enumerate(all_rows, start=1):
            if r and isinstance(r[0], int):
                er = float(r[2])
                area = float(r[6])
                stiff = float(r[7])
                calc_exact = math.sqrt(math.pi) * 1000.0 * stiff / (2.0 * math.sqrt(area))
                calc_314 = math.sqrt(3.14) * 1000.0 * stiff / (2.0 * math.sqrt(area))
                ratio = calc_exact / er
                diff_314 = abs(calc_314 - er)
                ratios.append(ratio)
                diffs_314.append(diff_314)
                indent_rows.append({
                    "workbook": xlsx.name,
                    "sheet": ws.title,
                    "excel_row": excel_row,
                    "stored_Er_GPa": nfmt(er, 6),
                    "area_nm2": nfmt(area, 4),
                    "stiffness_uN_per_nm": nfmt(stiff, 6),
                    "reconstructed_exact_pi_GPa": nfmt(calc_exact, 6),
                    "ratio_exact_pi_over_stored": nfmt(ratio, 8),
                    "reconstructed_pi_3p14_GPa": nfmt(calc_314, 6),
                    "abs_diff_pi_3p14_GPa": f"{diff_314:.9e}",
                    "match_at_0p001_GPa": int(round(calc_314, 3) == round(er, 3)),
                })

        wb_summaries.append({
            "workbook": xlsx.name,
            "sheet": ws.title,
            "indents": len(ratios),
            "header_row": hdr_row_idx + 1,
            "col_C_header": col_c_hdr,
            "legend_mentions_Youngs_modulus": int("young" in a2_text.lower()),
            "min_ratio_exact_pi": nfmt(min(ratios), 8),
            "max_ratio_exact_pi": nfmt(max(ratios), 8),
            "max_abs_diff_pi_3p14_GPa": f"{max(diffs_314):.9e}",
            "sha256": sha,
        })

    assert sum(w["indents"] for w in wb_summaries) == 595
    assert all(r["match_at_0p001_GPa"] == 1 for r in indent_rows)
    return wb_summaries, indent_rows


def run_all(write_outputs: bool = True) -> dict:
    vsib_links, vsib_summary = audit_vsib()
    steel_cells, steel_mix, steel_meta = audit_steel()
    mpea_specs, mpea_t1, mpea_dups, mpea_meta = audit_mpea()
    gran_wbs, gran_rows = audit_granite()

    if write_outputs:
        write_csv(RESULTS / "vsib_links.csv", list(vsib_links[0].keys()), vsib_links)
        write_csv(RESULTS / "vsib_comparison.csv", list(vsib_summary[0].keys()), vsib_summary)
        write_csv(RESULTS / "steel_block_load.csv", list(steel_cells[0].keys()), steel_cells)
        write_csv(RESULTS / "steel_load_mixtures.csv", list(steel_mix[0].keys()), steel_mix)
        write_csv(RESULTS / "mpea_specimens.csv", list(mpea_specs[0].keys()), mpea_specs)
        write_csv(RESULTS / "mpea_table1_audit.csv", list(mpea_t1[0].keys()), mpea_t1)
        write_csv(RESULTS / "mpea_ep3088c_duplicates.csv", list(mpea_dups[0].keys()), mpea_dups)
        write_csv(RESULTS / "granite_workbooks.csv", list(gran_wbs[0].keys()), gran_wbs)
        write_csv(RESULTS / "granite_595_indents.csv", list(gran_rows[0].keys()), gran_rows)
        (RESULTS / "audit_summary.json").write_text(
            json.dumps(
                {
                    "vsib": vsib_summary,
                    "steel": steel_meta,
                    "mpea": mpea_meta,
                    "granite_total_indents": len(gran_rows),
                    "granite_max_abs_diff_pi_3p14_GPa": max(
                        float(r["abs_diff_pi_3p14_GPa"]) for r in gran_rows
                    ),
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    return {
        "vsib_summary": vsib_summary,
        "steel_mix": steel_mix,
        "steel_meta": steel_meta,
        "mpea_t1": mpea_t1,
        "mpea_meta": mpea_meta,
        "gran_wbs": gran_wbs,
        "gran_rows": gran_rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="Run checks without overwriting CSVs")
    args = parser.parse_args()
    out = run_all(write_outputs=not args.check_only)
    print("Audit completed successfully:")
    print(f"  V-Si-B: {sum(int(r['rows']) for r in out['vsib_summary']) // 2} indents across 2 alloys")
    print(f"  Steel : {out['steel_meta']['finite_rows']} finite indents across 3 blocks and 7 loads")
    print(f"  MPEA  : {out['mpea_meta']['holdout_rows']} holdout indents across 13 specimens")
    print(f"  Granite: {len(out['gran_rows'])} indents across {len(out['gran_wbs'])} workbooks")
