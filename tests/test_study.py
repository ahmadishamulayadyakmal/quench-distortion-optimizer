"""Data-integrity and Pareto-algebra tests for the surrogate study."""

from __future__ import annotations

import csv
import json

import pytest

from quenchopt.kinetic import Steel
from quenchopt.study import (
    baseline_design,
    build_grid,
    dominates,
    knee_point,
    oat_sensitivity,
    pareto_front,
    run_study,
)
from quenchopt.surrogate import DesignResult, QuenchDesign, evaluate


def test_pareto_front_is_non_dominated() -> None:
    """Every front member is undominated; every non-member is dominated."""
    results = [evaluate(design) for design in build_grid()]
    front = pareto_front(results)
    front_names = {r.design.name for r in front}
    assert len(front) >= 3
    for candidate in front:
        assert not any(dominates(other, candidate) for other in front if other is not candidate)
    for other in results:
        if other.design.name not in front_names:
            assert any(dominates(f, other) for f in front)
    assert front == sorted(front, key=lambda r: r.distortion_mm)


def test_knee_is_on_front_and_baseline_units_are_explicit() -> None:
    """Knee belongs to the front; outputs carry mm / HV values in ranges."""
    results = [evaluate(design) for design in build_grid()]
    front = pareto_front(results)
    knee = knee_point(front)
    assert knee in front
    baseline = evaluate(baseline_design())
    assert 0.0 < baseline.distortion_mm < 2.0  # mm over 100 mm gauge
    assert 100.0 < baseline.hardness_hv < 800.0  # HV
    assert baseline.cooling.mean_martensite_fraction <= 1.0
    assert baseline.cooling.mean_martensite_fraction >= 0.0


def test_sensitivity_signs_match_physics() -> None:
    """Hardness rises with carbon, falls with hotter bath or weaker quench."""
    baseline = evaluate(baseline_design())
    sensitivities = oat_sensitivity(baseline)
    assert sensitivities["C_wt_pct"]["hardness_HV_elasticity"] > 0.0
    assert sensitivities["bath_C"]["hardness_HV_elasticity"] < 0.0
    assert sensitivities["h_W_m2K"]["hardness_HV_elasticity"] > 0.0
    assert sensitivities["h_W_m2K"]["distortion_mm_elasticity"] > 0.0
    assert sensitivities["bath_C"]["distortion_mm_elasticity"] < 0.0


def test_run_study_writes_synced_artefacts(tmp_path) -> None:
    """CSV, JSON and recomputed baseline agree; headers declare units."""
    study = run_study(tmp_path)
    csv_path = tmp_path / "pareto.csv"
    json_path = tmp_path / "summary.json"
    assert csv_path.is_file() and json_path.is_file()
    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(study["results"])
    assert {"h_W_m2K", "bath_C", "C_wt_pct", "distortion_mm", "hardness_HV"} <= set(
        rows[0]
    )
    assert sum(row["pareto"] == "True" for row in rows) == len(study["front"])
    baseline_row = next(
        row
        for row in rows
        if float(row["h_W_m2K"]) == 10000.0
        and float(row["bath_C"]) == 20.0
        and float(row["C_wt_pct"]) == 0.40
    )
    assert float(baseline_row["distortion_mm"]) == pytest.approx(
        study["baseline"].distortion_mm, abs=1e-6
    )
    summary = json.loads(json_path.read_text(encoding="utf-8"))
    assert summary["grid"]["n_designs"] == 60
    assert summary["units"]["distortion"].startswith("mm")
    assert summary["units"]["hardness"].endswith("HV (volume-average, surrogate mixture)")
    assert "0.5 mm plant" in " ".join(summary["limitations"])


def test_design_input_validation() -> None:
    """Out-of-range or wrong-unit inputs are rejected at the boundary."""
    steel = Steel(name="x", C=0.40)
    with pytest.raises(ValueError, match="h_w_m2k"):
        evaluate(QuenchDesign(name="bad", steel=steel, h_w_m2k=1.0, bath_c=20.0))
    with pytest.raises(ValueError, match="bath_c"):
        evaluate(
            QuenchDesign(name="bad", steel=steel, h_w_m2k=10000.0, bath_c=200.0)
        )
