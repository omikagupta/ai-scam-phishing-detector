import csv

import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from detector.research_model import decision, export, load
from detector.train import evaluate, fingerprint, load_records, select_threshold, split_records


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
