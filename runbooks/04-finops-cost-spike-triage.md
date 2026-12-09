# Runbook 04: FinOps Cloud Cost Spike Triage & Anomaly Remediation

- **Severity:** FinOps P1 (Daily spend > 25% or > $250 above 14-day rolling baseline)
- **Owner:** Cloud FinOps & Platform SRE (Chicago, IL)
- **Automated Scanner:** `python scripts/finops_waste_remediator.py --output-json reports/finops.json --output-csv reports/finops.csv`

## 1. Detection Signals
- AWS Cost Anomaly Detection alert or Kubecost namespace spend spike.
- Weekly automated FinOps waste audit identifies unallocated tags or runaway NAT/EBS/compute spend.

## 2. Top 5 AWS Spend Spike Culprits & Rapid Triage
1. **Run the FinOps Waste & Anomaly Scanner:**
   ```bash
   python scripts/finops_waste_remediator.py --region us-east-2 --no-dry-run \
     --output-json reports/cost_triage.json --output-csv reports/cost_triage.csv
   ```
2. **Check NAT Gateway Data Processing (`$0.045/GB`):**
   - Look for EKS pods pulling large ECR/S3 artifacts or calling DynamoDB through NAT instead of free **VPC Gateway Endpoints (S3 & DynamoDB)** or ECR Interface Endpoints.
3. **Check Runaway Auto Scaling / Karpenter Node Loops:**
   ```bash
   kubectl get nodeclaims
   kubectl -n production get hpa
   ```
   - Verify `NodePool.spec.limits` (`cpu: "40"`, `memory: "80Gi"`) capped runaway scaling.
4. **Check CloudWatch Logs / Dynatrace DDU Ingestion Spike:**
   - Debug logging left enabled (`LOG_LEVEL=DEBUG`) can 10x log ingestion costs overnight.
5. **Check Unattached EBS Volumes & Idle Elastic IPs:**
   - StatefulSet PVC orphans (`Retain` reclaim policy) and unassociated IPv4 EIPs (`$3.65/mo` each).

## 3. Containment & Showback
- **Immediate Containment:** Fix runaway `LOG_LEVEL`, cap HPA/Karpenter loop, or deploy S3/DynamoDB VPC Gateway Endpoints via Terraform PR.
- **Chargeback Attribution:** Filter spend by mandatory `CostCenter` and `Owner` tags (`providers.tf` `default_tags` + Kubecost labels) and post the CSV savings report to `#finops-alerts` with owner action items.
