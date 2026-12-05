"""Check that a private target-host drill has complete, in-budget evidence."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

CHECKS = (
    "trusted_tls_and_proxy_identity",
    "monitoring_and_alert_delivery",
    "scheduled_encrypted_backup",
    "backup_and_ledger_restore",
    "multi_host_failure_and_recovery",
)


def failures(report, now):
    issues = []
    if not isinstance(report, dict) or not report.get("target"):
        return ["target"]
    for name in CHECKS:
        item = report.get(name)
        if not isinstance(item, dict):
            issues.append(name)
            continue
        try:
            observed = datetime.fromisoformat(item.get("observed_at", ""))
            evidence = item.get("evidence")
            if (
                item.get("passed") is not True
                or not isinstance(evidence, str)
                or not evidence.strip()
                or not timedelta(0) <= now - observed <= timedelta(days=30)
            ):
                issues.append(name)
        except (TypeError, ValueError):
            issues.append(name)
    for field, limit in (("backup_rpo_seconds", 86400), ("restore_rto_seconds", 14400)):
        value = report.get(field)
        if type(value) is not int or not 0 <= value <= limit:
            issues.append(field)
    if (
        report.get("acknowledged_erasures_lost") != 0
        or type(report.get("acknowledged_erasures_lost")) is not int
    ):
        issues.append("acknowledged_erasures_lost")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        with args.report.open(encoding="utf-8") as stream:
            issues = failures(json.loads(stream.read(65536)), datetime.now(UTC))
    except (OSError, ValueError):
        parser.exit(1, "Could not read the acceptance report.\n")
    if issues:
        parser.exit(
            1, "Incomplete or out-of-budget evidence: " + ", ".join(issues) + "\n"
        )
    print("Evidence fields meet the gate. Verify referenced artifacts before sign-off.")


if __name__ == "__main__":
    main()
