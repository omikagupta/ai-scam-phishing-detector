import csv
from types import SimpleNamespace

import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from detector.research_model import decision, export, load
from detector.train import (
    benchmark,
    evaluate,
    external_benchmark,
    fingerprint,
    load_records,
    select_threshold,
    split_records,
)


def test_groups_are_disjoint_and_repeatable():
    labels = np.tile([0, 1], 30)
    groups = np.repeat(np.arange(15), 4)
    first = split_records(labels, groups)
    second = split_records(labels, groups)
    for left, right in zip(first, second, strict=True):
        np.testing.assert_array_equal(left, right)
    grouped = [set(groups[part]) for part in first]
    assert not (grouped[0] & grouped[1] or grouped[0] & grouped[2] or grouped[1] & grouped[2])


def test_duplicate_and_conflicting_labels(tmp_path):
    path = tmp_path / "data.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerows(
            [
                ("text", "label", "group"),
                ("Hello 123", "0", "g1"),
                ("HELLO 456", "1", "g2"),
                ("Other text", "0", "g2"),
            ]
        )
    assert fingerprint("Hello 123") == fingerprint("HELLO 456")
    assert load_records(path, ",", "text", "label", "group", "1", "0") == (
        [("Other text", 0, "g2")],
        3,
        1,
    )


def test_threshold_cost_and_metrics():
    labels = np.array([0, 0, 1, 1])
    scores = np.array([0.1, 0.4, 0.3, 0.9])
    threshold = select_threshold(labels, scores, 1, 3)
    assert threshold == 0.3
    assert evaluate(labels, scores, threshold)["confusion_matrix"] == [[1, 1], [0, 2]]


def test_deployed_rule_cutoffs_are_separate_from_tuned_threshold():
    labels = np.array([0, 0, 1, 1])
    scores = {
        "rules": np.array([0, 1, 2, 3]),
        "text_ml": np.array([0.1, 0.2, 0.3, 0.4]),
        "combined": np.array([0.1, 0.2, 0.3, 0.4]),
    }
    results = benchmark(labels, scores, {"rules": 0, "text_ml": 0.3, "combined": 0.3}, 0.5)
    assert results["rules"]["confusion_matrix"] == [[0, 2], [0, 2]]
    assert results["deployed_high"]["confusion_matrix"] == [[2, 0], [1, 1]]
    assert results["deployed_review_or_high"]["confusion_matrix"] == [[1, 1], [0, 2]]
    assert sum(entry["count"] for entry in results["combined"]["reliability_bins"]) == 4


def test_external_overlap_is_excluded_and_thresholds_are_fixed(tmp_path):
    source = tmp_path / "external.csv"
    source.write_text(
        "text,label,group\nhello 123,0,A\nother text,0,A\nnew item,1,B\n", encoding="utf-8"
    )
    args = SimpleNamespace(
        external=source,
        external_version="fixture",
        external_license="test only",
        external_target="phishing",
    )

    class Model:
        def predict_proba(self, texts):
            assert len(texts) == 2
            assert all("hello" not in text for text in texts)
            return np.tile([0.1, 0.9], (len(texts), 1))

    report = external_benchmark(
        args,
        Model(),
        ["HELLO 2026"],
        {"rules": 1, "text_ml": 0.97, "combined": 0.97},
        0.5,
    )
    assert report["cross_corpus_duplicates_removed"] == 1
    assert report["test"]["text_ml"]["threshold"] == 0.97
    assert report["test"]["text_ml"]["recall"] == 0


def test_temporal_duplicates_stay_in_earliest_period(tmp_path):
    source = tmp_path / "duplicates.csv"
    source.write_text("text,label,group\nHello 1,0,2025\nhello 2,0,2021\n", encoding="utf-8")
    records, _, _ = load_records(source, ",", "text", "label", "group", "1", "0")
    assert records == [("hello 2", 0, "2021")]


def test_research_artifact_round_trip_and_tamper_detection(tmp_path):
    texts = ["red red flower", "yellow petal", "send code", "send code now"]
    pipeline = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True), LogisticRegression()
    ).fit(texts, [0, 0, 1, 1])
    artifact = tmp_path / "model.json"
    checksum = export(pipeline, artifact)
    np.testing.assert_allclose(
        decision(texts, load(artifact, checksum)), pipeline.decision_function(texts)
    )
    artifact.write_bytes(artifact.read_bytes() + b" ")
    with pytest.raises(ValueError, match="checksum"):
        load(artifact, checksum)
