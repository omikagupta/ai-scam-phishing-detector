import hashlib

import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.svm import LinearSVC

from detector.evaluate_v2 import partition, proportional_sample, report_positive_only, report_scores
from detector.ml_inference import ARTIFACT_VERSION, Artifact, InferenceEngine, selective_mask


def artifact(**overrides):
    values = {
        "version": ARTIFACT_VERSION,
        "model_id": "test",
        "analyzer": "word",
        "features": ["message"],
        "idf": [1.0],
        "coefficients": [0.0],
        "intercept": 0.0,
        "calibration_slope": 1.0,
        "calibration_intercept": 0.0,
        "threshold": 0.5,
        "approved_scopes": ["en/email"],
    }
    return Artifact(**(values | overrides))


def env_for(path):
    return {
        "SIGNAL_CHECK_ML_INFERENCE": "1",
        "SIGNAL_CHECK_ML_ARTIFACT": str(path),
        "SIGNAL_CHECK_ML_SHA256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def test_disabled_without_reading_artifact():
    engine = InferenceEngine.from_environment({"SIGNAL_CHECK_ML_ARTIFACT": "missing"})
    assert engine.predict("message", language="en", channel="email").status == "disabled"


def test_integrity_and_version(tmp_path):
    path = tmp_path / "artifact.json"
    path.write_text(artifact().model_dump_json(), encoding="utf-8")
    env = env_for(path)
    assert InferenceEngine.from_environment(env).artifact.model_id == "test"
    path.write_text('{"version":"untrusted"}', encoding="utf-8")
    with pytest.raises(ValueError, match="integrity"):
        InferenceEngine.from_environment(env)
    with pytest.raises(ValueError, match="validation"):
        InferenceEngine.from_environment(env_for(path))


def test_abstention_never_reports_probability():
    engine = InferenceEngine(artifact())
    for text, language, channel, status in [
        ("message", None, "email", "unsupported_scope"),
        ("message", "en", "sms", "unsupported_scope"),
        ("x" * 8001, "en", "email", "invalid_input"),
        (" ", "en", "email", "invalid_input"),
        ("असंबंधित", "en", "email", "out_of_vocabulary"),
        ("message", "en", "email", "uncertain"),
    ]:
        result = engine.predict(text, language=language, channel=channel)
        assert result.status == status
        assert result.probability is None
        assert result.label is None
    research = InferenceEngine(artifact(approved_scopes=[]))
    assert research.predict("message", language="en", channel="email").status == "unsupported_scope"


@pytest.mark.parametrize(("kind", "ngrams"), [("word", (1, 2)), ("char", (3, 5))])
def test_sparse_artifact_scores_match_sklearn(kind, ngrams):
    texts = ["normal message", "normal lunch", "payment warning", "payment request"]
    labels = [0, 0, 1, 1]
    pipeline = make_pipeline(
        TfidfVectorizer(analyzer=kind, ngram_range=ngrams, sublinear_tf=True), LogisticRegression()
    ).fit(texts, labels)
    vectorizer, classifier = [value for _, value in pipeline.steps]
    engine = InferenceEngine(
        artifact(
            analyzer=kind,
            features=vectorizer.get_feature_names_out().tolist(),
            idf=vectorizer.idf_.tolist(),
            coefficients=classifier.coef_[0].tolist(),
            intercept=float(classifier.intercept_[0]),
            threshold=0.01,
        )
    )
    for text, probability in zip(texts, pipeline.predict_proba(texts)[:, 1], strict=True):
        result = engine.predict(text, language="en", channel="email")
        assert result.status == "scored"
        assert result.probability == pytest.approx(probability)


def test_coverage_keeps_abstained_positives_in_recall_denominator():
    scores = np.array([0.05, 0.90, 0.55, 0.98])
    labels = np.array([0, 1, 1, 1])
    coverage = np.array([1, 1, 1, 0])
    report = report_scores(labels, scores, 0.50, coverage)
    assert report["selective"]["coverage"] == 0.50
    assert report["selective"]["recall"] == 1.0
    assert report["selective"]["effective_recall"] == pytest.approx(1 / 3)
    positive_only = report_positive_only(scores[1:], coverage[1:], 0.50)
    assert positive_only["precision_ap_and_calibration"] is None
    assert positive_only["selective"]["effective_recall"] == pytest.approx(1 / 3)


def test_closed_uncertainty_band_and_coverage_boundary():
    # With subtraction, 0.8 - 0.7 rounds above 0.1 and incorrectly scores.
    assert not selective_mask(0.8, 1.0, 0.7)
    assert not selective_mask(0.7 - 0.1, 1.0, 0.7)
    assert not selective_mask(0.7, 1.0, 0.7)
    assert selective_mask(0.80000000000001, 0.2, 0.7)
    assert not selective_mask(0.9, np.nextafter(0.2, 0), 0.7)


def test_calibrated_character_svm_prediction_matches_pipeline(tmp_path):
    texts = ["normal message", "normal lunch", "payment warning", "payment request"]
    labels = [0, 0, 1, 1]
    pipeline = make_pipeline(
        TfidfVectorizer(analyzer="char", ngram_range=(3, 5), sublinear_tf=True), LinearSVC()
    ).fit(texts, labels)
    margins = pipeline.decision_function(texts).reshape(-1, 1)
    calibration = LogisticRegression(C=100).fit(margins, labels)
    vectorizer, svm = [value for _, value in pipeline.steps]
    path = tmp_path / "artifact.json"
    fixture = artifact(
        analyzer="char",
        features=vectorizer.get_feature_names_out().tolist(),
        idf=vectorizer.idf_.tolist(),
        coefficients=svm.coef_[0].tolist(),
        intercept=float(svm.intercept_[0]),
        calibration_slope=float(calibration.coef_[0, 0]),
        calibration_intercept=float(calibration.intercept_[0]),
    )
    path.write_text(fixture.model_dump_json(), encoding="utf-8")
    engine = InferenceEngine.from_environment(env_for(path))
    for text, probability in zip(texts, calibration.predict_proba(margins)[:, 1], strict=True):
        score = engine.predict(text, language="en", channel="email")
        assert score.probability == pytest.approx(probability)
        assert score.label == (
            "phishing" if probability >= fixture.threshold else "below_threshold"
        )


def test_proportional_sampling_is_deterministic_and_bounded():
    rows = [(str(i), i % 2, "a" if i < 8 else "b") for i in range(14)]
    result = proportional_sample(rows, 7)
    assert result == proportional_sample(rows, 7)
    assert len(result) == 7
    assert {row[2] for row in result} == {"a", "b"}


def test_temporal_holdout_is_disjoint_from_calibration_and_selection():
    labels = np.tile([0, 1], 12)
    years = np.repeat([2023, 2024, 2025], 8)
    train, calibrate, select, test = partition(labels, years)
    assert set(years[train]) == {2023}
    assert set(years[test]) == {2025}
    assert set(years[calibrate]) == set(years[select]) == {2024}
    assert set(calibrate).isdisjoint(select)
    assert sorted(np.concatenate([train, calibrate, select, test])) == list(range(24))
