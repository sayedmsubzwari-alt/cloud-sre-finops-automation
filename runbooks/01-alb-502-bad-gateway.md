# Runbook 01: ALB 502 Bad Gateway Triage & Mitigation

- **Severity:** SEV-1 / SEV-2
- **Service / Endpoint:** `core-platform-api` (`https://api.example.com`)
- **Owner / CostCenter:** `platform-sre-team` / `CC-401-PLATFORM`
- **Automated Triage Tool:** `python scripts/alb_eks_health_auditor.py --dry-run`

## 1. Symptoms & Alert Triggers
- CloudWatch / Dynatrace alert: `HTTPCode_ELB_502_Count > 10` over 2 consecutive 1-minute periods on `api.example.com`.
- Clients receive `502 Bad Gateway` while ALB Target Group (`core-platform-api-prod-tg`) reports `Target.ResponseCodeMismatch` or `Target.FailedHealthChecks`.

## 2. Immediate Triage Commands (First 5 Minutes)
1. **Run the automated ALB + EKS auditor** (defaults to `$0` `--dry-run`; pass `--no-dry-run` only against authorized live AWS/EKS environments):
   ```bash
   # Safe $0 dry-run simulation
   python scripts/alb_eks_health_auditor.py --dry-run

   # Live production triage (requires read-only IAM & kubeconfig)
   python scripts/alb_eks_health_auditor.py --region us-east-2 --cluster core-platform-prod-eks --no-dry-run
   ```
2. **Inspect ALB Target Health & Access Logs:**
   ```bash
   aws elbv2 describe-target-health --target-group-arn <TG_ARN>
   ```
3. **Verify Idle Timeout vs. App Keep-Alive Alignment:**
   - ALB default idle timeout is `60s`. Ensure Uvicorn/Gunicorn/Nginx keep-alive timeout exceeds ALB idle timeout (`>= 65s`) to prevent race-condition TCP resets (`502`).
4. **Verify EKS Pod Readiness & `preStop` Drain:**
   ```bash
   kubectl -n production get pods -l app.kubernetes.io/name=core-platform-api -o wide
   kubectl -n production get endpoints core-platform-api
   ```

## 3. Root Cause Checklist
- [ ] Target prematurely closed keep-alive connection (`uvicorn --timeout-keep-alive` < ALB idle timeout).
- [ ] Container crashed (`OOMKilled`) mid-request (see [Runbook 02](./02-eks-pod-crashloop-oom.md)).
- [ ] Missing `preStop` sleep or `deregistration_delay` during Karpenter Spot node drain / rolling deployment.
- [ ] Security Group rule drift blocking ALB SG -> Pod/EC2 port `8080`.
- [ ] Malformed HTTP response headers dropped by ALB (`drop_invalid_header_fields = true`).

## 4. Mitigation & Recovery
- If introduced by a recent release, verify SLO burn rate via `python scripts/dynatrace_slo_checker.py` and trigger immediate rollback via Harness (`StageRollback`) or `kubectl rollout undo deployment/core-platform-api -n production`.
- Confirm `HTTPCode_ELB_502_Count == 0` for 10 minutes before resolving incident.
- Open a blameless Post-Incident Review (PIR) within 48 hours.
