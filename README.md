# cloud-sre-finops-automation

[![SRE & FinOps CI](https://img.shields.io/badge/CI-Pytest%20%2B%20Dry--Run%20CLI%20%240-brightgreen)](#zero-dollar-cli-execution--sample-outputs)
[![Python 3.12](https://img.shields.io/badge/Python-3.11%2B%20Boto3-3776AB?logo=python)](./scripts/)
[![OpenTelemetry](https://img.shields.io/badge/Observability-OpenTelemetry%20%2B%20Dynatrace%20OTLP-425CC7)](./observability/otel-collector-config.yaml)

Production-grade **Cloud SRE, Observability, and FinOps Automation Toolkit** built in Python 3.11+ (`boto3`, `argparse`, structured JSON logging, full type annotations), paired with **OpenTelemetry + Dynatrace OTLP / OneAgent** configurations and four battle-tested **Root Cause Analysis (RCA) Incident Runbooks**.

> [!NOTE]
> **Safe by Default ($0 Cost):** Every CLI tool defaults to `--dry-run` mode with realistic offline AWS/EKS/Dynatrace payloads so engineers and public GitHub Actions CI workflows can test and validate all functionality at **$0.00 cost** without live cloud credentials or paid SaaS tokens.

---

## Observability & Automated Rollback Architecture

```mermaid
flowchart LR
    Apps["EKS Microservices & EC2<br/>(/metrics + OTLP Traces/Logs)"] --> OTel["OpenTelemetry Collector<br/>(memory_limiter + attributes/finops_filter + batch)"]
    OTel -->|Local $0 Dev| Prom["Prometheus ($0 Local)<br/>docker-compose.observability.yml"]
    OTel -.->|Enterprise Prod OTLP| DT["Dynatrace SaaS + OneAgent<br/>(Davis AI & SLO Engine)"]
    DT --> Gate["dynatrace_slo_checker.py<br/>(Burn-Rate Gate)"]
    Prom --> Gate
    Gate -->|Burn Rate > 14.4x -> Exit 2| Rollback["Harness / GitHub Actions<br/>Automatic Canary Rollback"]
    AWS["AWS APIs (ELBv2, EC2, EKS, Cost Explorer)"] --> SRE["alb_eks_health_auditor.py<br/>finops_waste_remediator.py"]
    SRE --> Reports["Incident Triage JSON &<br/>FinOps Savings CSV/JSON"]
```

---

## Repository Structure

```text
cloud-sre-finops-automation/
├── scripts/
│   ├── alb_eks_health_auditor.py           # Audits ALB unhealthy targets + EKS CrashLoopBackOff/OOMKilled pods
│   ├── finops_waste_remediator.py          # Scans idle EBS, EIP, NAT GW & Cost Explorer anomalies -> JSON & CSV
│   └── dynatrace_slo_checker.py            # Evaluates SLO error-budget burn rate -> exits 2 on breach for rollback
├── tests/
│   └── test_scripts.py                     # Pytest suite verifying dry-run, CSV/JSON reports & non-zero rollback gate
├── observability/
│   ├── otel-collector-config.yaml          # Local $0 Prometheus pipeline + documented Dynatrace OTLP exporter
│   ├── prometheus.yml                      # Local Prometheus scrape config
│   ├── dynatrace-oneagent-values.yaml      # Production EKS Dynatrace Operator / OneAgent Helm values
│   └── docker-compose.observability.yml    # $0 local OTel Collector + Prometheus stack
├── runbooks/
│   ├── 01-alb-502-bad-gateway.md
│   ├── 02-eks-pod-crashloop-oom.md
│   ├── 03-route53-dr-failover.md
│   └── 04-finops-cost-spike-triage.md
├── adr/
│   └── ADR-001-opentelemetry-vendor-neutrality.md
├── .github/workflows/
│   └── sre-finops-ci.yml                   # Always-green $0 CI running pytest & --dry-run CLI verification
├── requirements.txt
└── SECURITY.md
```

---

## Zero-Dollar CLI Execution & Sample Outputs

### 1. ALB & EKS Incident Health Auditor (`--dry-run`)
```bash
python scripts/alb_eks_health_auditor.py --dry-run
```
```json
{
  "mode": "dry-run",
  "region": "us-east-2",
  "eks_cluster": "finops-ha-core-prod-eks",
  "overall_status": "CRITICAL",
  "summary": {
    "alb_targets_total": 3,
    "alb_targets_unhealthy": 1,
    "eks_pods_total": 3,
    "eks_pods_failing": 2
  }
}
```

### 2. FinOps Waste Scanner & Cost Explorer Anomaly Report (`--dry-run`)
```bash
python scripts/finops_waste_remediator.py --dry-run \
  --output-json reports/finops_savings.json \
  --output-csv reports/finops_savings.csv
```
```json
{
  "mode": "dry-run",
  "region": "us-east-2",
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

### 3. Dynatrace / OpenTelemetry SLO Rollback Gate (`--dry-run`)
```bash
# Healthy release -> exit code 0 (PROMOTE_CANARY)
python scripts/dynatrace_slo_checker.py --dry-run --service finops-orders-api

# Simulated fast-burn breach -> exit code 2 (ROLLBACK_REQUIRED)
python scripts/dynatrace_slo_checker.py --dry-run --simulate-breach
```

### 4. Local $0 Observability Stack & Pytest
```bash
pip install -r requirements.txt
pytest -v
docker compose -f observability/docker-compose.observability.yml up
```
