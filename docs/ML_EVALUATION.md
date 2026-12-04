# Offline ML evaluation

## Source and reproduction

SpaPhish v5 was authored by Lázaro Bustio-Martínez and colleagues. The dataset contains anonymized Spanish phishing and legitimate messages, with labels from multiple annotators. The dataset is released under CC BY 4.0. This repository publishes derived aggregate measurements. Raw messages and feature vocabularies stay local. [Dataset and license](https://data.mendeley.com/datasets/hz2d6gz7pc/5) · [Research article](https://pmc.ncbi.nlm.nih.gov/articles/PMC13273897/)

Download **Spaphish dataset - DiB.csv** from the version 5 publisher page to `data/spaphish-v5.csv`. The converter verifies SHA-256 `656b2245d58da72d640680e5c2a168673a130b38607f2a427c773bbb167e995e` before processing it. Run these commands from the backend directory.

```sh
uv sync --locked --group ml
uv run --locked --group ml python -m detector.spaphish ../data/spaphish-v5.csv ../data/spaphish-training.csv
uv run --locked --group ml python -m detector.train ../data/spaphish-training.csv --dataset-version doi:10.17632/hz2d6gz7pc.5 --license CC-BY-4.0 --temporal --output ../experiments/spaphish-v5
```

For other licensed data, supply a UTF-8 CSV with `text,label,group` and document provenance, license, and grouping. The default split uses seed 42 and stratified group folds. Assign entire sources, campaigns or domains to the same group when that metadata is available. The temporal mode requires sortable period labels and reserves the two most recent groups for validation and test.

The converter keeps subject and body, derives year from the date, and excludes 24 undated rows. The training pipeline caps text at 8,000 characters, fingerprints NFKC/case/whitespace-normalized text with links and digit runs replaced, keeps one representative per fingerprint, and drops conflicting labels. Fingerprints never span splits. Grouping by year still permits related templates across years. Source and campaign metadata are unavailable to this experiment. The TF-IDF vocabulary and inverse document frequencies are fit on training only. Logistic regression uses balanced class weights. For each approach, validation picks the threshold minimizing 1 unit per false positive and 3 per false negative, with ties favoring the higher threshold. The combined score is 80% ML score and 20% clipped rule points divided by five.

The aggregate `evaluation.json` tracks the dataset hash, seed, dependency and method versions, split counts, cutoffs, confusion matrices and calibration diagnostics. `research-model.json` contains only structured parameters. With its independently verified expected checksum, run `uv run --locked --group ml python -m detector.research_model <artifact> --sha256 <digest>` and pass a bounded message on stdin. This outputs a decision margin. Keep both dataset and artifact in local ignored directories.

## Held-out results

The checked-in report records the observed 478-message chronological test partition, with 390 positive labels. Training contained 93 positives out of 565 messages and validation contained 179 out of 283. These prevalence differences matter for both thresholds and calibration.

| Method | Precision | Recall | F1 | Average precision | TN / FP / FN / TP |
|---|---:|---:|---:|---:|---:|
| Rules at validation threshold | 0.816 | 1.000 | 0.899 | 0.811 | 0 / 88 / 0 / 390 |
| TF-IDF + logistic regression | 0.949 | 0.915 | 0.932 | 0.986 | 69 / 19 / 33 / 357 |
| Combined | 0.897 | 0.956 | 0.926 | 0.986 | 45 / 43 / 17 / 373 |

The cost-selected rules threshold was zero on the Spanish benchmark, so that comparator labeled every example positive. The deployed rule bands use their own explicit point cutoffs. Average precision uses the step-wise summary of the precision–recall curve. The uncalibrated text model’s Brier score was 0.191. The fixed training-prevalence baseline scored 0.574 under the shifted test prevalence. The reliability bins in the report describe calibration errors, and this single source does not establish useful calibration for public traffic.

ML is available for offline research. Public inference remains disabled until representative cross-source, multilingual and channel-specific validation supports a calibrated decision. Related campaigns, redaction artifacts, changing prevalence, evasive wording, and novel scams can affect generalization. [Machine-readable evaluation](spaphish-v5-evaluation.json)
