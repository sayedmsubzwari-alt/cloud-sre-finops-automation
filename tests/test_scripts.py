"""Comprehensive pytest suite for SRE & FinOps CLI automation scripts ($0 offline)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from scripts import alb_eks_health_auditor, dynatrace_slo_checker, finops_waste_remediator


def test_alb_eks_health_auditor_dry_run_report(tmp_path: Path, capsys) -> None:
    out_file = tmp_path / "triage.json"
    exit_code = alb_eks_health_auditor.main(["--dry-run", "--output", str(out_file)])
    assert exit_code == 0

    captured = capsys.readouterr().out
    report = json.loads(captured)
    assert report["mode"] == "dry-run"
    assert report["overall_status"] == "CRITICAL"
    assert report["summary"]["alb_targets_unhealthy"] == 1
    assert report["summary"]["eks_pods_failing"] == 2
    assert len(report["triage_recommendations"]) == 3
    assert out_file.exists()
    assert json.loads(out_file.read_text(encoding="utf-8"))["overall_status"] == "CRITICAL"


def test_alb_eks_health_auditor_fail_on_critical() -> None:
    exit_code = alb_eks_health_auditor.main(["--dry-run", "--fail-on-critical"])
    assert exit_code == 1


def test_finops_waste_remediator_json_and_csv_outputs(tmp_path: Path, capsys) -> None:
    json_out = tmp_path / "savings.json"
    csv_out = tmp_path / "savings.csv"

    exit_code = finops_waste_remediator.main(
        [
            "--dry-run",
            "--execute",  # Must be safely ignored in --dry-run mode
            "--output-json",
            str(json_out),
            "--output-csv",
            str(csv_out),
        ]
    )
    assert exit_code == 0

    report = json.loads(capsys.readouterr().out)
    assert report["mode"] == "dry-run"
    assert report["findings_count"] == 5
    assert report["estimated_monthly_savings_usd"] > 250.0
    assert report["estimated_annual_savings_usd"] == round(report["estimated_monthly_savings_usd"] * 12, 2)
    assert all(f["remediated"] is False for f in report["findings"])

    assert json_out.exists()
    assert csv_out.exists()
    with csv_out.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 5
    resource_types = {r["resource_type"] for r in rows}
    assert {"EBS_VOLUME", "ELASTIC_IP", "NAT_GATEWAY", "COST_EXPLORER_ANOMALY"} == resource_types


def test_dynatrace_slo_checker_healthy_promotes(capsys) -> None:
    exit_code = dynatrace_slo_checker.main(["--dry-run", "--service", "finops-orders-api"])
    assert exit_code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["decision"] == "PROMOTE_CANARY"
    assert result["breaches"] == []


def test_dynatrace_slo_checker_breach_exits_nonzero_for_rollback(capsys) -> None:
    exit_code = dynatrace_slo_checker.main(
        ["--dry-run", "--simulate-breach", "--max-burn-rate", "14.4", "--min-budget-remaining", "25.0"]
    )
    assert exit_code == 2
    result = json.loads(capsys.readouterr().out)
    assert result["decision"] == "ROLLBACK_REQUIRED"
    assert len(result["breaches"]) == 2
