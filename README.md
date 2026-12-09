# cloud-sre-finops-automation

![CI Status](https://github.com/YOUR_GITHUB_USERNAME/cloud-sre-finops-automation/actions/workflows/sre-finops-ci.yml/badge.svg)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B%20%7C%20Boto3-3776AB?logo=python)](./scripts/)
[![OpenTelemetry & Dynatrace](https://img.shields.io/badge/Observability-OpenTelemetry%20%2B%20Dynatrace%20OTLP-425CC7)](./observability/otel-collector-config.yaml)
[![$0 Dry-Run Default](https://img.shields.io/badge/Execution-%240.00%20Dry--Run%20Default-success)](#0-local-execution-guide--sample---dry-run-outputs)

> [!IMPORTANT]
> **Confidentiality & Sanitized Reference Architecture**
> All proprietary client application code, internal endpoints, AWS account IDs, and credentials are strictly omitted in compliance with enterprise NDA obligations. This public repository reproduces the production **Site Reliability Engineering (SRE), OpenTelemetry + Dynatrace observability, automated SLO rollback gating, and AWS FinOps waste-remediation patterns** operated across **4.5+ years** of enterprise AWS, DevOps, and FinOps engineering using standardized sanitized identifiers (`CostCenter = "CC-401-PLATFORM"`, `Owner = "platform-sre-team"`, `Application = "core-platform-api"`, and RFC 2606 domain `api.example.com`).

Production-grade **Cloud SRE, Observability, and FinOps Automation Toolkit** built in **Python 3.11+** (`argparse`, `boto3`, full type annotations, structured JSON logging), paired with vendor-neutral **OpenTelemetry Collector + Dynatrace OTLP / OneAgent** configurations and four concise **Root Cause Analysis (RCA) Incident Runbooks**.

> [!WARNING]
> **$0 Execution Guarantee & Zero Accidental Cloud Billing**
> Every CLI script strictly defaults to `--dry-run` mode (`default=True`), returning realistic mock AWS/EKS/Dynatrace payloads at **$0.00 cost** without requiring AWS credentials or paid Dynatrace SaaS API tokens. Never run live cloud provisioning (`terraform apply`, `aws cloudformation deploy`, `eksctl create cluster`) or `--no-dry-run --execute` remediation against a live AWS account without explicit authorization—live Amazon EKS control planes (`$0.10/hr`), NAT Gateways (`$0.045/hr` + `$0.045/GB`), EC2/ALB resources, and SaaS APM ingestion incur real cloud charges.

---

## Observability, SLO Gate & FinOps Automation Architecture

```mermaid
flowchart LR
    Apps["core-platform-api (api.example.com) on EKS 1.31+"] --> OTel["OpenTelemetry Collector (memory_limiter + attributes/finops_filter + batch)"]
    OTel -->|"Local $0 Stack"| Prom["Prometheus (docker-compose.observability.yml)"]
    OTel -.->|"Enterprise Prod OTLP"| DT["Dynatrace SaaS + OneAgent (Davis AI & SLO API v2)"]
    Prom --> Gate["dynatrace_slo_checker.py (Error-Budget Burn-Rate Gate)"]
    DT --> Gate
    Gate -->|"Burn Rate <= 14.4x (Exit 0)"| Promote["Promote Canary Release"]
    Gate -->|"Burn Rate > 14.4x (Exit 2)"| Rollback["Automated Harness / GitHub Actions Rollback"]
    AWS["AWS APIs (ELBv2, EC2, EKS, Cost Explorer)"] --> SRE["alb_eks_health_auditor.py & finops_waste_remediator.py"]
    SRE --> Reports["Incident Triage JSON + FinOps Savings JSON/CSV (CC-401-PLATFORM)"]
```

---

## Repository Layout

```text
cloud-sre-finops-automation/
├── .github/workflows/
│   └── sre-finops-ci.yml                   # Always-green $0 CI (pytest + YAML check + --dry-run CLI gates)
├── adr/
│   └── ADR-001-opentelemetry-vendor-neutrality.md
├── observability/
│   ├── otel-collector-config.yaml          # Open-source Prometheus/OTLP pipeline + Dynatrace OTLP exporter block
│   ├── dynatrace-oneagent-values.yaml      # EKS 1.31+ Dynatrace Operator / OneAgent CloudNative FullStack values
│   ├── docker-compose.observability.yml    # $0 local OpenTelemetry Collector + Prometheus stack
│   └── prometheus.yml                      # Local Prometheus scrape configuration
├── runbooks/
│   ├── 01-alb-502-bad-gateway.md           # ALB 502 triage, keep-alive alignment & target health recovery
│   ├── 02-eks-pod-crashloop-oom.md         # EKS CrashLoopBackOff / Exit 137 OOMKilled diagnosis & remediation
│   ├── 03-route53-dr-failover.md           # Multi-region Route 53 failover & controlled failback for api.example.com
│   └── 04-finops-cost-spike-triage.md      # NAT GW, Karpenter v1 limits, DDU cardinality & waste attribution
├── scripts/
│   ├── alb_eks_health_auditor.py           # Audits ALB target health + EKS CrashLoopBackOff/OOMKilled -> Triage JSON
│   ├── finops_waste_remediator.py          # Scans unattached EBS, idle EIP, NAT GW & Cost Explorer anomalies -> JSON/CSV
│   ├── dynatrace_slo_checker.py            # Evaluates SLO burn rate -> exits 2 on breach to trigger CI/CD rollback
│   └── requirements.txt                    # Python 3.11+ CLI dependencies
├── tests/
│   └── test_scripts.py                     # Pytest suite covering healthy/breached dry-run gates & CSV/JSON outputs
├── .gitignore
├── requirements.txt
└── SECURITY.md
```

---

## $0 Local Execution Guide & Sample `--dry-run` Outputs

### Prerequisites ($0 Open-Source Stack)
- Python `3.11+`
- Optional: Docker Compose (to run the local `$0` OpenTelemetry Collector + Prometheus stack)

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate | Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -v
```

### 1. ALB & EKS Incident Health Auditor (`scripts/alb_eks_health_auditor.py`)
Correlates unhealthy AWS ALB targets (`502 Bad Gateway`) with failing EKS pods (`CrashLoopBackOff`, `OOMKilled`, `ImagePullBackOff`) and maps each finding directly to an actionable RCA runbook.

```bash
python scripts/alb_eks_health_auditor.py --dry-run
```
```json
{
  "mode": "dry-run",
  "region": "us-east-2",
  "eks_cluster": "core-platform-prod-eks",
  "tags": {
    "cost_center": "CC-401-PLATFORM",
    "owner": "platform-sre-team",
    "application": "core-platform-api",
    "domain": "api.example.com"
  },
  "overall_status": "CRITICAL",
  "summary": {
    "alb_targets_total": 3,
    "alb_targets_unhealthy": 1,
    "eks_pods_total": 3,
    "eks_pods_failing": 2
  }
}
```

### 2. FinOps Waste Scanner & Cost Explorer Anomaly Report (`scripts/finops_waste_remediator.py`)
Scans unattached EBS volumes, unassociated IPv4 Elastic IPs (`$3.65/mo`), redundant non-prod NAT Gateways (`$32.85/mo`), and AWS Cost Explorer spend anomalies, exporting both JSON and finance-ready CSV showback reports.

```bash
python scripts/finops_waste_remediator.py --dry-run \
  --output-json reports/finops_savings.json \
  --output-csv reports/finops_savings.csv
```
```json
{
  "mode": "dry-run",
  "region": "us-east-2",
  "tags": {
    "cost_center": "CC-401-PLATFORM",
    "owner": "platform-sre-team",
    "application": "core-platform-api"
  },
  "findings_count": 5,
  "estimated_monthly_savings_usd": 283.9,
  "estimated_annual_savings_usd": 3406.8,
  "savings_by_category_usd": {
    "EBS_VOLUME": 65.0,
    "ELASTIC_IP": 3.65,
    "NAT_GATEWAY": 32.85,
    "COST_EXPLORER_ANOMALY": 182.4
  }
}
```

### 3. Dynatrace / OpenTelemetry SLO Rollback Gate (`scripts/dynatrace_slo_checker.py`)
Evaluates Google SRE fast-burn (`14.4x` 1-hour window) and remaining error-budget thresholds (`25%` floor). Exits `0` (`PROMOTE_CANARY`) when healthy and exits `2` (`ROLLBACK_REQUIRED`) when breached to trigger automated canary rollback in Harness or GitHub Actions.

```bash
# Healthy canary evaluation -> exit code 0 (PROMOTE_CANARY)
python scripts/dynatrace_slo_checker.py --dry-run --service core-platform-api

# Breached error-budget evaluation -> exit code 2 (ROLLBACK_REQUIRED)
python scripts/dynatrace_slo_checker.py --dry-run --simulate-breach
```
```json
{
  "mode": "dry-run",
  "decision": "ROLLBACK_REQUIRED",
  "thresholds": {
    "max_burn_rate_1h": 14.4,
    "min_error_budget_remaining_percent": 25.0
  },
  "snapshot": {
    "service": "core-platform-api",
    "endpoint": "https://api.example.com",
    "cost_center": "CC-401-PLATFORM",
    "owner": "platform-sre-team",
    "source": "dynatrace-otlp-mock",
    "slo_target_percent": 99.9,
    "current_sli_percent": 98.42,
    "error_budget_remaining_percent": 12.5,
    "burn_rate_1h": 15.8,
    "burn_rate_6h": 7.2,
    "p99_latency_ms": 842.0,
    "http_5xx_rate_percent": 1.58
  },
  "breaches": [
    "1h burn rate 15.8x exceeded max threshold 14.4x",
    "Error budget remaining 12.5% dropped below minimum 25.0%"
  ]
}
```

### 4. Local `$0` OpenTelemetry Collector + Prometheus Stack
```bash
docker compose -f observability/docker-compose.observability.yml up -d
# OTLP gRPC: localhost:4317 | OTLP HTTP: localhost:4318 | Prometheus UI: http://localhost:9090
docker compose -f observability/docker-compose.observability.yml down
```
