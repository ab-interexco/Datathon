# How to reproduce run RUN-20261215-145947-reference-0bb2

Evidence version 1. Generated 2026-12-15T14:59:49+01:00.

## What a replay does

A replay reruns stages 1-4 (load, quality, detect, explain) from the saved input file in
`runs/RUN-20261215-145947-reference-0bb2/input/` and the saved settings in `runs/RUN-20261215-145947-reference-0bb2/config_snapshot/`, then compares
the alert IDs (must be identical) and scores (difference at most 1e-09).
The comparison is written as `replay_<new_run_id>.json` in this run folder and in the new run.

## Commands (Windows, from the project folder)

```bat
setup.bat
.venv\Scripts\python -m aegis verify RUN-20261215-145947-reference-0bb2
.venv\Scripts\python -m aegis replay RUN-20261215-145947-reference-0bb2
```

## Commands (Linux / macOS)

```sh
python -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m aegis verify RUN-20261215-145947-reference-0bb2
.venv/bin/python -m aegis replay RUN-20261215-145947-reference-0bb2
```

## Exact inputs of the run

| File | SHA-256 |
|---|---|
| `input/reference_v1.csv` | `b70be2084b4a7138c509305ac0e7f7565c0878400fc755bc323ad4d404e31603` |
| `config_snapshot/profile_bis_credit_v1.1.yaml` | `5185f43388a1ecb8f7442222435e607f6cac36417752e09294e3a82ca2249f15` |
| `config_snapshot/control_catalogue_v1.1.yaml` | `ccfa2843a2add4b13d68e30a4f955dfddb85c8d2fd9d30a1a93ca0351b470247` |
| `config_snapshot/evidence_checklist_v1.1.yaml` | `1556e99f5f47feb9388b3558cc9fd84f19534f5e13368d65749ff29d77cc391e` |
| `config_snapshot/matching_rule_v1.0.yaml` | `6f4f1a696135618b1008d45e3c86e7f6f129e0654e8dd2dfd4c82e3e7c4bffd7` |

## Software

- Python 3.12.10 (CPython), Windows-11-10.0.26300-SP0
- AEGIS 1.0.0, source fingerprint `de33135907f52527e7214fa8a340689002af029eba660d1eaf5028441de9d0df`
- Git commit: `98ae6bf59711fc1495e462f7bde2fcefcb74e8d9` (Branch v1.)
- Profile BIS-CREDIT v1.1, catalogue v1.1, checklist v1.1, matching rule v1.0
- Methods: M0 DQ-01 v1.0; DQ-02 v1.0; DQ-03 v1.0; DQ-04 v1.0; DQ-05 v1.0, M1 M1_RULES (DT-02 v1.0; DT-03 v1.0), M2 M2_ROBUST_Z v1.0, M3 M3_PELT v1.0, M4 M4_PEERS v1.0, M5 M5_IFOREST v1.0
- Random seed (profile): 42
- Full package list: `environment.json` (field `pip_freeze`); pinned versions: `requirements.txt`.

## Integrity

`python -m aegis verify RUN-20261215-145947-reference-0bb2` recomputes every SHA-256 of `evidence_v1/manifest.json` and lists
changed or missing files. Evidence is never overwritten: corrections create a new evidence version.
