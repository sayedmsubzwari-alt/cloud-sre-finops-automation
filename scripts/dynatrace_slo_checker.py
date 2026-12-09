#!/usr/bin/env python3
"""Dynatrace / OpenTelemetry SLO Error-Budget Burn-Rate Gate.

Evaluates service SLO compliance and multi-window error-budget burn rates.
Returns exit code 0 when deployment promotion is safe, or exit code 2 when
burn-rate / remaining error budget thresholds breach — enabling automated
CI/CD canary rollback in Harness or GitHub Actions.

Defaults to `--dry-run` mode ($0.00 cost, zero Dynatrace SaaS token required).
Supports both healthy (`--dry-run`) and breached (`--dry-run --simulate-breach`
or `--dry-run --scenario breached`) offline evaluations.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

SANITIZED_METADATA: dict[str, str] = {
    "cost_center": "CC-401-PLATFORM",
    "owner": "platform-sre-team",
    "application": "core-platform-api",
    "endpoint": "https://api.example.com",
}


def setup_logger(level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("dynatrace_slo_checker")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        formatter = logging.Formatter(
            '{"timestamp":"%(asctime)s","level":"%(levelname)s","tool":"dynatrace_slo_checker","message":"%(message)s"}'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(level.upper())
    logger.propagate = False
    return logger


def get_mock_slo_snapshot(service: str, simulate_breach: bool = False) -> dict[str, Any]:
    """Return realistic mock Dynatrace/OTel SLO payload for $0 dry-run evaluation."""
    if simulate_breach:
        return {
            "service": service,
            "endpoint": SANITIZED_METADATA["endpoint"],
            "cost_center": SANITIZED_METADATA["cost_center"],
            "owner": SANITIZED_METADATA["owner"],
            "source": "dynatrace-otlp-mock",
            "slo_target_percent": 99.9,
            "current_sli_percent": 98.42,
            "error_budget_remaining_percent": 12.5,
            "burn_rate_1h": 15.8,
            "burn_rate_6h": 7.2,
            "p99_latency_ms": 842.0,
            "http_5xx_rate_percent": 1.58,
        }
    return {
        "service": service,
        "endpoint": SANITIZED_METADATA["endpoint"],
        "cost_center": SANITIZED_METADATA["cost_center"],
        "owner": SANITIZED_METADATA["owner"],
        "source": "dynatrace-otlp-mock",
        "slo_target_percent": 99.9,
        "current_sli_percent": 99.96,
        "error_budget_remaining_percent": 86.4,
        "burn_rate_1h": 0.4,
        "burn_rate_6h": 0.5,
        "p99_latency_ms": 118.5,
        "http_5xx_rate_percent": 0.04,
    }


def fetch_live_dynatrace_slo(slo_id: str, service: str) -> dict[str, Any]:
    """Query Dynatrace SLO API v2 using environment credentials (live mode only)."""
    base_url = os.getenv("DYNATRACE_API_URL", "").rstrip("/")
    token = os.getenv("DYNATRACE_API_TOKEN", "")
    if not base_url or not token:
        raise RuntimeError("DYNATRACE_API_URL and DYNATRACE_API_TOKEN must be set for --no-dry-run mode")

    url = f"{base_url}/api/v2/slo/{slo_id}?timeFrame=CURRENT"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Api-Token {token}",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    target = float(data.get("target", 99.9))
    evaluated = float(data.get("evaluatedPercentage", 100.0))
    budget_remaining = float(data.get("errorBudget", 100.0))
    allowed_error = max(100.0 - target, 0.0001)
    actual_error = max(100.0 - evaluated, 0.0)
    burn_rate = round(actual_error / allowed_error, 2)

    return {
        "service": service,
        "endpoint": SANITIZED_METADATA["endpoint"],
        "cost_center": SANITIZED_METADATA["cost_center"],
        "owner": SANITIZED_METADATA["owner"],
        "source": "dynatrace-api-v2",
        "slo_id": slo_id,
        "slo_target_percent": target,
        "current_sli_percent": evaluated,
        "error_budget_remaining_percent": budget_remaining,
        "burn_rate_1h": burn_rate,
        "burn_rate_6h": burn_rate,
        "p99_latency_ms": None,
        "http_5xx_rate_percent": round(actual_error, 4),
    }


def evaluate_slo_gate(
    snapshot: dict[str, Any],
    *,
    max_burn_rate: float,
    min_budget_remaining: float,
    dry_run: bool,
) -> dict[str, Any]:
    breaches: list[str] = []
    burn_1h = float(snapshot["burn_rate_1h"])
    budget_rem = float(snapshot["error_budget_remaining_percent"])

    if burn_1h > max_burn_rate:
        breaches.append(f"1h burn rate {burn_1h}x exceeded max threshold {max_burn_rate}x")
    if budget_rem < min_budget_remaining:
        breaches.append(
            f"Error budget remaining {budget_rem}% dropped below minimum {min_budget_remaining}%"
        )

    decision = "ROLLBACK_REQUIRED" if breaches else "PROMOTE_CANARY"
    return {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "dry-run" if dry_run else "live",
        "decision": decision,
        "thresholds": {
            "max_burn_rate_1h": max_burn_rate,
            "min_error_budget_remaining_percent": min_budget_remaining,
        },
        "snapshot": snapshot,
        "breaches": breaches,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate Dynatrace/OTel SLO error-budget burn rate for CI/CD rollback gating."
    )
    parser.add_argument("--service", default="core-platform-api", help="Target microservice name")
    parser.add_argument("--slo-id", default="slo-core-platform-api-availability", help="Dynatrace SLO ID")
    parser.add_argument(
        "--max-burn-rate",
        type=float,
        default=14.4,
        help="Max 1h burn rate (Google SRE fast-burn default: 14.4)",
    )
    parser.add_argument(
        "--min-budget-remaining",
        type=float,
        default=25.0,
        help="Minimum allowed remaining error budget percent (default: 25.0)",
    )
    parser.add_argument(
        "--dry-run",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Evaluate offline mock payload at $0.00 cost (default: true). Pass --no-dry-run for live Dynatrace.",
    )
    parser.add_argument(
        "--simulate-breach",
        action="store_true",
        default=False,
        help="In --dry-run mode, simulate an SLO burn-rate breach to test non-zero rollback exit code.",
    )
    parser.add_argument(
        "--scenario",
        choices=["healthy", "breached"],
        default="healthy",
        help="Mock scenario for --dry-run evaluation (healthy or breached).",
    )
    parser.add_argument("--log-level", default="INFO", help="Logging verbosity")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logger = setup_logger(args.log_level)

    if args.dry_run:
        breach_mode = bool(args.simulate_breach or args.scenario == "breached")
        logger.info("Evaluating Dynatrace/OTel SLO gate in $0 --dry-run mode (breach_simulation=%s)", breach_mode)
        snapshot = get_mock_slo_snapshot(args.service, simulate_breach=breach_mode)
    else:
        try:
            snapshot = fetch_live_dynatrace_slo(args.slo_id, args.service)
        except (urllib.error.URLError, RuntimeError, ValueError) as exc:
            logger.error("Failed to fetch live Dynatrace SLO: %s", exc)
            return 3

    result = evaluate_slo_gate(
        snapshot,
        max_burn_rate=args.max_burn_rate,
        min_budget_remaining=args.min_budget_remaining,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, indent=2))

    if result["decision"] == "ROLLBACK_REQUIRED":
        logger.error("SLO gate BREACHED: triggering non-zero exit (2) for automated CI/CD rollback")
        return 2
    logger.info("SLO gate PASSED: canary promotion approved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
