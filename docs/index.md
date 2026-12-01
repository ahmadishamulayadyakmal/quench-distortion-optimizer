# Documentation index

- `README.md` — case overview, data policy, quick start, method, results and limitations.
- `CONTRIBUTING.md` — contribution flow and evidence standard.
- `docs/results.md` — computed verification checks and Pareto numbers with units.
- `docs/model_card.md` — model card template for trained models.
- `docs/vv_template.md` — verification and validation report template.
- `.github/workflows/ci.yml` — README hygiene check and `pytest -q`.

Source code is in `src/quenchopt/`; generated artefacts are in `results/`.
Reproduce every number with `python -m quenchopt.study` after installing
`requirements.txt` into the repo-local `.venv`.
