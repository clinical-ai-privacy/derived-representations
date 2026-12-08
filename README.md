# Synthetic record set, generator and checker for "A Method of Adaptive Anonymization of Medical Records Based on Derived Representations According to Recipients' Access Rights"

Zamroz, P., & Oleksyak, K. Article under review in *Electronics and Information Technologies*.

No real patient data. Every record is invented; every national identification number
(RNOKPP) is structurally well formed and deliberately fails its check digit, and the
generator prints how many pass (it must print 0).

## Contents

| file | what it is |
|---|---|
| `generate.py` | seeded generator (SEED 20260927) of the 12-patient set: layer 0 documents, layer 1 statements, layer 2 bindings, clinician questions, manifest of planted cases; option `--background N` adds N background patients with demographics only |
| `checks.py` | the six checks of the paper (Table 4); deterministic, no language model; writes `results.json` into the data directory |
| `deid.py` | identifier detection with GLiNER (`urchade/gliner_multi_pii-v1`) on the layer 0 documents; writes `out/deid.json` |
| `deid_perdoc.py` | the same measurement with hits recorded per document; writes `out/deid_perdoc.json` |
| `stats.py` | 95 % intervals for recall, precision and the share of documents whose patient name was found, by percentile bootstrap over patients (10,000 draws), and the per-patient table below |
| `vocab.uk.json` | Ukrainian vocabularies and templates: 12 ICD-10 diagnoses (4 stigmatised), 8 ATC drugs, 6 laboratory tests, 4 allergies, 4 study conclusions, names, streets, 6 localities, 2 institutions, document header and question templates |
| `out/` | the published set and the published outputs (`results.json`, `deid.json`, `deid_perdoc.json`) |
| `results/` | summaries of the background-cohort runs: `results-bg.json` (N = 100, 1000, 10000) and `robustness-bg.json` (20 further draws per N) |

`out/` layout: `documents/*.txt` (layer 0, one UTF-8 text file per document, Ukrainian),
`documents.jsonl` (document metadata with SHA-256), `statements.jsonl` (layer 1),
`bindings.jsonl` (layer 2: statement -> document and character span), `patients.jsonl`,
`questions.jsonl`, `manifest.json` (planted cases by name).

## Versions used for the paper
Apple M1 Pro, macOS 26.6, Python 3.9.6. `generate.py`, `checks.py` and `stats.py` use the
standard library only (also checked under Python 3.14.4). `deid.py` additionally used
gliner 0.2.26, torch 2.8.0, transformers 4.57.6 (`requirements.txt`; the full environment is
in `requirements-lock.txt`) and the model snapshot `urchade/gliner_multi_pii-v1`, revision
`1fcf13e85f4eef5394e1fcd406cf2ca9ea82351d`. Unlike the seeded checks, its exact figures are
tied to these versions.

## Reproduce

```sh
# 1. the 12-patient set and the six checks (seconds)
python3 generate.py --out fresh
python3 checks.py --data fresh
diff -r -x 'deid*.json' fresh out && echo identical    # byte-for-byte equal to the published set

# 2. checks 1 and 4 with background patients (N = 100, 1000, 10000; BG seed 20261207)
for n in 100 1000 10000; do
  python3 generate.py --background $n --out out-bg$n
  python3 checks.py --data out-bg$n
done
# robustness draws: add --bg-seed 20261208 ... 20261227

# 3. identifier detection (about 4-6 minutes on the machine above)
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python deid.py            # writes out/deid.json (overwrites the published copy)
.venv/bin/python deid_perdoc.py     # writes out/deid_perdoc.json
python3 stats.py                    # intervals over patients, per-patient table
```

Running `python3 generate.py` without `--out` regenerates `out/` in place (identical bytes).

## Background patients
`--background N` appends N patients after the core cohort, its records and its questions are
complete, using a separate random generator, so the 12 core patients and everything derived
from them are unchanged. They carry demographics and identifiers only (no statements,
documents or questions), drawn from the same distributions as the core patients: sex M/F with
probability 0.5, birth year uniform over 1948-1994, locality uniform over the six in the
vocabulary. Only the researcher channel (Check 1) and the Check 4 rule read them; the design
was fixed before the runs.

## Name detection per patient
A patient's name is the same string in all of their documents, so documents are not
independent and `stats.py` resamples patients. The twenty tuning documents belong to p-01
and p-02; p-02 also has nine held-out documents, so the split is not by patient.

| patient | documents | name found | part |
|---|---|---|---|
| p-01 | 13 | 9 | tuning |
| p-02 | 16 | 15 | tuning + held-out |
| p-03 | 15 | 10 | held-out |
| p-04 | 13 | 13 | held-out |
| p-05 | 14 | 3 | held-out |
| p-06 | 12 | 11 | held-out |
| p-07 | 13 | 5 | held-out |
| p-08 | 15 | 15 | held-out |
| p-09 | 18 | 2 | held-out |
| p-10 | 13 | 13 | held-out |
| p-11 | 17 | 10 | held-out |
| p-12 | 11 | 11 | held-out |

## Notes
- The reference implementation keeps all patients in one set of files, keyed by patient
  identifier; per-patient isolation, a protocol layer and a vector index are not implemented.
  Party representations (layer 3) are computed on request by functions in `checks.py`.
- Fixed since the paper's first submission: `generate.py` ordered the patients of questions
  q-11..q-13 by Python set iteration, which depends on PYTHONHASHSEED; it now follows the
  manifest's list order, which reproduces the published files for every hash seed. No count
  or check result depended on it.

## Licence
Code (`*.py`): MIT, see `LICENSE`. Synthetic data set (`out/`, `results/`) and vocabularies
(`vocab.uk.json`): CC BY 4.0, see `LICENSE-DATA`.
