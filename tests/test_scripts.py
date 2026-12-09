"""Comprehensive pytest suite for SRE & FinOps CLI automation scripts ($0.00 offline)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
import yaml

from scripts import alb_eks_health_auditor, dynatrace_slo_checker, finops_waste_remediator

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_alb_eks_health_auditor_defaults_to_dry_run(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = alb_eks_health_auditor.main([])
    assert exit_code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["mode"] == "dry-run"
    assert report["tags"] == {
        "cost_center": "CC-401-PLATFORM",
        "owner": "platform-sre-team",
        "application": "core-platform-api",
        "domain": "api.example.com",
    }


def test_alb_eks_health_auditor_dry_run_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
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
    pod_states = {p["container_state"] for p in report["failing_eks_pods"]}
    term_reasons = {p["termination_reason"] for p in report["failing_eks_pods"]}
    assert "CrashLoopBackOff" in pod_states
    assert "OOMKilled" in term_reasons
    assert out_file.exists()
    assert json.loads(out_file.read_text(encoding="utf-8"))["overall_status"] == "CRITICAL"


def test_alb_eks_health_auditor_fail_on_critical() -> None:
    exit_code = alb_eks_health_auditor.main(["--dry-run", "--fail-on-critical"])
    assert exit_code == 1


def test_finops_waste_remediator_defaults_to_dry_run(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = finops_waste_remediator.main([])
    assert exit_code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["mode"] == "dry-run"
    assert report["tags"]["cost_center"] == "CC-401-PLATFORM"
    assert report["tags"]["owner"] == "platform-sre-team"
    assert report["tags"]["application"] == "core-platform-api"


def test_finops_waste_remediator_json_and_csv_outputs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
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
    assert report["estimated_monthly_savings_usd"] == 283.9
    assert report["estimated_annual_savings_usd"] == 3406.8
    assert all(f["remediated"] is False for f in report["findings"])
    assert all(f["cost_center"] == "CC-401-PLATFORM" for f in report["findings"])

    assert json_out.exists()
    assert csv_out.exists()
    with csv_out.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 5
    resource_types = {r["resource_type"] for r in rows}
    assert {"EBS_VOLUME", "ELASTIC_IP", "NAT_GATEWAY", "COST_EXPLORER_ANOMALY"} == resource_types


def test_dynatrace_slo_checker_healthy_promotes(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = dynatrace_slo_checker.main(["--dry-run", "--service", "core-platform-api"])
    assert exit_code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "dry-run"
    assert result["decision"] == "PROMOTE_CANARY"
    assert result["breaches"] == []
    assert result["snapshot"]["service"] == "core-platform-api"
    assert result["snapshot"]["endpoint"] == "https://api.example.com"


def test_dynatrace_slo_checker_breach_exits_nonzero_for_rollback(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = dynatrace_slo_checker.main(
        ["--dry-run", "--simulate-breach", "--max-burn-rate", "14.4", "--min-budget-remaining", "25.0"]
    )
    assert exit_code == 2
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "dry-run"
    assert result["decision"] == "ROLLBACK_REQUIRED"
    assert len(result["breaches"]) == 2


def test_dynatrace_slo_checker_scenario_breached_flag(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = dynatrace_slo_checker.main(["--dry-run", "--scenario", "breached"])
    assert exit_code == 2
    result = json.loads(capsys.readouterr().out)
    assert result["decision"] == "ROLLBACK_REQUIRED"
    assert result["snapshot"]["burn_rate_1h"] > 14.4


def test_observability_yaml_configs_valid() -> None:
    obs_dir = REPO_ROOT / "observability"
    yaml_files = sorted(obs_dir.glob("*.y*ml"))
    assert len(yaml_files) >= 3
    for path in yaml_files:
        parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(parsed, dict) and parsed, f"Invalid YAML in {path}"

    otel = yaml.safe_load((obs_dir / "otel-collector-config.yaml").read_text(encoding="utf-8"))
    assert "prometheus" in otel["exporters"]
    assert "otlphttp/dynatrace" in otel["exporters"]
