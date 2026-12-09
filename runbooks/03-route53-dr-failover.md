# Runbook 03: Route 53 Multi-Region Disaster Recovery (DR) Failover

- **Severity:** SEV-1 (Regional AWS Outage in Primary `us-east-2`)
- **Domain / Service:** `api.example.com` (`core-platform-api`)
- **Target RTO / RPO:** RTO < 5 minutes | RPO < 5 minutes
- **Owner / CostCenter:** `platform-sre-team` / `CC-401-PLATFORM`

## 1. Trigger Criteria
- AWS Health Dashboard confirms regional degradation in `us-east-2` (ALB, EKS control plane, or multi-AZ networking outage).
- Primary Route 53 Health Check (`core-platform-prod-primary-hc`) reports `UNHEALTHY` across 3 consecutive 30-second intervals (`90s`).
- Synthetic Dynatrace probes confirm > 50% HTTP 5xx failure rate on `https://api.example.com/health`.

## 2. Automatic Failover Verification (Expected Behavior)
Route 53 Active-Passive DNS Failover automatically stops serving the `PRIMARY` Alias record (`us-east-2`) and shifts resolution of `api.example.com` to the `SECONDARY` DR ALB (`us-west-2`):
```bash
# 1. Check Route 53 health check status
aws route53 get-health-check-status --health-check-id <PRIMARY_HC_ID>

# 2. Verify authoritative DNS resolution shifted to us-west-2 secondary ALB
dig +short api.example.com
```

## 3. Manual Override (If Primary Is "Gray-Failing" Partially)
If `/health` returns HTTP 200 but business transactions fail due to downstream regional latency:
1. Invert the primary Route 53 health check (`--inverted`) to force immediate DNS failover to `us-west-2`:
   ```bash
   aws route53 update-health-check --health-check-id <PRIMARY_HC_ID> --inverted
   ```
2. Scale up `us-west-2` warm standby EKS / ASG capacity to match full production load (note: scaling live EC2/EKS compute in `us-west-2` incurs standard hourly AWS compute and NAT data-processing charges during active DR events).
3. Verify DynamoDB Global Table replication lag (`ReplicationLatency`) or point-in-time recovery (PITR) readiness.

## 4. Controlled Failback Procedure (Post-Outage)
**Do NOT fail back immediately upon initial AWS green status.**
1. Confirm `us-east-2` AWS Health is green for >= 30 minutes and all ALB targets and EKS pods pass `alb_eks_health_auditor.py`.
2. Reconcile any state written in `us-west-2` back to `us-east-2`.
3. Remove `--inverted` flag (if manually set) and monitor `dynatrace_slo_checker.py` burn rate for 30 minutes post-failback.
