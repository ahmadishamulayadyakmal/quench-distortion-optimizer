Moved to https://github.com/ahmadishamulayadyakmal/steel-process-simulation/tree/main/quench

# Quench distortion and cracking of large forgings (C10)

## Industrial problem

Water quenching of large forged blocks and high-alloy tool steel creates
thermal gradients, residual stress, distortion and cracks; a wrong quench
schedule scraps an expensive part. The question addressed here is a small
one: for a 4140-like slab, does a deterministic surrogate predict a usable
distortion-vs-hardness trade-off across quench-medium strength and bath
temperature?

## Data (no plant data)

The Python package uses no data files at all: material properties, kinetic
coefficients and the design grid are explicit constants in the source, and
every reported number is recomputed by running `python -m quenchopt.study`.
Analytical relationships are literature-based (R26, K-M, Andrews); the
published 0.5 mm plant distortion and crack benchmarks (Y2R07/Y2R08) are
**external literature only** and are not digitised, fitted or reproduced
here.

> No plant or proprietary data are held. Compositions are in **wt%** and
> temperatures in **°C** everywhere; no at%-to-wt% conversion is attempted.

## Quick start

From the repository root, using a repo-local virtual environment:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Windows
# .venv/bin/python -m pip install -r requirements.txt     # Linux/macOS
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m quenchopt.study
```

The study writes `results/pareto.csv` and `results/summary.json`. Runtime is
about 4.5 s for 60 designs on the author's machine (Windows 11, AMD64,
32 logical CPUs); the test suite takes about 12 s. CI uses Python 3.11 and
the same pinned `pytest==9.2.0`.

## Method

1. **Thermal surrogate.** 1-D finite-volume slab, 25 mm half-thickness,
   21 control volumes, constant representative properties (rho = 7850 kg/m³,
   cp = 600 J/kg/K, k = 45 W/m/K), surface convection
   `h = 1000...18000 W/m²/K`, bath `20...80 °C`, austenitising at 850 °C.
   The explicit step is half the linear stability limit; a 41-node rerun is
   used for the convergence check.
2. **Kinetics.** Diffusional fraction from an additive (Scheil-style) JMAK
   law `X = 1 - exp(-(k(T) t_eq)^n)` with `k(T) = k0 exp(-Q/(R T_K))`,
   `k0 = 1.0e6 1/s`, `Q = 130 kJ/mol`, `n = 2`, `T_K` in kelvin. Below Ms,
   martensite is `f_M = (1-X) [1 - exp(-0.011 (Ms - T))]` with `Ms` from
   Andrews (wt%) and `T` in °C (`0.011` has units 1/°C). Both calibrations
   are illustrative surrogate coefficients, not fitted measurements.
3. **Outputs.** Volume-averaged hardness `HV` from a martensite / diffusional
   / retained-austenite mixture rule (`H_M = 150 + 800*C` HV with `C` in
   wt%). Distortion proxy in **mm over a 100 mm gauge length** = thermal bow
   `alpha_th * ΔT / half_thickness` plus transformation-strain bow from the
   surface/core martensite mismatch (0.8 vol% expansion assumption).
4. **Study.** Deterministic 5 × 4 × 3 grid (h, bath, carbon 0.30/0.40/0.50
   wt%), non-dominated sorting for minimum distortion / maximum hardness,
   and a knee point closest to the ideal. A +10% one-at-a-time elasticity
   around the baseline is reported as local **association**, not causation
   and not SHAP.

## Tool chain

Python standard library only (no NumPy, no solver dependencies) plus pytest
for tests. Implemented: JMAK / Koistinen–Marburger kinetics, 1-D thermal
finite volumes, hardness mixture, distortion proxy, Pareto front, OAT
sensitivity. **Not implemented:** Oyane damage, stress/plasticity FEM,
crack-location prediction and mesh-converged residual stress; those parts of
the original plan are deliberately out of scope for this case.

## Results (computed locally)

Baseline = conventional water quench, `h = 10000 W/m²/K`, bath `20 °C`,
`C = 0.40 wt%`, 25 mm half-thickness. Knee point = `h = 3000 W/m²/K`,
bath `20 °C`, `C = 0.50 wt%`.

| Quantity | Baseline | Pareto knee | Delta |
|---|---:|---:|---:|
| Distortion proxy (mm / 100 mm gauge) | 0.3802 | 0.2779 | -0.1023 mm (-26.9%) |
| Hardness, volume average (HV) | 419.8 | 396.8 | -23.0 HV (-5.5%) |
| Mean martensite fraction (volume) | 0.820 | 0.551 | -0.269 |
| Core cooling rate 700→500 °C (°C/s) | 15.25 | 9.06 | -6.19 |

The non-dominated front has **19 of 60** designs, spanning 0.0998–0.4252 mm
distortion proxy and 208.3–496.6 HV. The knee buys a 26.9% lower distortion
proxy at a 5.5% hardness cost. Importantly, **8 front designs strictly
dominate the baseline** — for example `h = 6000 W/m²/K`, bath `20 °C`,
`C = 0.50 wt%` gives 0.3351 mm (-11.9% vs baseline) **and** 462.3 HV (+10.1%
vs baseline), so the trade-off is avoidable within this surrogate by changing
carbon as well as quench severity. Full rows with units are in
`results/pareto.csv`; machine-readable summary in `results/summary.json`;
verification detail in `docs/results.md`.

## Journal references

- **R26** — JMAK kinetics: Avrami, *J. Chem. Phys.* 7 (1939) 1103,
  [doi:10.1063/1.1750380](https://doi.org/10.1063/1.1750380); Johnson & Mehl,
  *Trans. AIME* 135 (1939) 416; Kolmogorov, *Izv. Akad. Nauk SSSR* 3 (1937) 355
  (compound: 2 papers).
- **K-M** — Koistinen & Marburger, *Acta Metall.* 7 (1959) 59–60,
  [doi:10.1016/0001-6160(59)90170-1](https://doi.org/10.1016/0001-6160(59)90170-1);
  0.011 1/°C coefficient also reproduced by
  [Cambridge MAP_STEEL_MART2](https://brearley.msm.cam.ac.uk/map/steel/subs/mart2-b.html).
- **Ms** — Andrews, *J. Iron Steel Inst.* 203 (1965) 721–727; wt% expression
  reproduced at [this open page](https://novasolver.jp/zh/tools/heat-treatment.html).
- **Y2R07** ([DOI](https://doi.org/10.1016/j.jmapro.2020.08.042)) — quench-distortion FEM and the external 0.5 mm plant result.
- **Y2R08** ([DOI](https://doi.org/10.1016/j.engfailanal.2025.110269)) — Oyane damage criterion and V-notch crack-location benchmark.

## Validation & claims

- Code verification against analytical solutions: isothermal JMAK (14 tests
  total pass); K-M at 100 °C undercooling gives 66.7% of available austenite;
  Andrews Ms for 0.40C-0.90Mn-0.95Cr-0.20Mo wt% is 329.445 °C.
- Thermal peak-gradient convergence: 21 vs 41 nodes differ by **0.049%**
  (576.61 vs 576.33 °C).
- Surrogate outputs are internally consistent and recomputed from source;
  the Pareto front is checked for non-dominance in tests.
- No validation against plant measurements is claimed; the external 0.5 mm
  result from Y2R07 is literature context only.

## Limitations

- **B-level disclaimer.** This is a screening surrogate, not a certified
  quench design or life prediction. The distortion number is a geometric bow
  proxy over a 100 mm gauge length, not a measured plant distortion; there is
  **no claim** of matching the external 0.5 mm plant result.
- No stress, plasticity, transformation-plasticity under load, or damage
  field is solved. Constant thermal properties and the omission of bainite
  are known model failures for lower-alloy or slower-quench conditions.
- JMAK coefficients, hardness mixture and transformation strain are
  illustrative, not fitted to measured CCT or hardness data; absolute HV
  values are screening estimates.
- OAT elasticities are local associations only; they are not SHAP values and
  do not establish causality. Crack-location/Oyane claims from the original
  plan are not implemented here.

## Repository layout

- `src/quenchopt/` — kinetics, thermal solver, surrogate and study CLI.
- `tests/` — 14 physics/parser/data-integrity tests.
- `results/` — generated `pareto.csv` and `summary.json` (60 designs).
- `docs/results.md` — computed verification and results detail.
- `docs/model_card.md`, `docs/vv_template.md` — reporting templates.
- `.github/workflows/ci.yml` — installs requirements and runs `pytest -q`.

All artefacts are written in English. Only open literature and synthetic
inputs are used; no plant or proprietary data are included.
