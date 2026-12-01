"""Analytical transformation kinetics used by the quench surrogate.

Units are explicit everywhere:

* temperature: degrees Celsius (``T_K = T_C + 273.15``),
* composition: weight percent (``wt%``, Fe balance),
* time: seconds,
* phase fractions: volume fractions in ``[0, 1]``.

The kinetic coefficients are illustrative surrogate calibrations. They are
not fitted to measured plant data, and none of the outputs are validated
against the externally reported 0.5 mm quench-distortion result.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

R_GAS_J_MOL_K = 8.314462618
KELVIN_OFFSET = 273.15
AE1_C = 727.0  # approximate eutectoid temperature of a plain-carbon steel

# Illustrative pearlite/ferrite JMAK calibration (not a measured data set).
# The pre-exponential is deliberately slow (~16 s to 50% at 650 degC) to
# represent the delayed diffusional reaction of a Cr-Mo steel; it is not
# fitted to measured CCT data.
JMAK_K0_PER_S = 1.0e6  # pre-exponential factor, 1/s
JMAK_Q_J_MOL = 130_000.0  # activation energy, J/mol (~ carbon diffusion order)
JMAK_N = 2.0  # Avrami exponent, dimensionless

KM_ALPHA_PER_C = 0.011  # Koistinen-Marburger coefficient, 1/°C


@dataclass(frozen=True)
class Steel:
    """Steel composition in wt% (balance Fe).

    The Andrews ``Ms`` expression below is used only inside its usual
    applicability window (0.05-1.2 wt% C and <5 wt% of each other element).
    """

    name: str
    C: float  # wt%
    Mn: float = 0.0  # wt%
    Ni: float = 0.0  # wt%
    Cr: float = 0.0  # wt%
    Mo: float = 0.0  # wt%

    def __post_init__(self) -> None:
        for element, value in (
            ("C", self.C),
            ("Mn", self.Mn),
            ("Ni", self.Ni),
            ("Cr", self.Cr),
            ("Mo", self.Mo),
        ):
            if not 0.0 <= value <= 5.0:
                raise ValueError(
                    f"{element}={value} wt% outside the 0-5 wt% guard; "
                    "check that compositions are wt%, not at%"
                )
        if not 0.05 <= self.C <= 1.2:
            raise ValueError("Andrews Ms expression requires 0.05-1.2 wt% C")
        if self.C + self.Mn + self.Ni + self.Cr + self.Mo >= 20.0:
            raise ValueError("alloying sum >= 20 wt%; check wt% versus at% units")


def ms_celsius(steel: Steel) -> float:
    """Andrews empirical martensite-start temperature in °C.

    Ms = 539 - 423*C - 30.4*Mn - 17.7*Ni - 12.1*Cr - 7.5*Mo
    with every composition term in wt%. Bibliographic reference:
    Andrews (1965), J. Iron Steel Inst. 203, 721-727.
    """
    return (
        539.0
        - 423.0 * steel.C
        - 30.4 * steel.Mn
        - 17.7 * steel.Ni
        - 12.1 * steel.Cr
        - 7.5 * steel.Mo
    )


def jmak_rate(temp_c: float, k0_per_s: float, q_j_mol: float) -> float:
    """Arrhenius JMAK rate constant ``k(T)`` in 1/s at ``temp_c`` in °C."""
    temp_k = temp_c + KELVIN_OFFSET
    if temp_k <= 0.0:
        raise ValueError("temperature must be above absolute zero")
    return k0_per_s * math.exp(-q_j_mol / (R_GAS_J_MOL_K * temp_k))


def jmak_isothermal(time_s: float, k_per_s: float, n: float) -> float:
    """Isothermal JMAK fraction ``X = 1 - exp(-(k t)^n)`` in [0, 1]."""
    if time_s < 0.0:
        raise ValueError("time must be non-negative")
    if k_per_s < 0.0 or n <= 0.0:
        raise ValueError("k must be non-negative and Avrami exponent n positive")
    return 1.0 - math.exp(-((k_per_s * time_s) ** n))


@dataclass
class AdditiveJMAK:
    """Scheil-style additive JMAK accumulator for a non-isothermal path.

    The state variable is an equivalent isothermal time at a reference
    temperature: ``tau = integral [k(T(t)) / k_ref] dt``. The fraction is then
    ``X = 1 - exp(-(k_ref * tau)^n)``, which reduces exactly to the isothermal
    JMAK law when ``T`` is constant. This additive-rule approximation neglects
    incubation transients. Accumulation is gated to ``Ms <= T <= Ae1``;
    outside that window no diffusional product forms in this surrogate.
    """

    n: float = JMAK_N
    k0_per_s: float = JMAK_K0_PER_S
    q_j_mol: float = JMAK_Q_J_MOL
    ms_c: float = 0.0
    virtual_time_s: float = 0.0
    reference_temp_c: float = 650.0

    @property
    def k_ref_per_s(self) -> float:
        """Reference rate constant in 1/s at ``reference_temp_c`` in °C."""
        return jmak_rate(self.reference_temp_c, self.k0_per_s, self.q_j_mol)

    def advance(self, temp_c: float, dt_s: float, ms_c: float | None = None) -> None:
        if dt_s < 0.0:
            raise ValueError("time step must be non-negative")
        if ms_c is not None:
            self.ms_c = ms_c
        if self.ms_c <= temp_c <= AE1_C:
            rate = jmak_rate(temp_c, self.k0_per_s, self.q_j_mol)
            self.virtual_time_s += (rate / self.k_ref_per_s) * dt_s

    @property
    def fraction(self) -> float:
        """Transformed fraction in [0, 1] from the equivalent time."""
        return jmak_isothermal(self.virtual_time_s, self.k_ref_per_s, self.n)


def km_martensite_fraction(
    temp_c: float,
    ms_c: float,
    alpha_per_c: float = KM_ALPHA_PER_C,
    austenite_available: float = 1.0,
) -> float:
    """New martensite as a whole-specimen volume fraction.

    The K-M fraction of the austenite available at Ms is
    ``1 - exp(-alpha * (Ms - T))`` for ``T < Ms`` (zero otherwise);
    multiplying by ``austenite_available`` puts the result on the
    whole-specimen basis so phase fractions sum to one. ``alpha`` is in
    1/°C and ``Ms - T`` is in °C. Reference: Koistinen & Marburger,
    Acta Metall. 7 (1959) 59-60, doi:10.1016/0001-6160(59)90170-1.
    """
    if alpha_per_c <= 0.0:
        raise ValueError("alpha must be positive")
    if not 0.0 <= austenite_available <= 1.0:
        raise ValueError("austenite_available must be a fraction in [0, 1]")
    undercooling_c = ms_c - temp_c
    if undercooling_c <= 0.0:
        return 0.0
    return austenite_available * (1.0 - math.exp(-alpha_per_c * undercooling_c))


def hardness_hv(
    c_wt_pct: float,
    f_martensite: float,
    f_diffusional: float,
    f_retained: float,
) -> float:
    """Illustrative Vickers hardness mixture rule (HV).

    H_M = 150 + 800*C, H_P = 80 + 250*C (C in wt%), H_gamma = 250 HV;
    coefficients are surrogate assumptions, not measured data.
    """
    total = f_martensite + f_diffusional + f_retained
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"phase fractions sum to {total:.8f}, expected 1")
    if min(f_martensite, f_diffusional, f_retained) < -1e-9:
        raise ValueError("phase fractions must be non-negative")
    h_martensite = 150.0 + 800.0 * c_wt_pct
    h_diffusional = 80.0 + 250.0 * c_wt_pct
    h_retained = 250.0
    return (
        f_martensite * h_martensite
        + f_diffusional * h_diffusional
        + f_retained * h_retained
    )
