# Offline evaluation

## ML v2 transfer experiment

**Inference NO-GO.** The fixed comparison evaluated word TF-IDF with logistic regression, character TF-IDF with logistic regression, and character TF-IDF with linear SVM. The three candidates trained on the same 565 Spanish email examples. A 141-row 2024 subset fit sigmoid calibration and a disjoint 142-row subset selected the candidate and decision thresholds. The SVM won on selection average precision (0.991). Thresholds and abstention policy were frozen before scoring the reused Spanish 2025 holdout and external sets. [Protocol and release gates](ML_V2_PROTOCOL.md) · [Full aggregate results](evaluation-ml-v2.json)

| Evaluation set | Word LR F1 | Character LR F1 | Character SVM F1 |
|---|---:|---:|---:|
| Spanish email, 2025 | 0.932 | 0.926 | 0.919 |
| Original English email | 0.551 | 0.409 | 0.468 |
| Generated English email | 0.751 | 0.711 | 0.677 |
| MeAJOR English email label proxy, 6,000 sampled | 0.526 | 0.427 | 0.244 |
| UCI English SMS spam proxy | 0.202 | 0.214 | 0.164 |
| Synthetic Hindi SMS | 0.595 | 0.615 | 0.466 |

The SVM reached 0.990 average precision on Spanish email, but effective recall after abstention was 0.792 and ten-bin calibration error was 0.115. Both missed the release gates. The same SVM reached 0.286 average precision on original English email. Transfer issues include a large change in class prevalence, source and channel changes, and non-equivalent labels. The experiment cannot isolate each factor's causal effect. Character features improved some SMS stress-test results, but the shortfall on real transfer and the lack of representative two-class holdouts prevent scope approval.

