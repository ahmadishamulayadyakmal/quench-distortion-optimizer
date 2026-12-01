"""One-dimensional finite-volume thermal solver for a quenched slab.

The slab is symmetric about its mid-plane; ``n_nodes`` control volumes span
the half-thickness. The surface node exchanges heat with a bath at
``bath_c`` through a convection coefficient ``h_w_m2k`` (W/m²/K). Material
properties are constant and representative (not measured plant values):

* density rho = 7850 kg/m³,
* specific heat cp = 600 J/kg/K,
* conductivity k = 45 W/m/K,
* thermal expansion alpha_th = 12e-6 1/K.

The explicit update is capped at half of the linear stability limit. Phase
kinetics are evaluated at the mid-step temperature of each control volume
using :class:`~quenchopt.kinetic.AdditiveJMAK` and the Koistinen-Marburger
relation. This is a surrogate thermal history, not a validated FEM field.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .kinetic import (
    AE1_C,
    AdditiveJMAK,
    Steel,
    hardness_hv,
    km_martensite_fraction,
    ms_celsius,
)

RHO_KG_M3 = 7850.0
CP_J_KG_K = 600.0
K_W_M_K = 45.0
ALPHA_TH_PER_K = 12.0e-6
AUSTENITIZE_C = 850.0


@dataclass(frozen=True)
class CoolingResult:
    """Computed thermal/phase outputs with explicit units in field names."""

    dt_s: float
    steps: int
    max_delta_t_c: float
    time_max_delta_t_s: float
    final_surface_c: float
    final_core_c: float
    core_rate_700_500_c_s: float | None
    mean_diffusional_fraction: float
    mean_martensite_fraction: float
    mean_retained_fraction: float
    surface_martensite_fraction: float
    core_martensite_fraction: float
    mean_hardness_hv: float
    surface_hardness_hv: float
    core_hardness_hv: float


def stability_time_step_s(
    h_w_m2k: float, dx_m: float, safety: float = 0.5
) -> float:
    """Explicit finite-volume stability limit (s) and safe fraction of it."""
    if dx_m <= 0.0 or h_w_m2k < 0.0 or not 0.0 < safety <= 1.0:
        raise ValueError("require dx>0, h>=0 and 0<safety<=1")
    diffusivity = K_W_M_K / (RHO_KG_M3 * CP_J_KG_K)
    interior_limit = dx_m * dx_m / (2.0 * diffusivity)
    surface_limit = math.inf
    if h_w_m2k > 0.0:
        surface_limit = 1.0 / (
            2.0 * diffusivity / (dx_m * dx_m)
            + 2.0 * h_w_m2k / (RHO_KG_M3 * CP_J_KG_K * dx_m)
        )
    return safety * min(interior_limit, surface_limit, 0.1)


def simulate_cooling(
    steel: Steel,
    h_w_m2k: float,
    bath_c: float,
    half_thickness_mm: float = 25.0,
    n_nodes: int = 21,
    austenitize_c: float = AUSTENITIZE_C,
    t_end_s: float = 240.0,
    safety: float = 0.5,
) -> CoolingResult:
    """Simulate one cooling path and return phase/hardness summaries."""
    if not 0.0 < h_w_m2k <= 30_000.0:
        raise ValueError("h_w_m2k must be in (0, 30000] W/m2/K")
    if not -80.0 <= bath_c <= 150.0:
        raise ValueError("bath_c must be in [-80, 150] degC")
    if not 5.0 <= half_thickness_mm <= 50.0:
        raise ValueError("half_thickness_mm must be in [5, 50] mm")
    if n_nodes < 5:
        raise ValueError("n_nodes must be at least 5")
    if austenitize_c <= AE1_C:
        raise ValueError("austenitize_c must exceed Ae1")

    dx_m = (half_thickness_mm / 1000.0) / (n_nodes - 1)
    dt_s = stability_time_step_s(h_w_m2k, dx_m, safety)
    diffusivity = K_W_M_K / (RHO_KG_M3 * CP_J_KG_K)
    conduction_coeff = diffusivity / (dx_m * dx_m)
    convection_coeff = h_w_m2k / (RHO_KG_M3 * CP_J_KG_K * dx_m)
    ms_c = ms_celsius(steel)

    temp = [austenitize_c] * n_nodes
    jmak = [AdditiveJMAK(ms_c=ms_c) for _ in range(n_nodes)]
    max_steps = math.ceil(t_end_s / dt_s)
    max_delta_t_c = 0.0
    time_max_delta_t_s = 0.0
    t_core_700_s: float | None = None
    t_core_500_s: float | None = None

    for step in range(1, max_steps + 1):
        time_s = step * dt_s
        new_temp = list(temp)
        # Surface control volume (half-width): conduction + convection.
        new_temp[0] = temp[0] + dt_s * (
            2.0 * conduction_coeff * (temp[1] - temp[0])
            - 2.0 * convection_coeff * (temp[0] - bath_c)
        )
        # Interior control volumes.
        for i in range(1, n_nodes - 1):
            new_temp[i] = temp[i] + dt_s * conduction_coeff * (
                temp[i - 1] - 2.0 * temp[i] + temp[i + 1]
            )
        # Mid-plane symmetry (adiabatic plane).
        new_temp[-1] = temp[-1] + dt_s * 2.0 * conduction_coeff * (
            temp[-2] - temp[-1]
        )

        for i, t_new in enumerate(new_temp):
            mid_temp = 0.5 * (temp[i] + t_new)
            jmak[i].advance(mid_temp, dt_s, ms_c)

        delta_t = new_temp[-1] - new_temp[0]
        if delta_t > max_delta_t_c:
            max_delta_t_c = delta_t
            time_max_delta_t_s = time_s

        if t_core_700_s is None and new_temp[-1] <= 700.0:
            t_core_700_s = time_s
        if (
            t_core_500_s is None
            and t_core_700_s is not None
            and new_temp[-1] <= 500.0
        ):
            t_core_500_s = time_s

        temp = new_temp
        if temp[-1] <= bath_c + 2.0:
            break

    core_rate = None
    if t_core_700_s is not None and t_core_500_s is not None:
        core_rate = 200.0 / (t_core_500_s - t_core_700_s)

    fractions: list[tuple[float, float, float, float]] = []
    for i, t_final in enumerate(temp):
        f_diff = jmak[i].fraction
        f_avail = 1.0 - f_diff
        f_mart = km_martensite_fraction(t_final, ms_c, austenite_available=f_avail)
        f_ret = f_avail - f_mart
        hv = hardness_hv(steel.C, f_mart, f_diff, f_ret)
        fractions.append((f_diff, f_mart, f_ret, hv))

    n = len(fractions)
    return CoolingResult(
        dt_s=dt_s,
        steps=step,
        max_delta_t_c=max_delta_t_c,
        time_max_delta_t_s=time_max_delta_t_s,
        final_surface_c=temp[0],
        final_core_c=temp[-1],
        core_rate_700_500_c_s=core_rate,
        mean_diffusional_fraction=sum(f[0] for f in fractions) / n,
        mean_martensite_fraction=sum(f[1] for f in fractions) / n,
        mean_retained_fraction=sum(f[2] for f in fractions) / n,
        surface_martensite_fraction=fractions[0][1],
        core_martensite_fraction=fractions[-1][1],
        mean_hardness_hv=sum(f[3] for f in fractions) / n,
        surface_hardness_hv=fractions[0][3],
        core_hardness_hv=fractions[-1][3],
    )


def bow_mm(curvature_per_m: float, gauge_length_mm: float) -> float:
    """Bow of a simply supported span: delta = kappa * L^2 / 8."""
    length_m = gauge_length_mm / 1000.0
    return curvature_per_m * length_m * length_m / 8.0 * 1000.0


def thermal_bow_mm(
    max_delta_t_c: float,
    half_thickness_mm: float,
    gauge_length_mm: float = 100.0,
    alpha_per_k: float = ALPHA_TH_PER_K,
) -> float:
    """Thermal-gradient bow proxy in mm over ``gauge_length_mm``.

    A linear through-thickness temperature difference creates free curvature
    ``kappa = alpha_th * dT / (half_thickness)``; the bow is ``kappa L^2 / 8``.
    No stress, plasticity or cracking is solved.
    """
    half_m = half_thickness_mm / 1000.0
    if half_m <= 0.0 or gauge_length_mm <= 0.0:
        raise ValueError("lengths must be positive")
    curvature_per_m = alpha_per_k * max_delta_t_c / half_m
    return bow_mm(curvature_per_m, gauge_length_mm)


def transformation_bow_mm(
    f_surface_martensite: float,
    f_core_martensite: float,
    half_thickness_mm: float,
    gauge_length_mm: float = 100.0,
    transformation_strain_vol: float = 0.008,
) -> float:
    """Bow proxy in mm from surface/core martensite-fraction mismatch.

    Linear strain from an 0.8 vol% transformation expansion is
    ``eps = transformation_strain_vol / 3``; ``kappa = eps * dF / half``.
    ``transformation_strain_vol`` is an illustrative representative value.
    """
    half_m = half_thickness_mm / 1000.0
    if half_m <= 0.0 or gauge_length_mm <= 0.0:
        raise ValueError("lengths must be positive")
    eps = transformation_strain_vol / 3.0
    delta_f = abs(f_core_martensite - f_surface_martensite)
    curvature_per_m = eps * delta_f / half_m
    return bow_mm(curvature_per_m, gauge_length_mm)
