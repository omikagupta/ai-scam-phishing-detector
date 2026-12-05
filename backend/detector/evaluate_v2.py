"""Run the frozen ML v2 research matrix; emit aggregate results and an unapproved artifact."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn import __version__ as sklearn_version
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.svm import LinearSVC

from detector.independent_data import verify
from detector.ml_inference import ANALYZERS, ARTIFACT_VERSION, Artifact, selective_mask
from detector.train import (
    SEED,
    calibration,
    dataset_digest,
    evaluate,
    fingerprint,
    load_records,
    select_threshold,
    split_records,
)

CANDIDATES = {
    "word_lr": ("word", LogisticRegression),
    "char_lr": ("char", LogisticRegression),
    "char_svm": ("char", LinearSVC),
}
CORPORA = {
    "english_original": ("english-original.csv", "en", "email", "phishing", None),
    "english_generated": ("english-generated.csv", "en", "email", "synthetic_phishing", None),
    "meajor": ("meajor-eval.csv", "en", "email", "spam_proxy", 6000),
    "uci_sms": ("sms-eval.csv", "en", "sms", "spam_proxy", None),
    "hindi": ("hindi-eval.csv", "hi", "sms", "synthetic_scam", None),
}
IMC_SHA = "1bbd1e9e82c3ea023112207b80da268a5c4a07d2353c2b0898360ab037fa9a64"


def records(path):
    return load_records(path, ",", "text", "label", "group", "1", "0")


def proportional_sample(rows, limit):
    if limit is None or len(rows) <= limit:
        return rows
    strata = defaultdict(list)
    for row in rows:  # Input arrives ordered by fingerprint.
        strata[(row[2], row[1])].append(row)
    quotas = {key: limit * len(group) / len(rows) for key, group in strata.items()}
    counts = {key: int(quota) for key, quota in quotas.items()}
    ranked = sorted(quotas, key=lambda key: (counts[key] - quotas[key], key))
    for key in ranked[: limit - sum(counts.values())]:
        counts[key] += 1
    return [row for key, group in sorted(strata.items()) for row in group[: counts[key]]]


def vocabulary_coverage(vectorizer, texts):
    analyzer = vectorizer.build_analyzer()
    vocabulary = vectorizer.vocabulary_.keys()
    coverage = []
    for text in texts:
        grams = set(analyzer(text))
        coverage.append(len(grams & vocabulary) / max(1, len(grams)))
    return np.asarray(coverage)


def report_scores(labels, probabilities, threshold, coverage):
    report = evaluate(labels, probabilities, threshold)
    diagnostics = calibration(labels, probabilities, labels.mean())
    bins = diagnostics["reliability_bins"]
    report["calibration"] = {
        "brier": diagnostics["brier_uncalibrated"],
        "brier_empirical_prior": diagnostics["brier_prevalence_baseline"],
        "ece_10": sum(x["count"] * abs(x["mean_score"] - x["observed_rate"]) for x in bins)
        / len(labels),
        "reliability_bins": bins,
    }
    keep = selective_mask(probabilities, coverage, threshold)
    accepted = probabilities[keep] >= threshold
    truth = labels[keep] == 1
    tp = int(np.count_nonzero(accepted & truth))
    positive_predictions = int(np.count_nonzero(accepted))
    retained_positive = int(truth.sum())
    report["selective"] = {
        "retained": int(keep.sum()),
        "coverage": float(keep.mean()),
        "precision": tp / positive_predictions if positive_predictions else None,
        "recall": tp / retained_positive if retained_positive else None,
        "effective_recall": tp / int(labels.sum()),
    }
    return report


def predicted(model, calibrator, texts):
    margins = model.decision_function(texts).reshape(-1, 1)
    return calibrator.predict_proba(margins)[:, 1]


def positive_only_slices(path, excluded):
    verify(path, IMC_SHA)
    languages = {"English": "en", "Hindi": "hi", "Spanish": "es"}
    groups = {language: {} for language in languages.values()}
    totals = dict.fromkeys(groups, 0)
    overlap = {language: set() for language in groups}
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            language = languages.get(row["language"])
            text = row["text"].strip()[:8000]
            if language is None or not text:
                continue
            totals[language] += 1
            key = fingerprint(text)
            if key in excluded:
                overlap[language].add(key)
            else:
                groups[language].setdefault(key, text)
    return {
        f"imc_{language}": (
            [rows[key] for key in sorted(rows)],
            {
                "language": language,
                "channel": "sms",
                "target": "reported_smishing_positive_only",
                "raw_nonempty_rows": totals[language],
                "rows": len(rows),
                "positive": len(rows),
                "cross_corpus_overlap_removed": len(overlap[language]),
                "sha256": IMC_SHA,
            },
        )
        for language, rows in groups.items()
    }


def report_positive_only(scores, coverage, threshold):
    keep = selective_mask(scores, coverage, threshold)
    positives = scores >= threshold
    return {
        "threshold": threshold,
        "recall": float(positives.mean()),
        "selective": {
            "coverage": float(keep.mean()),
            "effective_recall": float((keep & positives).mean()),
        },
        "precision_ap_and_calibration": None,
    }


def write_json(path, payload):
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def partition(labels, years):
    train, validation, test = split_records(labels, years, temporal=True)
    calibrate, select = train_test_split(
        validation, test_size=0.5, random_state=SEED, stratify=labels[validation]
    )
    return train, calibrate, select, test


def run(data, output):
    path = data / "spaphish-training-v2.csv"
    samples, raw, conflicts = records(path)
    texts = np.asarray([row[0] for row in samples], dtype=object)
    labels = np.asarray([row[1] for row in samples])
    years = np.asarray([row[2] for row in samples])
    train, cal, select, test = partition(labels, years)
    train_keys = {fingerprint(text) for text in texts}
    splits = {"spanish_2025": (texts[test], labels[test])}
    details = {
        "spanish_2025": {
            "language": "es",
            "channel": "email",
            "target": "phishing",
            "rows": len(test),
            "positive": int(labels[test].sum()),
        }
    }

    fitted = {}
    for name, (analyzer, classifier) in CANDIDATES.items():
        model = make_pipeline(
            TfidfVectorizer(
                analyzer=analyzer,
                ngram_range=ANALYZERS[analyzer],
                min_df=2,
                max_features=30_000,
                sublinear_tf=True,
            ),
            classifier(class_weight="balanced", random_state=SEED, max_iter=1000),
        ).fit(texts[train], labels[train])
        calibrator = LogisticRegression(random_state=SEED).fit(
            model.decision_function(texts[cal]).reshape(-1, 1), labels[cal]
        )
        if calibrator.coef_[0, 0] <= 0:
            raise ValueError("Calibration reversed score ordering")
        scores = predicted(model, calibrator, texts[select])
        threshold = float(np.clip(select_threshold(labels[select], scores, 1, 3), 0, 1))
        validation_report = evaluate(labels[select], scores, threshold)
        fitted[name] = (model, calibrator, threshold, validation_report)

    winner = max(fitted, key=lambda name: fitted[name][3]["average_precision"])
    for name, (filename, language, channel, target, cap) in CORPORA.items():
        source = data / filename
        loaded, seen, conflicting = records(source)
        independent = [row for row in loaded if fingerprint(row[0]) not in train_keys]
        retained = proportional_sample(independent, cap)
        if {row[1] for row in retained} != {0, 1}:
            raise ValueError(f"Both binary classes are required for {name}")
        splits[name] = ([row[0] for row in retained], np.asarray([row[1] for row in retained]))
        details[name] = {
            "language": language,
            "channel": channel,
            "target": target,
            "sha256": dataset_digest(source),
            "raw_rows": seen,
            "conflicting_fingerprints": conflicting,
            "cross_corpus_overlap_removed": len(loaded) - len(independent),
            "eligible_before_sampling": len(independent),
            "rows": len(retained),
            "positive": int(splits[name][1].sum()),
        }
    imc = positive_only_slices(data / "imc-smishing.csv", train_keys)
    details.update({name: metadata for name, (_, metadata) in imc.items()})

    output.mkdir(parents=True, exist_ok=True)
    finalists = {}
    for name, (model, calibrator, threshold, validation_report) in fitted.items():
        vectorizer, classifier = [value for _, value in model.steps]
        results = {}
        for split, (inputs, outcomes) in splits.items():
            scores = predicted(model, calibrator, inputs)
            results[split] = report_scores(
                outcomes, scores, threshold, vocabulary_coverage(vectorizer, inputs)
            )
        for split, (inputs, _) in imc.items():
            if inputs:
                results[split] = report_positive_only(
                    predicted(model, calibrator, inputs),
                    vocabulary_coverage(vectorizer, inputs),
                    threshold,
                )
        finalists[name] = {"selection_validation": validation_report, "test": results}
        if name == winner:
            artifact = Artifact(
                version=ARTIFACT_VERSION,
                model_id=name + "-spaphish-v2",
                analyzer=vectorizer.analyzer,
                features=vectorizer.get_feature_names_out().tolist(),
                idf=vectorizer.idf_.tolist(),
                coefficients=classifier.coef_[0].tolist(),
                intercept=float(classifier.intercept_[0]),
                calibration_slope=float(calibrator.coef_[0, 0]),
                calibration_intercept=float(calibrator.intercept_[0]),
                threshold=threshold,
                approved_scopes=[],
            )
            artifact_path = output / "candidate.json"
            write_json(artifact_path, artifact.model_dump())
    summary = {
        "protocol": "ml-v2",
        "seed": SEED,
        "sklearn": sklearn_version,
        "spaphish_sha256": dataset_digest(path),
        "spaphish_raw_rows": raw,
        "spaphish_conflicts": conflicts,
        "train": len(train),
        "calibration": len(cal),
        "selection": len(select),
        "selected_on_validation": winner,
        "candidate_sha256": dataset_digest(artifact_path),
        "approved_scopes": [],
        "release_gate": "NO-GO: representative independent holdouts are absent",
        "cohorts": details,
        "candidates": finalists,
    }
    write_json(output / "evaluation.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    run(arguments.data, arguments.output)
