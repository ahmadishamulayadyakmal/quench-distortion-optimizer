# Results and verification detail (C10)

All numbers below were computed locally by
`.venv/Scripts/python -m quenchopt.study` and
`.venv/Scripts/python -m pytest -q` on Windows 11 (AMD64, 32 logical CPUs),
Python 3.13.14, pytest 9.2.0. No plant data were used. Units are explicit:
h in W/m²/K, bath and Ms in °C, composition in wt%, distortion in mm over a
100 mm gauge length, hardness in HV.

## 1. Code verification

| Check | Computed | Reference / exact value | Error | Pass |
|---|---:|---:|---:|---|
| Isothermal JMAK, k=0.05 1/s, n=2, t=20 s | 0.6321205588 | 1-exp(-1) = 0.6321205588 | <1e-12 | yes |
| Additive JMAK, 200 × 0.1 s at constant T | 0.6321205588 | isothermal closed form | <1e-12 | yes |
| K-M, Ms-T = 100 °C, alpha=0.011 1/°C | 0.667829 | 1-exp(-1.1) = 0.667829 | <1e-12 | yes |
| Andrews Ms, 0.40C-0.90Mn-0.95Cr-0.20Mo wt% | 329.445 °C | hand evaluation of Andrews expression | <1e-12 | yes |
| Thermal peak ΔT, 21 nodes | 576.610 °C | 41-node fine grid: 576.328 °C | 0.049% | yes |
| Explicit time step, h=18000 W/m²/K | 0.031997 s | half the stability limit | exact | yes |

The JMAK and K-M references are analytical/literature expressions (see
README "Journal references"). The convergence check compares the same slab
with 21 and 41 control volumes; both use the same stability-capped step and
report the maximum surface-to-core temperature difference.

## 2. Pareto study

Deterministic grid: h ∈ {1000, 3000, 6000, 10000, 18000} W/m²/K,
bath ∈ {20, 40, 60, 80} °C, C ∈ {0.30, 0.40, 0.50} wt% (60 designs).
Objectives: minimise distortion proxy, maximise volume-average hardness.

| Quantity | Baseline (h=10000, bath=20, C=0.40) | Pareto knee (h=3000, bath=20, C=0.50) |
|---|---:|---:|
| Distortion proxy (mm / 100 mm gauge) | 0.380217 | 0.277884 |
| Thermal bow component (mm) | 0.345966 | 0.209210 |
| Transformation-bow component (mm) | 0.034251 | 0.068674 |
| Hardness (HV, volume average) | 419.805 | 396.787 |
| Mean martensite fraction (volume) | 0.820 | 0.551 |
| Mean retained austenite fraction (volume) | 0.028645 | 0.037350 |
| Core cooling rate 700→500 °C (°C/s) | 15.245 | 9.059 |

Knee delta: -0.102333 mm (-26.914%), -23.018 HV (-5.483%).
Front size: 19/60; front spans 0.0998–0.4252 mm and 208.3–496.6 HV.
Eight front designs strictly dominate the baseline (both lower distortion and
higher hardness). One example: h=6000 W/m²/K, bath=20 °C, C=0.50 wt% gives
0.335056 mm (-11.9% vs baseline) and 462.296 HV (+10.1% vs baseline); this
shows the knee is a compromise choice, not the only improvement available.

## 3. One-at-a-time elasticity (+10% around baseline)

| Input | Relative change | Distortion elasticity | Hardness elasticity |
|---|---:|---:|---:|
| h (W/m²/K) | +10% | +0.222 | +0.055 |
| bath (°C) | +10% | -0.011 | -0.008 |
| C (wt%) | +10% | -0.006 | +0.626 |

These are local surrogate associations, not causal effects or SHAP values.

## 4. What was not tested

- No plant distortion measurement, crack map or residual-stress field was
  compared; the external 0.5 mm plant result (Y2R07) is literature context
  only and **not** reproduced here.
- Oyane damage, bainite kinetics, temperature-dependent properties and
  3-D geometry were out of scope.
- Hardness and JMAK coefficients are illustrative, so absolute HV values
  should not be used for certification.
