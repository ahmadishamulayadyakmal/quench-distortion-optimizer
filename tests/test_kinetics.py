"""Physics and unit tests for the analytical kinetics."""

from __future__ import annotations

import math

import pytest

from quenchopt.kinetic import (
    AE1_C,
    AdditiveJMAK,
    Steel,
    hardness_hv,
    jmak_isothermal,
    km_martensite_fraction,
    ms_celsius,
)


def test_jmak_isothermal_closed_form() -> None:
    """X(t) = 1-exp(-(k t)^n); with k=0.05 1/s, n=2, t=20 s -> 0.63212."""
    fraction = jmak_isothermal(time_s=20.0, k_per_s=0.05, n=2.0)
    assert fraction == pytest.approx(1.0 - math.exp(-1.0), abs=1e-12)
    assert jmak_isothermal(0.0, 0.05, 2.0) == 0.0


def test_additive_jmak_reduces_to_isothermal() -> None:
    """A constant-temperature additive path recovers the isothermal solution."""
    k = 0.05
    n = 2.0
    ms_c = 200.0
    temp_c = 650.0  # inside (Ms, Ae1) so the accumulator is active
    additive = AdditiveJMAK(n=n, k0_per_s=k, q_j_mol=0.0, ms_c=ms_c)
    steps = 200
    dt = 0.1
    for _ in range(steps):
        additive.advance(temp_c, dt)
    expected = jmak_isothermal(steps * dt, k, n)
    assert additive.fraction == pytest.approx(expected, abs=1e-12)
    assert additive.fraction == pytest.approx(0.6321205588, abs=1e-9)
    # Above Ae1 no diffusional product forms.
    frozen = AdditiveJMAK(ms_c=ms_c)
    frozen.advance(AE1_C + 50.0, 10.0)
    assert frozen.fraction == 0.0


def test_koistinen_marburger_units_and_bounds() -> None:
    """alpha = 0.011 1/degC; Ms-T = 100 degC -> 66.7% of available austenite."""
    ms_c = 330.0
    assert km_martensite_fraction(ms_c, ms_c) == 0.0
    assert km_martensite_fraction(ms_c + 20.0, ms_c) == 0.0
    at_100 = km_martensite_fraction(ms_c - 100.0, ms_c)
    assert at_100 == pytest.approx(1.0 - math.exp(-1.1), abs=1e-12)
    assert 0.0 < at_100 < 1.0
    colder = km_martensite_fraction(ms_c - 200.0, ms_c)
    assert colder > at_100
    # Fraction is conditional on austenite available at Ms.
    half = km_martensite_fraction(ms_c - 100.0, ms_c, austenite_available=0.5)
    assert half == pytest.approx(0.5 * at_100, abs=1e-12)


def test_andrews_ms_and_wt_percent_guard() -> None:
    """Hand-computed Andrews Ms for 0.40C-0.90Mn-0.95Cr-0.20Mo (wt%)."""
    steel = Steel(name="4140-like", C=0.40, Mn=0.90, Cr=0.95, Mo=0.20)
    expected = 539.0 - 423.0 * 0.40 - 30.4 * 0.90 - 12.1 * 0.95 - 7.5 * 0.20
    assert expected == pytest.approx(329.445, abs=1e-9)
    assert ms_celsius(steel) == pytest.approx(expected, abs=1e-12)
    with pytest.raises(ValueError, match="wt%|at%"):
        Steel(name="bad", C=50.0)  # at%-style carbon must be rejected
    with pytest.raises(ValueError, match="0.05-1.2"):
        Steel(name="bad", C=0.01)


def test_hardness_mixture_bounds() -> None:
    """Pure martensite at 0.40 wt% C is 470 HV; pure pearlite is 180 HV."""
    assert hardness_hv(0.40, 1.0, 0.0, 0.0) == pytest.approx(470.0)
    assert hardness_hv(0.40, 0.0, 1.0, 0.0) == pytest.approx(180.0)
    mixed = hardness_hv(0.40, 0.5, 0.3, 0.2)
    assert mixed == pytest.approx(0.5 * 470.0 + 0.3 * 180.0 + 0.2 * 250.0)
    with pytest.raises(ValueError, match="sum"):
        hardness_hv(0.40, 0.5, 0.5, 0.5)
