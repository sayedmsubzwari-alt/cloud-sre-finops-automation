#!/usr/bin/env python3
"""ALB & EKS Incident Health Auditor.

Audits AWS Application Load Balancer (ALB) target group health and Amazon EKS pod
failure states (CrashLoopBackOff, OOMKilled, ImagePullBackOff) and emits a structured
incident triage JSON report.

Defaults to `--dry-run` mode ($0.00 cost, zero AWS credentials required) using realistic
sanitized enterprise payloads so CI pipelines and local demos work deterministically.
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:  # pragma: no cover
    boto3 = None
    BotoCoreError = Exception
    ClientError = Exception

SANITIZED_METADATA: dict[str, str] = {
    "cost_center": "CC-401-PLATFORM",
    "owner": "platform-sre-team",
    "application": "core-platform-api",
    "domain": "api.example.com",
}


def setup_logger(level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("alb_eks_health_auditor")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        formatter = logging.Formatter(
            '{"timestamp":"%(asctime)s","level":"%(levelname)s","tool":"alb_eks_health_auditor","message":"%(message)s"}'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(level.upper())
    logger.propagate = False
    return logger


def get_mock_alb_targets() -> list[dict[str, Any]]:
    """Realistic offline mock ALB target group health payload for api.example.com."""
    return [
        {
            "target_group": "core-platform-api-prod-tg",
            "domain": "api.example.com",
            "target_id": "10.20.32.41",
            "port": 8080,
            "availability_zone": "us-east-2a",
            "state": "healthy",
            "reason": None,
            "description": "Target passed HTTP 200 /health check",
        },
        {
            "target_group": "core-platform-api-prod-tg",
            "domain": "api.example.com",
            "target_id": "10.20.48.87",
            "port": 8080,
            "availability_zone": "us-east-2b",
            "state": "unhealthy",
            "reason": "Target.ResponseCodeMismatch",
            "description": "Health checks failed with these codes: [502]",
        },
        {
            "target_group": "core-platform-api-prod-tg",
            "domain": "api.example.com",
            "target_id": "10.20.64.19",
            "port": 8080,
            "availability_zone": "us-east-2c",
            "state": "healthy",
            "reason": None,
            "description": "Target passed HTTP 200 /health check",
        },
    ]


def get_mock_eks_pods() -> list[dict[str, Any]]:
    """Realistic offline mock EKS 1.31+ pod status payload."""
    return [
        {
            "namespace": "production",
            "pod": "core-platform-api-7f9d8c4b6-9xk2p",
            "application": "core-platform-api",
            "node": "ip-10-20-32-101.us-east-2.compute.internal",
            "phase": "Running",
            "container_state": "Running",
            "restart_count": 0,
            "termination_reason": None,
        },
        {
            "namespace": "production",
            "pod": "core-platform-api-7f9d8c4b6-m4q7r",
            "application": "core-platform-api",
            "node": "ip-10-20-48-204.us-east-2.compute.internal",
            "phase": "Running",
            "container_state": "CrashLoopBackOff",
            "restart_count": 6,
            "termination_reason": "OOMKilled",
        },
        {
            "namespace": "production",
            "pod": "core-platform-api-worker-5d8f7b9c2-t8v1n",
            "application": "core-platform-api",
            "node": "ip-10-20-64-112.us-east-2.compute.internal",
            "phase": "Pending",
            "container_state": "ImagePullBackOff",
            "restart_count": 0,
            "termination_reason": "ErrImagePull",
        },
    ]


def fetch_live_alb_targets(region: str, target_group_arn: str | None) -> list[dict[str, Any]]:
    if boto3 is None:
        raise RuntimeError("boto3 is required for live AWS ALB auditing")
    client = boto3.client("elbv2", region_name=region)
    tgs: list[dict[str, Any]]
    if target_group_arn:
        tgs = [{"TargetGroupArn": target_group_arn, "TargetGroupName": target_group_arn.split("/")[-2]}]
    else:
        tgs = client.describe_target_groups().get("TargetGroups", [])

    results: list[dict[str, Any]] = []
    for tg in tgs:
        health_resp = client.describe_target_health(TargetGroupArn=tg["TargetGroupArn"])
        for desc in health_resp.get("TargetHealthDescriptions", []):
            th = desc.get("TargetHealth", {})
            target = desc.get("Target", {})
            results.append(
                {
                    "target_group": tg.get("TargetGroupName", tg["TargetGroupArn"]),
                    "domain": SANITIZED_METADATA["domain"],
                    "target_id": target.get("Id"),
                    "port": target.get("Port"),
                    "availability_zone": target.get("AvailabilityZone"),
                    "state": th.get("State"),
                    "reason": th.get("Reason"),
                    "description": th.get("Description"),
                }
            )
    return results


def fetch_live_eks_pods(namespace: str) -> list[dict[str, Any]]:
    cmd = ["kubectl", "get", "pods", "-n", namespace, "-o", "json"]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    raw = json.loads(proc.stdout)
    pods: list[dict[str, Any]] = []
    for item in raw.get("items", []):
        meta = item.get("metadata", {})
        labels = meta.get("labels", {})
        status = item.get("status", {})
        c_statuses = status.get("containerStatuses", [])
        c_state = "Unknown"
        restarts = 0
        term_reason = None
        if c_statuses:
            c0 = c_statuses[0]
            restarts = int(c0.get("restartCount", 0))
            waiting = c0.get("state", {}).get("waiting", {})
            terminated = c0.get("lastState", {}).get("terminated", {})
            if waiting:
                c_state = waiting.get("reason", "Waiting")
            elif c0.get("state", {}).get("running"):
                c_state = "Running"
            term_reason = terminated.get("reason")
        pods.append(
            {
                "namespace": meta.get("namespace", namespace),
                "pod": meta.get("name"),
                "application": labels.get("app.kubernetes.io/name", labels.get("app", SANITIZED_METADATA["application"])),
                "node": item.get("spec", {}).get("nodeName"),
                "phase": status.get("phase"),
                "container_state": c_state,
                "restart_count": restarts,
                "termination_reason": term_reason,
            }
        )
    return pods


def build_triage_report(
    alb_targets: list[dict[str, Any]],
    eks_pods: list[dict[str, Any]],
    *,
    region: str,
    cluster: str,
    dry_run: bool,
) -> dict[str, Any]:
    unhealthy_targets = [t for t in alb_targets if t.get("state") != "healthy"]
    critical_pod_states = {"CrashLoopBackOff", "OOMKilled", "ImagePullBackOff", "ErrImagePull"}
    failing_pods = [
        p
        for p in eks_pods
        if p.get("container_state") in critical_pod_states
        or p.get("termination_reason") in critical_pod_states
        or int(p.get("restart_count", 0)) >= 3
    ]

    recommendations: list[dict[str, str]] = []
    for target in unhealthy_targets:
        recommendations.append(
            {
                "component": f"ALB:{target['target_group']}:{target['target_id']}",
                "severity": "HIGH",
                "runbook": "runbooks/01-alb-502-bad-gateway.md",
                "action": (
                    f"Target returned {target.get('reason')}. Verify target port, security group ingress, "
                    "keep-alive timeout alignment, and /health probe latency."
                ),
            }
        )
    for pod in failing_pods:
        recommendations.append(
            {
                "component": f"EKS:{pod['namespace']}/{pod['pod']}",
                "severity": "CRITICAL" if pod.get("termination_reason") == "OOMKilled" else "HIGH",
                "runbook": "runbooks/02-eks-pod-crashloop-oom.md",
                "action": (
                    f"Pod state={pod.get('container_state')}, last_termination={pod.get('termination_reason')}, "
                    f"restarts={pod.get('restart_count')}. Inspect kubectl describe/logs and memory limits."
                ),
            }
        )

    overall_status = "HEALTHY"
    if failing_pods or unhealthy_targets:
        overall_status = "DEGRADED"
    if any(r["severity"] == "CRITICAL" for r in recommendations):
        overall_status = "CRITICAL"

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "dry-run" if dry_run else "live",
        "region": region,
        "eks_cluster": cluster,
        "tags": dict(SANITIZED_METADATA),
        "overall_status": overall_status,
        "summary": {
            "alb_targets_total": len(alb_targets),
            "alb_targets_unhealthy": len(unhealthy_targets),
            "eks_pods_total": len(eks_pods),
            "eks_pods_failing": len(failing_pods),
        },
        "unhealthy_alb_targets": unhealthy_targets,
        "failing_eks_pods": failing_pods,
        "triage_recommendations": recommendations,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit AWS ALB target group health and EKS pod failures into an incident triage JSON report."
    )
    parser.add_argument("--region", default="us-east-2", help="AWS region (default: us-east-2)")
    parser.add_argument("--cluster", default="core-platform-prod-eks", help="Amazon EKS cluster name")
    parser.add_argument("--namespace", default="production", help="Kubernetes namespace to inspect")
    parser.add_argument("--target-group-arn", default=None, help="Optional specific ALB Target Group ARN")
    parser.add_argument(
        "--dry-run",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Use realistic offline mock AWS/EKS payloads ($0.00 cost, default: true). Pass --no-dry-run for live AWS.",
    )
    parser.add_argument("--output", default=None, help="Optional path to write triage JSON report")
    parser.add_argument(
        "--fail-on-critical",
        action="store_true",
        default=False,
        help="Exit with code 1 if overall_status is CRITICAL (useful for CI/CD gates).",
    )
    parser.add_argument("--log-level", default="INFO", help="Logging verbosity")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logger = setup_logger(args.log_level)

    if args.dry_run:
        logger.info("Running in $0 --dry-run mode with simulated ALB and EKS incident payloads")
        alb_targets = get_mock_alb_targets()
        eks_pods = get_mock_eks_pods()
    else:
        logger.info("Running in LIVE mode against AWS region=%s cluster=%s", args.region, args.cluster)
        try:
            alb_targets = fetch_live_alb_targets(args.region, args.target_group_arn)
            eks_pods = fetch_live_eks_pods(args.namespace)
        except (BotoCoreError, ClientError, subprocess.SubprocessError, RuntimeError) as exc:
            logger.error("Live audit failed: %s", exc)
            return 2

    report = build_triage_report(
        alb_targets,
        eks_pods,
        region=args.region,
        cluster=args.cluster,
        dry_run=args.dry_run,
    )
    rendered = json.dumps(report, indent=2)
    print(rendered)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
        logger.info("Wrote triage JSON report to %s", out_path)

    if args.fail_on_critical and report["overall_status"] == "CRITICAL":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
