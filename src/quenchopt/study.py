"""Deterministic surrogate Pareto study: distortion (mm) vs hardness (HV).

Run from the repository root with::

    python -m quenchopt.study

The script writes ``results/pareto.csv`` and ``results/summary.json`` and
prints the headline numbers. No random sampling is used, so there is no seed.
The baseline is a conventional water quench of a 4140-like steel; the Pareto
front is computed over a small deterministic grid of quench-medium strength,
bath temperature and carbon content (wt%).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from .kinetic import Steel
from .surrogate import DesignResult, QuenchDesign, evaluate

REPO_ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = REPO_ROOT / "results"

H_VALUES_W_M2K = (1000.0, 3000.0, 6000.0, 10000.0, 18000.0)
BATH_VALUES_C = (20.0, 40.0, 60.0, 80.0)
CARBON_VALUES_WT_PCT = (0.30, 0.40, 0.50)

# 4140-like base composition; carbon is varied across the grid (wt%).
MN_WT_PCT = 0.90
CR_WT_PCT = 0.95
MO_WT_PCT = 0.20


def make_steel(c_wt_pct: float, name: str | None = None) -> Steel:
    """4140-like steel with a chosen carbon content in wt%."""
    return Steel(
        name=name or f"C{c_wt_pct:.2f}wt",
        C=c_wt_pct,
        Mn=MN_WT_PCT,
        Cr=CR_WT_PCT,
        Mo=MO_WT_PCT,
    )


def baseline_design() -> QuenchDesign:
    """Conventional water quench: h=10000 W/m²/K, bath=20 °C, C=0.40 wt%."""
    return QuenchDesign(
        name="baseline_water_quench",
        steel=make_steel(0.40),
        h_w_m2k=10000.0,
        bath_c=20.0,
    )


def build_grid() -> list[QuenchDesign]:
    """Deterministic 5 x 4 x 3 grid = 60 candidates."""
    designs: list[QuenchDesign] = []
    for h in H_VALUES_W_M2K:
        for bath in BATH_VALUES_C:
            for carbon in CARBON_VALUES_WT_PCT:
                steel = make_steel(carbon, name=f"C{carbon:.2f}wt")
                designs.append(
                    QuenchDesign(
                        name=f"h{h:.0f}_bath{bath:.0f}_{steel.name}",
                        steel=steel,
                        h_w_m2k=h,
                        bath_c=bath,
                    )
                )
    return designs


def dominates(a: DesignResult, b: DesignResult) -> bool:
    """True when ``a`` has <= distortion and >= hardness, with one strict."""
    better_or_equal = (
        a.distortion_mm <= b.distortion_mm and a.hardness_hv >= b.hardness_hv
    )
    strictly_better = (
        a.distortion_mm < b.distortion_mm or a.hardness_hv > b.hardness_hv
    )
    return better_or_equal and strictly_better


def pareto_front(results: list[DesignResult]) -> list[DesignResult]:
    """Non-dominated set, sorted by increasing distortion."""
    front = [
        r
        for r in results
        if not any(dominates(other, r) for other in results if other is not r)
    ]
    return sorted(front, key=lambda r: r.distortion_mm)


def knee_point(front: list[DesignResult]) -> DesignResult:
    """Front member closest to the ideal (min distortion, max hardness)."""
    if not front:
        raise ValueError("empty Pareto front")
    if len(front) == 1:
        return front[0]
    d_vals = [r.distortion_mm for r in front]
    h_vals = [r.hardness_hv for r in front]
    d_min, d_max = min(d_vals), max(d_vals)
    h_min, h_max = min(h_vals), max(h_vals)
    d_span = d_max - d_min
    h_span = h_max - h_min

    def distance(r: DesignResult) -> float:
        nd = 0.0 if d_span == 0 else (r.distortion_mm - d_min) / d_span
        nh = 0.0 if h_span == 0 else (r.hardness_hv - h_min) / h_span
        return math.hypot(nd, 1.0 - nh)

    return min(front, key=distance)


def oat_sensitivity(baseline: DesignResult) -> dict[str, dict[str, float]]:
    """One-at-a-time +10% elasticities around the baseline design.

    Elasticity = (relative output change) / (relative input change). This is
    a local association measure for this surrogate, not a causal claim and
    not a SHAP decomposition.
    """
    base = baseline.design
    perturbed: dict[str, QuenchDesign] = {
        "h_W_m2K": QuenchDesign(
            name="perturb_h",
            steel=base.steel,
            h_w_m2k=base.h_w_m2k * 1.1,
            bath_c=base.bath_c,
            half_thickness_mm=base.half_thickness_mm,
            n_nodes=base.n_nodes,
        ),
        "bath_C": QuenchDesign(
            name="perturb_bath",
            steel=base.steel,
            h_w_m2k=base.h_w_m2k,
            bath_c=base.bath_c * 1.1,
            half_thickness_mm=base.half_thickness_mm,
            n_nodes=base.n_nodes,
        ),
        "C_wt_pct": QuenchDesign(
            name="perturb_C",
            steel=make_steel(base.steel.C * 1.1, name="perturb_C_steel"),
            h_w_m2k=base.h_w_m2k,
            bath_c=base.bath_c,
            half_thickness_mm=base.half_thickness_mm,
            n_nodes=base.n_nodes,
        ),
    }
    sensitivities: dict[str, dict[str, float]] = {}
    for label, design in perturbed.items():
        changed = evaluate(design)
        if label == "C_wt_pct":
            dx = (design.steel.C - base.steel.C) / base.steel.C
        elif label == "bath_C":
            dx = (design.bath_c - base.bath_c) / base.bath_c
        else:
            dx = (design.h_w_m2k - base.h_w_m2k) / base.h_w_m2k
        sensitivities[label] = {
            "relative_input_change": dx,
            "distortion_mm_elasticity": (
                (changed.distortion_mm - baseline.distortion_mm)
                / baseline.distortion_mm
                / dx
            ),
            "hardness_HV_elasticity": (
                (changed.hardness_hv - baseline.hardness_hv)
                / baseline.hardness_hv
                / dx
            ),
        }
    return sensitivities


def write_results(
    results: list[DesignResult],
    front: list[DesignResult],
    baseline: DesignResult,
    knee: DesignResult,
    sensitivities: dict[str, dict[str, float]],
    out_dir: Path = RESULTS_DIR,
) -> None:
    """Write the small result artefacts (CSV + JSON) into ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    front_names = {r.design.name for r in front}
    with (out_dir / "pareto.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(results[0].as_row().keys()))
        writer.writeheader()
        for r in results:
            writer.writerow(r.as_row(pareto=r.design.name in front_names))

    summary = {
        "units": {
            "h": "W/m2/K",
            "bath": "degC",
            "C": "wt%",
            "half_thickness": "mm",
            "distortion": "mm over 100 mm gauge length (surrogate proxy)",
            "hardness": "HV (volume-average, surrogate mixture)",
        },
        "grid": {
            "h_W_m2K": list(H_VALUES_W_M2K),
            "bath_C": list(BATH_VALUES_C),
            "C_wt_pct": list(CARBON_VALUES_WT_PCT),
            "n_designs": len(results),
        },
        "baseline": baseline.as_row(pareto=baseline.design.name in front_names),
        "knee_point": knee.as_row(pareto=True),
        "pareto_front_size": len(front),
        "pareto_front": [
            {
                "h_W_m2K": r.design.h_w_m2k,
                "bath_C": r.design.bath_c,
                "C_wt_pct": r.design.steel.C,
                "distortion_mm": round(r.distortion_mm, 6),
                "hardness_HV": round(r.hardness_hv, 4),
            }
            for r in front
        ],
        "oat_sensitivity_elasticity": sensitivities,
        "delta_vs_baseline": {
            "distortion_mm": round(knee.distortion_mm - baseline.distortion_mm, 6),
            "distortion_pct": round(
                100.0 * (knee.distortion_mm - baseline.distortion_mm)
                / baseline.distortion_mm,
                3,
            ),
            "hardness_HV": round(knee.hardness_hv - baseline.hardness_hv, 4),
            "hardness_pct": round(
                100.0 * (knee.hardness_hv - baseline.hardness_hv)
                / baseline.hardness_hv,
                3,
            ),
        },
        "limitations": [
            "Thermal bow and transformation-strain bow are proxies; no stress, "
            "plasticity or damage field is solved.",
            "Hardness mixture and JMAK calibration are illustrative, not fitted "
            "to measured data.",
            "No claim of reproducing the external 0.5 mm plant result.",
            "OAT sensitivity is association only, not SHAP or causal attribution.",
        ],
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def run_study(out_dir: Path = RESULTS_DIR) -> dict[str, object]:
    """Evaluate the grid, compute the front and write result artefacts."""
    results = [evaluate(design) for design in build_grid()]
    front = pareto_front(results)
    baseline = next(
        r
        for r in results
        if r.design.h_w_m2k == 10_000.0
        and r.design.bath_c == 20.0
        and abs(r.design.steel.C - 0.40) < 1e-12
    )
    knee = knee_point(front)
    sensitivities = oat_sensitivity(baseline)
    write_results(results, front, baseline, knee, sensitivities, out_dir)
    return {
        "results": results,
        "front": front,
        "baseline": baseline,
        "knee": knee,
        "sensitivities": sensitivities,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out",
        type=Path,
        default=RESULTS_DIR,
        help="output directory for pareto.csv and summary.json",
    )
    args = parser.parse_args(argv)

    study = run_study(args.out)
    baseline = study["baseline"]
    knee = study["knee"]
    front = study["front"]
    delta = knee.distortion_mm - baseline.distortion_mm
    print(f"Grid: {len(study['results'])} designs; Pareto front: {len(front)} points")
    print(
        f"Baseline (h=10000 W/m2/K, bath=20 C, C=0.40 wt%): "
        f"distortion={baseline.distortion_mm:.4f} mm, "
        f"hardness={baseline.hardness_hv:.1f} HV"
    )
    print(
        f"Knee (h={knee.design.h_w_m2k:.0f} W/m2/K, bath={knee.design.bath_c:.0f} C, "
        f"C={knee.design.steel.C:.2f} wt%): "
        f"distortion={knee.distortion_mm:.4f} mm, "
        f"hardness={knee.hardness_hv:.1f} HV"
    )
    print(f"Delta distortion: {delta:+.4f} mm; delta hardness: {knee.hardness_hv - baseline.hardness_hv:+.1f} HV")
    print(f"Wrote artefacts to {args.out}")


if __name__ == "__main__":
    main()
