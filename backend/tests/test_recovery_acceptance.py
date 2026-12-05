from datetime import UTC, datetime

from ops.acceptance import CHECKS, PRODUCTION_CHECKS, failures


def test_acceptance_requires_all_recent_drills_and_measured_objectives():
    now = datetime(2026, 11, 20, tzinfo=UTC)
    report = {
        name: {"passed": True, "observed_at": now.isoformat(), "evidence": "fixture"}
        for name in CHECKS
    }
    report.update(
        target="fixture",
        backup_rpo_seconds=86400,
        restore_rto_seconds=14400,
        acknowledged_erasures_lost=0,
    )
    assert failures(report, now) == []
    del report["multi_host_failure_and_recovery"]
    report["monitoring_and_alert_delivery"]["observed_at"] = "2026-10-01T00:00:00+00:00"
    report["backup_rpo_seconds"] += 1
    report["acknowledged_erasures_lost"] = 1
    assert failures(report, now) == [
        "monitoring_and_alert_delivery",
        "multi_host_failure_and_recovery",
        "backup_rpo_seconds",
        "acknowledged_erasures_lost",
    ]


def test_production_requires_product_gates_and_measured_load():
    now = datetime(2026, 11, 20, tzinfo=UTC)
    report = {
        name: {"passed": True, "observed_at": now.isoformat(), "evidence": "fixture"}
        for name in (*CHECKS, *PRODUCTION_CHECKS)
    }
    report.update(
        target="fixture",
        backup_rpo_seconds=3600,
        restore_rto_seconds=7200,
        acknowledged_erasures_lost=0,
        load_duration_seconds=900,
        load_concurrency=20,
        load_p95_ms=500,
        load_p99_ms=1000,
        load_unexpected_error_basis_points=100,
    )
    assert failures(report, now, production=True) == []
    del report["public_ingress_isolation"]
    report["load_duration_seconds"] = 899
    report["load_p99_ms"] = 1001
    report["load_unexpected_error_basis_points"] = True
    assert failures(report, now) == []
    assert failures(report, now, production=True) == [
        "public_ingress_isolation",
        "load_duration_seconds",
        "load_p99_ms",
        "load_unexpected_error_basis_points",
    ]
