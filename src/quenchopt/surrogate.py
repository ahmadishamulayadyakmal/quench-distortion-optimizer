"""Design -> distortion/hardness surrogate evaluation.

Inputs are quench-medium convection coefficient (W/m²/K), bath temperature
(°C), steel composition (wt%) and slab half-thickness (mm). Outputs are a
distortion proxy in mm over a 100 mm gauge length and volume-averaged
hardness in HV. These are screening indicators, not plant predictions.
"""

from __future__ import annotations

from dataclasses import dataclass

from .kinetic import Steel
from .thermal import (
    CoolingResult,
    simulate_cooling,
    thermal_bow_mm,
    transformation_bow_mm,
)

GAUGE_LENGTH_MM = 100.0


@dataclass(frozen=True)
class QuenchDesign:
    """One candidate quench recipe (all units in field names)."""

    name: str
    steel: Steel
    h_w_m2k: float
    bath_c: float
    half_thickness_mm: float = 25.0
    n_nodes: int = 21


@dataclass(frozen=True)
class DesignResult:
    """Computed outputs for one :class:`QuenchDesign`."""

    design: QuenchDesign
    cooling: CoolingResult
    distortion_mm: float
    hardness_hv: float
    thermal_bow_mm: float
    transformation_bow_mm: float

    def as_row(self, pareto: bool = False) -> dict[str, object]:
        """Flat row with explicit units in the column names."""
        return {
            "name": self.design.name,
            "h_W_m2K": self.design.h_w_m2k,
            "bath_C": self.design.bath_c,
            "C_wt_pct": self.design.steel.C,
            "half_thickness_mm": self.design.half_thickness_mm,
            "distortion_mm": round(self.distortion_mm, 6),
            "hardness_HV": round(self.hardness_hv, 4),
            "thermal_bow_mm": round(self.thermal_bow_mm, 6),
            "transformation_bow_mm": round(self.transformation_bow_mm, 6),
            "mean_martensite_fraction": round(
                self.cooling.mean_martensite_fraction, 6
            ),
            "mean_retained_fraction": round(self.cooling.mean_retained_fraction, 6),
            "core_rate_700_500_C_s": (
                None
                if self.cooling.core_rate_700_500_c_s is None
                else round(self.cooling.core_rate_700_500_c_s, 4)
            ),
            "pareto": pareto,
        }


def evaluate(design: QuenchDesign) -> DesignResult:
    """Run the thermal/phase surrogate for a single quench design."""
    if not 300.0 <= design.h_w_m2k <= 30_000.0:
        raise ValueError("h_w_m2k must be in [300, 30000] W/m2/K")
    if not 0.0 <= design.bath_c <= 120.0:
        raise ValueError("bath_c must be in [0, 120] degC")

    cooling = simulate_cooling(
        design.steel,
        h_w_m2k=design.h_w_m2k,
        bath_c=design.bath_c,
        half_thickness_mm=design.half_thickness_mm,
        n_nodes=design.n_nodes,
    )
    thermal = thermal_bow_mm(
        cooling.max_delta_t_c,
        design.half_thickness_mm,
        gauge_length_mm=GAUGE_LENGTH_MM,
    )
    transformation = transformation_bow_mm(
        cooling.surface_martensite_fraction,
        cooling.core_martensite_fraction,
        design.half_thickness_mm,
        gauge_length_mm=GAUGE_LENGTH_MM,
    )
    return DesignResult(
        design=design,
        cooling=cooling,
        distortion_mm=thermal + transformation,
        hardness_hv=cooling.mean_hardness_hv,
        thermal_bow_mm=thermal,
        transformation_bow_mm=transformation,
    )
