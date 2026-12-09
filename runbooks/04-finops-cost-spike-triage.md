# Runbook 04: FinOps Cloud Cost Spike Triage & Anomaly Remediation

- **Severity:** FinOps P1 (Daily spend > 25% or > $250 above 14-day rolling baseline)
- **Owner / CostCenter:** `platform-sre-team` / `CC-401-PLATFORM` (`Application = "core-platform-api"`)
- **Automated Scanner:** `python scripts/finops_waste_remediator.py --dry-run --output-json reports/finops.json --output-csv reports/finops.csv`

## 1. Detection Signals
- AWS Cost Anomaly Detection alert or Kubecost namespace spend spike for `CC-401-PLATFORM`.
- Weekly automated FinOps waste audit identifies unallocated tags or runaway NAT Gateway, EBS, or compute spend.

## 2. Top 5 AWS Spend Spike Culprits & Rapid Triage
1. **Run the FinOps Waste & Anomaly Scanner** (`--dry-run` runs offline at `$0.00`; `--no-dry-run` performs read-only `ec2:Describe*` / `ce:GetAnomalies` calls):
   ```bash
   # Offline $0 dry-run report generation
   python scripts/finops_waste_remediator.py --dry-run \
     --output-json reports/cost_triage.json --output-csv reports/cost_triage.csv

   # Live read-only AWS scan (do NOT pass --execute without approved change ticket)
   python scripts/finops_waste_remediator.py --region us-east-2 --no-dry-run \
     --output-json reports/cost_triage.json --output-csv reports/cost_triage.csv
   ```
2. **Check NAT Gateway Hourly & Data Processing Fees (`$0.045/hr` + `$0.045/GB`):**
   - Look for EKS pods pulling container images or S3/DynamoDB payloads across NAT Gateways instead of **$0 VPC Gateway Endpoints (S3 & DynamoDB)** or ECR VPC Interface Endpoints.
   - Verify non-production environments consolidate to a single NAT Gateway (`single_nat_gateway = true`).
3. **Check Runaway Auto Scaling / Karpenter `karpenter.sh/v1` Node Loops:**
   ```bash
   kubectl get nodepools.karpenter.sh,nodeclaims.karpenter.sh
   kubectl -n production get hpa
   ```
   - Verify `NodePool.spec.limits` (`cpu` and `memory` ceilings) and `autoscaling/v2` HPA `maxReplicas` prevented unbounded node provisioning.
4. **Check CloudWatch Logs / Dynatrace DDU Ingestion Spike:**
   - Verbose debug logging (`LOG_LEVEL=DEBUG`) or unfiltered high-cardinality attributes bypassing `observability/otel-collector-config.yaml` (`attributes/finops_filter`).
5. **Check Unattached EBS Volumes & Unassociated Elastic IPs:**
   - Orphaned `gp2`/`gp3` volumes from deleted StatefulSets and unassociated public IPv4 Elastic IPs (`$3.65/mo` each).

## 3. Containment & Showback Attribution
- **Immediate Containment:** Revert `LOG_LEVEL=INFO`, cap runaway HPA/Karpenter loop, or deploy S3/DynamoDB VPC Gateway Endpoints via Terraform PR (`provider "aws" { default_tags { ... } }`).
- **Chargeback Attribution:** Group findings by `CostCenter = "CC-401-PLATFORM"`, `Owner = "platform-sre-team"`, and `Application = "core-platform-api"`, then attach the generated CSV savings report to the engineering sprint action items.
