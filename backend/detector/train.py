"""Train and evaluate offline from an explicitly versioned local TSV or CSV."""

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import numpy as np
from sklearn import __version__ as sklearn_version
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline

from detector.research_model import VERSION as METHOD_VERSION
from detector.research_model import export
from detector.rules import HIGH_RISK_POINTS, LINK, REVIEW_RISK_POINTS, VERSION, text_signals

SEED = 42


def fingerprint(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = LINK.sub(" url ", normalized)
    normalized = re.sub(r"\b\d+\b", " number ", normalized)
    return hashlib.sha256(" ".join(normalized.split()).encode()).hexdigest()


def load_records(path, delimiter, text_column, label_column, group_column, positive, negative):
    unique = {}
    conflicting = set()
    seen = 0
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, delimiter=delimiter)
        required = {text_column, label_column, group_column}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Missing text, label, or leakage-group column.")
        for row in reader:
            seen += 1
            text = (row[text_column] or "").strip()[:8000]
            group = (row[group_column] or "").strip()
            label = (row[label_column] or "").strip()
            if label not in {positive, negative} or not group:
                raise ValueError("Every row needs a binary label and nonempty leakage group.")
            if not text:
                continue
            key = fingerprint(text)
            item = (text, int(label == positive), group)
            if key in unique and unique[key][1] != item[1]:
                conflicting.add(key)
            # Keep the earliest available copy in chronological corpora.
            if key not in unique or (group, text) < (unique[key][2], unique[key][0]):
                unique[key] = item
    return [unique[key] for key in sorted(unique.keys() - conflicting)], seen, len(conflicting)


def split_records(labels, groups, temporal=False):
    if temporal:
        validation_year, test_year = sorted(set(groups))[-2:]
        parts = (
            np.flatnonzero(groups < validation_year),
            np.flatnonzero(groups == validation_year),
            np.flatnonzero(groups == test_year),
        )
    else:
        folds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
        held_out = [indices for _, indices in folds.split(np.zeros(len(labels)), labels, groups)]
        parts = (np.concatenate(held_out[2:]), held_out[0], held_out[1])
    for indices in parts:
        if len(set(labels[indices])) != 2:
            raise ValueError(
                "Each split requires both classes. Review leakage groups and class coverage."
            )
    return parts


def evaluate(labels, scores, threshold):
    decisions = scores >= threshold
    return {
        "threshold": float(threshold),
        "precision": precision_score(labels, decisions, zero_division=0),
        "recall": recall_score(labels, decisions, zero_division=0),
        "f1": f1_score(labels, decisions, zero_division=0),
        "average_precision": average_precision_score(labels, scores),
        "confusion_matrix": confusion_matrix(labels, decisions, labels=[0, 1]).tolist(),
    }


def select_threshold(labels, scores, false_positive_cost, false_negative_cost):
    candidates = np.r_[np.unique(scores), np.nextafter(scores.max(), np.inf)]

    def cost(threshold):
        false_positives = np.sum((scores >= threshold) & (labels == 0))
        false_negatives = np.sum((scores < threshold) & (labels == 1))
        return false_positive_cost * false_positives + false_negative_cost * false_negatives

    return min(candidates, key=lambda threshold: (cost(threshold), -threshold))


def score_methods(texts, model):
    raw = model.predict_proba(texts)[:, 1]
    rule = np.asarray([sum(item["weight"] for item in text_signals(text)) for text in texts])
    return {
        "rules": rule,
        "text_ml": raw,
        "combined": 0.8 * raw + 0.2 * np.clip(rule / 5, 0, 1),
    }


def calibration(labels, scores, prior):
    bins = np.minimum((scores * 10).astype(int), 9)
    return {
        "brier_uncalibrated": brier_score_loss(labels, scores),
        "brier_prevalence_baseline": brier_score_loss(labels, np.full(len(labels), prior)),
        "reliability_bins": [
            {
                "lower": index / 10,
                "count": int(mask.sum()),
                "mean_score": float(scores[mask].mean()),
                "observed_rate": float(labels[mask].mean()),
            }
            for index in range(10)
            if (mask := bins == index).any()
        ],
    }


def benchmark(labels, methods, thresholds, prior):
    rule = methods["rules"]
    report = {name: evaluate(labels, scores, thresholds[name]) for name, scores in methods.items()}
    report["deployed_high"] = evaluate(labels, rule, HIGH_RISK_POINTS)
    report["deployed_review_or_high"] = evaluate(labels, rule, REVIEW_RISK_POINTS)
    for name in ("text_ml", "combined"):
        report[name].update(calibration(labels, methods[name], prior))
    return report