Agarwal et al. published the IMC 2025 corpus of smishing reports collected from public forums under CC BY 4.0. The pipeline verifies the pinned publisher CSV SHA-256, uses original text and publisher language labels, and discards metadata, translations and any normalized fingerprint seen in SpaPhish. The corpus is positive-only and subject to reporting and collection bias. After deduplication the selected SVM had 73.4% recall on 15,433 English positives and 53.4% on 161 Hindi positives. Counting abstained positives as misses reduced recall to 42.9% and 5.6%, respectively. Coverage was 49.4% and 14.3%. These rows cannot measure accuracy, precision or calibration. A matched legitimate comparison set remains unavailable. [Pinned IMC dataset and license](https://github.com/reportsmishing/Smishing-Dataset-IMC25/tree/a6175560b57387199871e51fbef6bc523d2516b4) · [Paper](https://doi.org/10.1145/3730567.3764431)

To reproduce, prepare the ignored inputs listed below and save the pinned IMC publisher file `dataset/final_dataset_output.csv` as `data/imc-smishing.csv`. Run from `backend`:

```sh
uv run --locked --group ml python -m detector.evaluate_v2 --data ../data --output ../experiments/ml-v2
```

The output includes aggregate metrics and an unapproved candidate with an empty scope list. Raw datasets and candidate artifacts remain outside Git. The standalone inference module is disabled unless `SIGNAL_CHECK_ML_INFERENCE=1`. An enabled operator must supply `SIGNAL_CHECK_ML_ARTIFACT` and an independently trusted `SIGNAL_CHECK_ML_SHA256`. Missing or invalid artifact configuration fails closed. Even with valid integrity, an unapproved scope, low vocabulary coverage or uncertainty returns an abstention without a probability. The public API and container do not call this module.

## Baseline evaluation

## Provenance and leakage controls

Train on SpaPhish v5, an anonymized Spanish email corpus annotated by multiple reviewers and licensed CC BY 4.0. The converter verifies the publisher CSV SHA-256, keeps subject and body, and uses only the message year for chronological splitting. It excludes 24 undated rows. The training pipeline limits input to 8,000 characters, normalizes case, Unicode and whitespace in fingerprints, and replaces URL and standalone digit runs before deduplicating. Conflicting labels are discarded. When a duplicate appears in multiple periods, its earliest recorded copy is retained. This catches exact and some template variants. Campaign-level near duplicates, source-correlated signals, and redaction artifacts may remain. [SpaPhish dataset](https://data.mendeley.com/datasets/hz2d6gz7pc/5) · [Research article](https://pmc.ncbi.nlm.nih.gov/articles/PMC13273897/)

| Split | Period | Positive / total |
|---|---|---:|
| Training | Through 2023 | 93 / 565 |
| Validation | 2024 | 179 / 283 |
| Held-out test | 2025 | 390 / 478 |

Only training rows fit TF-IDF and balanced logistic regression. Validation selects the threshold for each tuned method with false-positive cost 1 and false-negative cost 3, breaking ties toward the higher threshold. The combined score is 80% ML and 20% clipped rule points. The two deployed comparators classify High and Review-or-High using the exact serving thresholds. Their average precision is the same within a corpus because ranking still uses the same underlying rule points. No external corpus updates the model or tunes thresholds. Records sharing fingerprints with any SpaPhish split are excluded from external evaluation.

## Independent corpora

| Corpus | License and target | Retained positives / total | Interpretation |
|---|---|---:|---|
| Phishing Validation Emails v3, original subset | CC BY 4.0, English email phishing label | 19 / 93 | Small author-sourced sample. Provenance depends on the publisher's record-level companion metadata. |
| Phishing Validation Emails v3, generated subset | CC BY 4.0, English template-generated email phishing label | 977 / 1,900 | Template patterns can make a detector appear unusually accurate. Evaluated separately from original messages. |
| MeAJOR English-only | CC BY 4.0, publisher's binary email labels | 42,023 / 99,054 | Preprocessed and anonymized. Upstream sources include TREC spam corpora. Treat the aggregate labels as a proxy for phishing, with source-dependent noise. |
| UCI SMS Spam Collection | CC BY 4.0, English SMS spam versus ham | 622 / 5,139 | Older spam proxy with no verified phishing-only labels. |
| Indian Multilingual Scam & Ham SMS, Hindi subset | MIT publisher tag, synthetic Hindi scam versus ham | 272 / 613 | A synthetic stress test. Deduplication changed the original balanced 500/500 label mix. Template identifiers and representative native production data are unavailable. |

The real Hindi SMS candidate on IEEE DataPort requires subscription access and currently lists no downloadable files. No representative real Hindi benchmark is available in this review. [English validation v3](https://zenodo.org/records/23954793) · [MeAJOR](https://zenodo.org/records/18471483) · [UCI SMS](https://archive.ics.uci.edu/dataset/228/sms+spam+collection) · [Synthetic Hindi source](https://huggingface.co/datasets/anmolshrivastav/scam_ham_india_14_languages/tree/34e2c413aefd2e8f2a6e93177a155f29733290a5) · [IEEE Hindi candidate](https://ieee-dataport.org/documents/spam-sms-hindi-language)

## Results

F1 at fixed decision thresholds. Precision, recall, average precision, confusion matrices with rows by true class and columns by predicted class, Brier scores and reliability bins are available in the [aggregate report](evaluation-v2.json).

| Corpus | Tuned rules | Deployed High | Deployed Review+ | Text ML | Combined |
|---|---:|---:|---:|---:|---:|
| SpaPhish 2025 | 0.899 | 0.000 | 0.091 | 0.932 | 0.926 |
| English original | 0.339 | 0.100 | 0.812 | 0.551 | 0.339 |
| English generated | 0.679 | 0.137 | 0.928 | 0.751 | 0.679 |
| MeAJOR English proxy | 0.596 | 0.004 | 0.215 | 0.520 | 0.599 |
| UCI English SMS spam proxy | 0.216 | 0.000 | 0.187 | 0.202 | 0.218 |
| Synthetic Hindi SMS | 0.615 | 0.000 | 0.485 | 0.595 | 0.620 |

The tuned rules threshold is zero, so it flags every example. The deployed High cutoff flagged **zero of 390 positive Spanish emails**. Text ML reached 0.986 average precision on that Spanish split, 0.832 on the small original English subset, 0.529 on MeAJOR, 0.135 on the UCI spam proxy, and 0.488 on synthetic Hindi. The combined score reached 0.679 average precision on synthetic Hindi, but its fixed decision threshold mislabeled almost every negative. Model calibration diagnostics vary by corpus and are confounded by prevalence and label shifts. Across the three SpaPhish splits, positive prevalence shifts from 16.5% to 63.3% to 81.6%. Model inference and confidence stay disabled.

## Reproduce

Download the original publisher files into the ignored `data/` directory. Use the exact version linked above. Use `Spaphish dataset - DiB.csv` as `spaphish-v5.csv`, the UCI ZIP as `uci-sms.zip`, MeAJOR's CSV as `meajor.csv`, the English validation dataset and its companion metadata as `english-validation.csv` and `english-validation-metadata.csv`, and the pinned Hindi publisher's combined CSV as `indic-sms.csv`. Converters verify the byte-level SHA-256 before processing. Keep raw text and learned vocabularies local.

From the backend directory:

```sh
uv sync --locked --group ml
uv run --locked --group ml python -m detector.spaphish ../data/spaphish-v5.csv ../data/spaphish-training-v2.csv
uv run --locked --group ml python -m detector.independent_data sms ../data/uci-sms.zip ../data/sms-eval.csv
uv run --locked --group ml python -m detector.independent_data meajor ../data/meajor.csv ../data/meajor-eval.csv
uv run --locked --group ml python -m detector.independent_data english-original ../data/english-validation.csv ../data/english-original.csv --metadata ../data/english-validation-metadata.csv
uv run --locked --group ml python -m detector.independent_data english-generated ../data/english-validation.csv ../data/english-generated.csv --metadata ../data/english-validation-metadata.csv
uv run --locked --group ml python -m detector.independent_data hindi ../data/indic-sms.csv ../data/hindi-eval.csv
uv run --locked --group ml python -m detector.train ../data/spaphish-training-v2.csv --dataset-version doi:10.17632/hz2d6gz7pc.5 --license CC-BY-4.0 --temporal --output ../experiments/review-sms --external ../data/sms-eval.csv --external-version doi:10.24432/C5CC84 --external-license CC-BY-4.0 --external-target spam_proxy
```

Repeat the last command with the external path, version, license and target listed in the aggregate JSON. The local CLI can inspect an artifact's model margin with `python -m detector.research_model <artifact> --sha256 <independently verified digest>` using the ML dependency group. The earlier rules-1 evaluation is preserved separately. [Original Spanish report](spaphish-v5-evaluation.json)
