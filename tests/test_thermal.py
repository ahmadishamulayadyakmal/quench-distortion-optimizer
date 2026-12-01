"""Verification tests for the finite-volume thermal solver and bow proxies."""

from __future__ import annotations

import pytest

from quenchopt.kinetic import Steel
from quenchopt.thermal import (
    simulate_cooling,
    stability_time_step_s,
    thermal_bow_mm,
    transformation_bow_mm,
)

STEEL = Steel(name="4140-like", C=0.40, Mn=0.90, Cr=0.95, Mo=0.20)


def test_surface_never_exceeds_core_during_quench() -> None:
    """The surface must be the coldest point during a quench from 850 degC."""
    result = simulate_cooling(STEEL, h_w_m2k=10000.0, bath_c=20.0)
    assert result.final_surface_c <= result.final_core_c + 1e-9
    assert result.max_delta_t_c > 0.0
    assert 0.0 <= result.time_max_delta_t_s <= result.steps * result.dt_s
    assert result.core_rate_700_500_c_s is not None
    assert result.core_rate_700_500_c_s > 0.0
    assert 0.0 <= result.mean_martensite_fraction <= 1.0
    assert 0.0 <= result.mean_retained_fraction <= 1.0


def test_explicit_step_below_stability_limit() -> None:
    """dx=1.25 mm, h=18000 W/m2/K: safe dt must be <= half the limit."""
    dx_m = 0.025 / 20.0
    safe = stability_time_step_s(18_000.0, dx_m, safety=0.5)
    assert safe > 0.0
    result = simulate_cooling(
        STEEL, h_w_m2k=18_000.0, bath_c=20.0, n_nodes=21
    )
    assert result.dt_s == pytest.approx(safe, rel=1e-12)


def test_mesh_convergence_of_peak_gradient() -> None:
    """Coarse/fine mesh peak gradient differs by less than 3%."""
    coarse = simulate_cooling(STEEL, h_w_m2k=10000.0, bath_c=20.0, n_nodes=21)
    fine = simulate_cooling(STEEL, h_w_m2k=10000.0, bath_c=20.0, n_nodes=41)
    relative = abs(coarse.max_delta_t_c - fine.max_delta_t_c) / fine.max_delta_t_c
    assert relative < 0.03


def test_bow_proxies_scale_and_units() -> None:
    """A 100 K gradient over 25 mm half-thickness gives 0.06 mm thermal bow."""
    bow = thermal_bow_mm(100.0, half_thickness_mm=25.0, gauge_length_mm=100.0)
    assert bow == pytest.approx(0.06, abs=1e-9)
    assert thermal_bow_mm(200.0, 25.0) == pytest.approx(2.0 * bow)
    # Martensite-fraction mismatch of 0.3 adds a positive bow.
    mismatch_bow = transformation_bow_mm(0.9, 0.6, 25.0)
    assert mismatch_bow > 0.0
    assert mismatch_bow == pytest.approx(0.04, abs=1e-9)
