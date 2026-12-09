#!/usr/bin/env python3
"""AWS FinOps Cloud Waste Scanner & Cost Explorer Anomaly Remediator.

Identifies idle/orphaned AWS resources and cost anomalies:
  1. Unattached EBS volumes (state=available)
  2. Unassociated Elastic IP addresses ($3.65/mo idle IPv4 charge)
  3. Idle NAT Gateways (low outbound traffic, ~$32.85/mo each)
  4. AWS Cost Explorer Anomalies (unexpected spend spikes)

Outputs both structured JSON and CSV monthly/annualized savings reports.
Strictly defaults to `--dry-run` ($0.00 cost, zero AWS credentials required).
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:  # pragma: no cover
    boto3 = None
    BotoCoreError = Exception
    ClientError = Exception

DEFAULT_COST_CENTER = "CC-401-PLATFORM"
DEFAULT_OWNER = "platform-sre-team"
DEFAULT_APPLICATION = "core-platform-api"

EBS_MONTHLY_RATE_PER_GB: dict[str, float] = {
    "gp3": 0.08,
    "gp2": 0.10,
    "io1": 0.125,
    "io2": 0.125,
    "st1": 0.045,
    "sc1": 0.015,
}
IDLE_EIP_MONTHLY_USD = 3.65  # $0.005/hr * 730h (AWS public IPv4 pricing)
IDLE_NAT_GW_MONTHLY_USD = 32.85  # $0.045/hr * 730h


def setup_logger(level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("finops_waste_remediator")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        formatter = logging.Formatter(
            '{"timestamp":"%(asctime)s","level":"%(levelname)s","tool":"finops_waste_remediator","message":"%(message)s"}'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(level.upper())
    logger.propagate = False
    return logger


def get_mock_waste_findings(region: str) -> list[dict[str, Any]]:
    """Realistic offline mock AWS FinOps waste & Cost Explorer anomaly findings."""
    return [
        {
            "resource_type": "EBS_VOLUME",
            "resource_id": "vol-0a1b2c3d4e5f67890",
            "region": region,
            "cost_center": DEFAULT_COST_CENTER,
            "owner": DEFAULT_OWNER,
            "application": DEFAULT_APPLICATION,
            "reason": "Unattached gp2 volume (250 GiB) idle for 29 days",
            "estimated_monthly_savings_usd": round(250 * EBS_MONTHLY_RATE_PER_GB["gp2"], 2),
            "recommended_action": "Create final snapshot, verify owner, and delete orphaned EBS volume",
            "remediated": False,
        },
        {
            "resource_type": "EBS_VOLUME",
            "resource_id": "vol-0987654321fedcba0",
            "region": region,
            "cost_center": DEFAULT_COST_CENTER,
            "owner": DEFAULT_OWNER,
            "application": DEFAULT_APPLICATION,
            "reason": "Unattached gp3 volume (500 GiB) idle for 41 days",
            "estimated_monthly_savings_usd": round(500 * EBS_MONTHLY_RATE_PER_GB["gp3"], 2),
            "recommended_action": "Snapshot and delete unattached gp3 volume",
            "remediated": False,
        },
        {
            "resource_type": "ELASTIC_IP",
            "resource_id": "eipalloc-04ab56cd78ef90123",
            "region": region,
            "cost_center": DEFAULT_COST_CENTER,
            "owner": DEFAULT_OWNER,
            "application": DEFAULT_APPLICATION,
            "reason": "Unassociated public IPv4 Elastic IP (198.51.100.42)",
            "estimated_monthly_savings_usd": IDLE_EIP_MONTHLY_USD,
            "recommended_action": "Release unassociated Elastic IP via ec2:ReleaseAddress",
            "remediated": False,
        },
        {
            "resource_type": "NAT_GATEWAY",
            "resource_id": "nat-0f1e2d3c4b5a69780",
            "region": region,
            "cost_center": DEFAULT_COST_CENTER,
            "owner": DEFAULT_OWNER,
            "application": DEFAULT_APPLICATION,
            "reason": "Non-prod redundant NAT Gateway (< 50 MB egress over 14 days)",
            "estimated_monthly_savings_usd": IDLE_NAT_GW_MONTHLY_USD,
            "recommended_action": "Consolidate to single_nat_gateway=true in non-prod Terraform module",
            "remediated": False,
        },
        {
            "resource_type": "COST_EXPLORER_ANOMALY",
            "resource_id": "anomaly-2026-12-nat-egress-01",
            "region": region,
            "cost_center": DEFAULT_COST_CENTER,
            "owner": DEFAULT_OWNER,
            "application": DEFAULT_APPLICATION,
            "reason": "Cost Explorer spike: Amazon EC2 NAT Gateway Data Processing +$182.40 above baseline",
            "estimated_monthly_savings_usd": 182.40,
            "recommended_action": "Add S3/DynamoDB VPC Gateway Endpoints ($0) to bypass NAT Gateway data processing fees",
            "remediated": False,
        },
    ]


def scan_live_aws_waste(region: str, execute: bool) -> list[dict[str, Any]]:
    """Live AWS boto3 waste scanner (invoked only when --no-dry-run is explicitly passed)."""
    if boto3 is None:
        raise RuntimeError("boto3 is required for live AWS scanning")

    findings: list[dict[str, Any]] = []
    ec2 = boto3.client("ec2", region_name=region)

    # 1. Unattached EBS volumes
    vols = ec2.describe_volumes(Filters=[{"Name": "status", "Values": ["available"]}]).get("Volumes", [])
    for vol in vols:
        size_gb = int(vol.get("Size", 0))
        vtype = vol.get("VolumeType", "gp3")
        rate = EBS_MONTHLY_RATE_PER_GB.get(vtype, 0.08)
        tags = {t["Key"]: t["Value"] for t in vol.get("Tags", [])}
        findings.append(
            {
                "resource_type": "EBS_VOLUME",
                "resource_id": vol["VolumeId"],
                "region": region,
                "cost_center": tags.get("CostCenter", "UNALLOCATED"),
                "owner": tags.get("Owner", "UNALLOCATED"),
                "application": tags.get("Application", "UNALLOCATED"),
                "reason": f"Unattached {vtype} volume ({size_gb} GiB)",
                "estimated_monthly_savings_usd": round(size_gb * rate, 2),
                "recommended_action": "Snapshot and delete unattached EBS volume",
                "remediated": False,
            }
        )

    # 2. Unassociated Elastic IPs
    for addr in ec2.describe_addresses().get("Addresses", []):
        if not addr.get("AssociationId"):
            tags = {t["Key"]: t["Value"] for t in addr.get("Tags", [])}
            remediated = False
            if execute and addr.get("AllocationId"):
                ec2.release_address(AllocationId=addr["AllocationId"])
                remediated = True
            findings.append(
                {
                    "resource_type": "ELASTIC_IP",
                    "resource_id": addr.get("AllocationId", addr.get("PublicIp", "unknown")),
                    "region": region,
                    "cost_center": tags.get("CostCenter", "UNALLOCATED"),
                    "owner": tags.get("Owner", "UNALLOCATED"),
                    "application": tags.get("Application", "UNALLOCATED"),
                    "reason": f"Unassociated Elastic IP ({addr.get('PublicIp')})",
                    "estimated_monthly_savings_usd": IDLE_EIP_MONTHLY_USD,
                    "recommended_action": "Release unassociated Elastic IP",
                    "remediated": remediated,
                }
            )

    # 3. NAT Gateways inventory (flagging multi-NAT non-prod candidates)
    for nat in ec2.describe_nat_gateways(Filters=[{"Name": "state", "Values": ["available"]}]).get("NatGateways", []):
        tags = {t["Key"]: t["Value"] for t in nat.get("Tags", [])}
        if tags.get("Environment", "").lower() in {"dev", "staging", "test"}:
            findings.append(
                {
                    "resource_type": "NAT_GATEWAY",
                    "resource_id": nat["NatGatewayId"],
                    "region": region,
                    "cost_center": tags.get("CostCenter", "UNALLOCATED"),
                    "owner": tags.get("Owner", "UNALLOCATED"),
                    "application": tags.get("Application", "UNALLOCATED"),
                    "reason": "Non-prod NAT Gateway candidate for single-NAT consolidation",
                    "estimated_monthly_savings_usd": IDLE_NAT_GW_MONTHLY_USD,
                    "recommended_action": "Evaluate single_nat_gateway=true in non-prod",
                    "remediated": False,
                }
            )

    # 4. AWS Cost Explorer Anomalies (last 7 days)
    ce = boto3.client("ce", region_name="us-east-1")
    end_date = datetime.now(timezone.utc).date()
    start_date = end_date - timedelta(days=7)
    anomalies = ce.get_anomalies(
        DateInterval={"StartDate": start_date.isoformat(), "EndDate": end_date.isoformat()}
    ).get("Anomalies", [])
    for anomaly in anomalies:
        impact = float(anomaly.get("Impact", {}).get("TotalImpact", 0.0))
        findings.append(
            {
                "resource_type": "COST_EXPLORER_ANOMALY",
                "resource_id": anomaly.get("AnomalyId", "unknown"),
                "region": region,
                "cost_center": DEFAULT_COST_CENTER,
                "owner": DEFAULT_OWNER,
                "application": DEFAULT_APPLICATION,
                "reason": f"Cost Explorer anomaly impacting ${impact:.2f}",
                "estimated_monthly_savings_usd": round(impact, 2),
                "recommended_action": "Execute runbooks/04-finops-cost-spike-triage.md",
                "remediated": False,
            }
        )

    return findings


def summarize_findings(findings: list[dict[str, Any]], *, region: str, dry_run: bool) -> dict[str, Any]:
    monthly_total = round(sum(float(f["estimated_monthly_savings_usd"]) for f in findings), 2)
    by_type: dict[str, float] = {}
    for item in findings:
        rtype = item["resource_type"]
        by_type[rtype] = round(by_type.get(rtype, 0.0) + float(item["estimated_monthly_savings_usd"]), 2)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "dry-run" if dry_run else "live",
        "region": region,
        "tags": {
            "cost_center": DEFAULT_COST_CENTER,
            "owner": DEFAULT_OWNER,
            "application": DEFAULT_APPLICATION,
        },
        "findings_count": len(findings),
        "estimated_monthly_savings_usd": monthly_total,
        "estimated_annual_savings_usd": round(monthly_total * 12, 2),
        "savings_by_category_usd": by_type,
        "findings": findings,
    }


def write_csv_report(findings: list[dict[str, Any]], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "resource_type",
        "resource_id",
        "region",
        "cost_center",
        "owner",
        "application",
        "estimated_monthly_savings_usd",
        "reason",
        "recommended_action",
        "remediated",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in findings:
            writer.writerow({k: row.get(k) for k in fieldnames})


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scan AWS FinOps waste (EBS, EIP, NAT GW, Cost Explorer anomalies) and output JSON/CSV savings."
    )
    parser.add_argument("--region", default="us-east-2", help="AWS region to scan (default: us-east-2)")
    parser.add_argument(
        "--dry-run",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Offline mock scan at $0.00 cost (default: true). Use --no-dry-run for live AWS.",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        default=False,
        help="Allow live remediation actions (ignored when --dry-run is true).",
    )
    parser.add_argument("--output-json", default=None, help="Path to write JSON savings report")
    parser.add_argument("--output-csv", default=None, help="Path to write CSV savings report")
    parser.add_argument("--log-level", default="INFO", help="Logging verbosity")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logger = setup_logger(args.log_level)

    if args.dry_run:
        if args.execute:
            logger.warning("--execute ignored because --dry-run safety mode is active")
        logger.info("Running FinOps waste audit in $0 --dry-run mode (no AWS API calls)")
        findings = get_mock_waste_findings(args.region)
    else:
        logger.info("Scanning live AWS account in region=%s (execute=%s)", args.region, args.execute)
        try:
            findings = scan_live_aws_waste(args.region, execute=args.execute)
        except (BotoCoreError, ClientError, RuntimeError) as exc:
            logger.error("Live FinOps scan failed: %s", exc)
            return 2

    report = summarize_findings(findings, region=args.region, dry_run=args.dry_run)
    rendered = json.dumps(report, indent=2)
    print(rendered)

    if args.output_json:
        json_path = Path(args.output_json)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(rendered + "\n", encoding="utf-8")
        logger.info("Wrote FinOps JSON report to %s", json_path)

    if args.output_csv:
        csv_path = Path(args.output_csv)
        write_csv_report(findings, csv_path)
        logger.info("Wrote FinOps CSV report to %s", csv_path)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
