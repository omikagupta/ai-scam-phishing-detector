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
from detector.rules import LINK, VERSION, text_signals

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
            if key not in unique or item < unique[key]:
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
    texts, labels, groups = map(np.asarray, zip(*records, strict=True))
    train, validation, test = split_records(labels, groups, args.temporal)
    model = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=30_000, sublinear_tf=True),
        LogisticRegression(class_weight="balanced", random_state=SEED, max_iter=1000),
    )
    model.fit(texts[train], labels[train])
    raw = model.predict_proba(texts)[:, 1]
    rule = np.asarray([sum(item["weight"] for item in text_signals(text)) for text in texts])
    with args.dataset.open("rb") as file:
        dataset_hash = hashlib.file_digest(file, "sha256").hexdigest()
    summary = {
        "dataset_version": args.dataset_version,
        "dataset_sha256": dataset_hash,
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
            }
            for name, indices in (("train", train), ("validation", validation), ("test", test))
        },
        "costs": {"false_positive": args.fp_cost, "false_negative": args.fn_cost},
        "test": {},
        "production_eligible": False,
    }
    for name, scores in {
        "rules": rule,
        "text_ml": raw,
        "combined": 0.8 * raw + 0.2 * np.clip(rule / 5, 0, 1),
    }.items():
        threshold = select_threshold(
            labels[validation], scores[validation], args.fp_cost, args.fn_cost
        )
        summary["test"][name] = evaluate(labels[test], scores[test], threshold)
    summary["test"]["text_ml"]["brier_uncalibrated"] = brier_score_loss(labels[test], raw[test])
    summary["test"]["text_ml"]["brier_prevalence_baseline"] = brier_score_loss(
        labels[test], np.full(len(test), labels[train].mean())
    )
    args.output.mkdir(parents=True, exist_ok=True)
    summary["research_artifact_sha256"] = export(model, args.output / "research-model.json")
    bins = np.minimum((raw[test] * 10).astype(int), 9)
    summary["test"]["text_ml"]["reliability_bins"] = [
        {
            "lower": index / 10,
            "count": int(mask.sum()),
            "mean_score": float(raw[test][mask].mean()),
            "observed_rate": float(labels[test][mask].mean()),
        }
        for index in range(10)
        if (mask := bins == index).any()
    ]
    (args.output / "evaluation.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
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
    args = parser.parse_args()
    if args.positive == args.negative or min(args.fp_cost, args.fn_cost) < 1:
        parser.error("Use distinct labels and positive mistake costs.")
    run(args)


if __name__ == "__main__":
    main()
