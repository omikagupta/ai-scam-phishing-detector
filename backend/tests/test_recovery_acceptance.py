from datetime import UTC, datetime

from ops.acceptance import CHECKS, failures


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
