# Runbook 02: EKS Pod CrashLoopBackOff & OOMKilled Recovery

- **Severity:** SEV-2 (SEV-1 if replica count drops below PDB `minAvailable: 2`)
- **Owner:** Platform SRE (Chicago, IL)
- **Automated Triage Tool:** `python scripts/alb_eks_health_auditor.py --namespace production`

## 1. Symptoms & Alert Triggers
- Kubernetes pod stuck in `CrashLoopBackOff` with `Last State: Terminated (Reason: OOMKilled, Exit Code: 137)`.
- Dynatrace / Prometheus alert: `kube_pod_container_status_restarts_total` increasing rapidly.

## 2. Immediate Diagnosis
```bash
# 1. Identify failing pods and restart reasons
kubectl -n production get pods -l app=finops-orders-api

# 2. Inspect OOM events, exit code 137, and cgroup limits
kubectl -n production describe pod <POD_NAME>

# 3. Pull previous crashed container logs before backoff hides stdout
kubectl -n production logs <POD_NAME> --previous --tail=200

# 4. Check live memory working set vs. limit
kubectl -n production top pod -l app=finops-orders-api --containers
```

## 3. Root Cause Categories
1. **Under-Provisioned Memory Limit (FinOps Over-Tightening):** Working set spiked above `limits.memory: 256Mi` during burst traffic.
2. **Application Memory Leak:** Unbounded in-memory cache or unclosed HTTP/DB client sessions growing monotonically over hours.
3. **Bad ConfigMap / Secret / Missing Env Var:** Immediate Exit Code `1` on startup before `/health` responds.
4. **Karpenter Spot Node Pressure:** Node-level `Evicted (DiskPressure / MemoryPressure)`.

## 4. Remediation Steps
- **If introduced by a new deployment:** Roll back immediately:
  ```bash
  kubectl -n production rollout undo deployment/finops-orders-api
  ```
- **If legitimate traffic growth hit memory ceiling:** Patch `resources.limits.memory` (e.g., `256Mi -> 384Mi`) via GitOps PR so Terraform/Kubernetes state stays synchronized. Never leave manual `kubectl edit` drift in production.
- **Verify Recovery:** Confirm all pods reach `1/1 Running`, `READY=True`, and `dynatrace_slo_checker.py` returns `PROMOTE_CANARY`.
