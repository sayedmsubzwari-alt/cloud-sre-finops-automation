# Runbook 03: Route 53 Multi-Region Disaster Recovery (DR) Failover

- **Severity:** SEV-1 (Regional AWS Outage in `us-east-2`)
- **Target RTO / RPO:** RTO < 5 minutes | RPO < 5 minutes
- **Owner:** Platform SRE & Cloud Architecture (Chicago, IL)

## 1. Trigger Criteria
- AWS Health Dashboard confirms regional degradation in `us-east-2` (ALB, EKS control plane, or multi-AZ networking outage).
- Primary Route 53 Health Check (`finops-ha-core-prod-primary-hc`) reports `UNHEALTHY` across 3 consecutive 30-second intervals (`90s`).
- Synthetic Dynatrace checks from Midwest/East/West probes confirm > 50% 5xx failure rate.

## 2. Automatic Failover Verification (Expected Behavior)
Route 53 Active-Passive DNS Failover (`modules/route53-dr`) automatically stops serving the `PRIMARY` Alias record and shifts resolution to the `SECONDARY` ALB in `us-west-2`:
```bash
# 1. Check Route 53 health check status
aws route53 get-health-check-status --health-check-id <PRIMARY_HC_ID>

# 2. Verify authoritative DNS resolution shifted to us-west-2 secondary ALB
dig +short api.finops-demo.example.com
```

## 3. Manual Override (If Primary Is "Gray-Failing" Partially)
If `/health` returns 200 but application transactions fail due to downstream `us-east-2` latency:
1. Invert the primary Route 53 health check (`--inverted`) to force immediate failover to `us-west-2`:
   ```bash
   aws route53 update-health-check --health-check-id <PRIMARY_HC_ID> --inverted
   ```
2. Scale up `us-west-2` EKS/ASG warm standby capacity to match full production load (`desired_capacity = 6+`).
3. Verify DynamoDB table availability / Global Table replication lag or restore latest PITR snapshot if required.

## 4. Controlled Failback Procedure (Post-Outage)
**Do NOT fail back immediately upon AWS green status.**
1. Confirm `us-east-2` AWS Health is green for >= 30 minutes and all ALB/EKS pods pass `alb_eks_health_auditor.py`.
2. Reconcile any state divergence written in `us-west-2` back to `us-east-2`.
3. Remove `--inverted` flag (if manually set) and monitor `dynatrace_slo_checker.py` burn rate for 30 minutes post-failback.
