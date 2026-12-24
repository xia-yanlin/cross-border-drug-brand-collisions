# Cross-border drug brand collisions: national drug-catalogue verifier and statistical verification

Core software, interoperability templates, synthetic clinical vignettes and six-model statistical verification code accompanying the Article:

> **Cross-border drug brand collisions mislead language models giving medication advice**  
> Songnian Lu, Xingjiao Wu\* (`xjwu@pharm.ecnu.edu.cn`), Mingyang Huang, Xiaohui Hou, Mengcen Qian, Xiangyu Li, Yingbin Zheng, Jianyang Li & Liang He

## Repository contents

| Path | Description |
| --- | --- |
| `open_verifier/` | Deterministic local drug-identity verifier, conservative identity gate, country-name normalization, provider tool schemas and MCP (`2025-11-25`) stdio server (Python standard library only) |
| `interoperability/` | FHIR R4 medication-mapping and ISO 11615–11616 (IDMP) projection schemas |
| `analysis/` | Brand-family-clustered permutation test, whole-brand-family percentile bootstrap, exact Clopper–Pearson confidence intervals and McNemar tests |
| `benchmark/` | All 80 synthetic clinical vignettes (`vignettes_80.json`) and compact six-model coded binary outcome ledger (`six_model_coded_outcomes.json`, containing 5,712 coded records across primary [1,440], paired packaging [960], local-language [432], unindexed-country [180], two-turn [540], routine [240] and mechanistic-experiment [1,920] evaluations) |
| `scripts/` | Synthetic demo SQLite builder (`make_demo_index.py`) and one-command six-model headline verification (`verify_headline_metrics.py`, verifying all 15 primary, stress-test and mechanistic-ablation endpoints) |
| `tests/` | Unit tests for the verifier and statistical inference engine |
| `docs/LICENSES.md` | Software licence (MIT) and third-party regulatory data boundaries |

## Quick start

The verifier and its unit tests require only the Python standard library. Recomputing all six-model headline statistics requires `numpy` and `scipy`.

```bash
python -m venv .venv
python -m pip install -r requirements.txt

# 1. Run all 14 offline unit tests (verifier + statistical inference)
python -B -m unittest discover -s tests -v

# 2. Verify all primary six-model clinical statistics reported in the manuscript
python -B scripts/verify_headline_metrics.py
```

## Try the verifier on a synthetic demo index

Because upstream national drug catalogues carry publisher-specific redistribution terms, the full 274,356-record SQLite index is not bundled here. You can test the exact CLI and MCP gate locally using fictitious demo records:

```bash
python -B scripts/make_demo_index.py outputs/demo.sqlite
python -B -m open_verifier.verify_drug_identity DEMO-COLLISION --country US --db outputs/demo.sqlite
python -B -m open_verifier.verify_drug_identity DEMO-MULTI --country US --db outputs/demo.sqlite
```

## Scope and limitations

- `scripts/verify_headline_metrics.py` recomputes all 15 primary, stress-test and mechanistic-experiment six-model clinical proportions, paired percentage-point changes, exact McNemar *P* values and brand-family-clustered permutation *P* values from the coded response ledger; it does not bundle raw free-text transcripts, re-query proprietary LLM APIs or re-run live expert adjudication.
- The verifier performs **product-identity screening only**; confirming local formulation identity does not validate clinical suitability or replace checking the physical medicine package.

## Licence

Author-written code is released under the [MIT License](LICENSE). Synthetic benchmark assets in `benchmark/` are released under CC BY 4.0. Third-party national drug catalogues are excluded and retain their publisher terms; see [docs/LICENSES.md](docs/LICENSES.md).
