"""Quench distortion surrogate case study (C10).

All temperatures are in degrees Celsius, compositions in weight percent,
times in seconds, and fractions as volume fractions in [0, 1].
"""

from .kinetic import Steel, ms_celsius, jmak_isothermal, km_martensite_fraction
from .surrogate import QuenchDesign, DesignResult, evaluate

__version__ = "0.2.0"

__all__ = [
    "Steel",
    "ms_celsius",
    "jmak_isothermal",
    "km_martensite_fraction",
    "QuenchDesign",
    "DesignResult",
    "evaluate",
]