def dataset_digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def external_benchmark(args, model, internal_texts, thresholds, prior):
    records, seen, conflicts = load_records(args.external, ",", "text", "label", "group", "1", "0")
    internal_keys = {fingerprint(text) for text in internal_texts}
    external = [row for row in records if fingerprint(row[0]) not in internal_keys]
    if len({row[1] for row in external}) != 2:
        raise ValueError("The independent corpus must contain both classes after deduplication.")
    texts, labels, groups = zip(*external, strict=True)
    labels = np.asarray(labels)
    return {
        "dataset_version": args.external_version,
        "dataset_sha256": dataset_digest(args.external),
        "license": args.external_license,
        "target": args.external_target,
        "raw_rows": seen,
        "conflicting_groups": conflicts,
        "cross_corpus_duplicates_removed": len(records) - len(external),
        "rows": len(labels),
        "positive": int(labels.sum()),
        "groups": len(set(groups)),
        "test": benchmark(labels, score_methods(texts, model), thresholds, prior),
    }


def run(args):
    records, seen, conflicts = load_records(
        args.dataset,
        args.delimiter,
        args.text_column,
        args.label_column,
        args.group_column,
        args.positive,
        args.negative,
    )
    if len({record[2] for record in records}) < 5:
        raise ValueError("Provide at least five distinct leakage groups.")
    texts, labels, groups = zip(*records, strict=True)
    texts = np.asarray(texts, dtype=object)
    labels, groups = np.asarray(labels), np.asarray(groups)
    train, validation, test = split_records(labels, groups, args.temporal)
    model = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=30_000, sublinear_tf=True),
        LogisticRegression(class_weight="balanced", random_state=SEED, max_iter=1000),
    )
    model.fit(texts[train], labels[train])
    methods = score_methods(texts, model)
    prior = labels[train].mean()
    thresholds = {
        name: select_threshold(labels[validation], scores[validation], args.fp_cost, args.fn_cost)
        for name, scores in methods.items()
    }
    summary = {
        "dataset_version": args.dataset_version,
        "dataset_sha256": dataset_digest(args.dataset),
        "license": args.license,
        "method_version": METHOD_VERSION,
        "split_method": "chronological" if args.temporal else "stratified_group",
        "rules_version": VERSION,
        "sklearn_version": sklearn_version,
        "seed": SEED,
        "raw_rows": seen,
        "retained_rows": len(records),
        "conflicting_groups": conflicts,
        "splits": {
            name: {
                "rows": len(indices),
                "positive": int(labels[indices].sum()),
                "groups": len(set(groups[indices])),
                "periods": sorted(set(groups[indices])) if args.temporal else [],
            }
            for name, indices in (("train", train), ("validation", validation), ("test", test))
        },
        "costs": {"false_positive": args.fp_cost, "false_negative": args.fn_cost},
        "test": benchmark(
            labels[test], {name: score[test] for name, score in methods.items()}, thresholds, prior
        ),
        "production_eligible": False,
    }
    if args.external:
        summary["external"] = external_benchmark(args, model, texts, thresholds, prior)
    args.output.mkdir(parents=True, exist_ok=True)
    summary["research_artifact_sha256"] = export(model, args.output / "research-model.json")
    (args.output / "evaluation.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--dataset-version", required=True)
    parser.add_argument("--license", required=True)
    parser.add_argument("--delimiter", default=",")
    parser.add_argument("--text-column", default="text")
    parser.add_argument("--label-column", default="label")
    parser.add_argument("--group-column", default="group")
    parser.add_argument("--temporal", action="store_true", help="Groups must sort chronologically.")
    parser.add_argument("--positive", default="1")
    parser.add_argument("--negative", default="0")
    parser.add_argument("--fp-cost", type=int, default=1)
    parser.add_argument("--fn-cost", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--external", type=Path)
    parser.add_argument("--external-version")
    parser.add_argument("--external-license")
    parser.add_argument("--external-target", choices=["phishing", "spam_proxy", "synthetic_scam"])
    args = parser.parse_args()
    if args.positive == args.negative or min(args.fp_cost, args.fn_cost) < 1:
        parser.error("Use distinct labels and positive mistake costs.")
    if args.external and not all(
        (args.external_version, args.external_license, args.external_target)
    ):
        parser.error("Specify independent corpus version, license, and label target.")
    run(args)


if __name__ == "__main__":
    main()
