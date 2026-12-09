# Runbook 02: EKS Pod CrashLoopBackOff & OOMKilled Recovery

- **Severity:** SEV-2 (SEV-1 if healthy replicas drop below `PodDisruptionBudget` `minAvailable: 2`)
- **Service / Cluster:** `core-platform-api` on Amazon EKS `1.31+` (`core-platform-prod-eks`)
- **Owner / CostCenter:** `platform-sre-team` / `CC-401-PLATFORM`
- **Automated Triage Tool:** `python scripts/alb_eks_health_auditor.py --dry-run`

## 1. Symptoms & Alert Triggers
- Kubernetes pod stuck in `CrashLoopBackOff` with `Last State: Terminated (Reason: OOMKilled, Exit Code: 137)`.
- Dynatrace / Prometheus alert: `kube_pod_container_status_restarts_total` increasing rapidly for `core-platform-api`.

## 2. Immediate Diagnosis
```bash
# 1. Identify failing pods and restart reasons
kubectl -n production get pods -l app.kubernetes.io/name=core-platform-api

# 2. Inspect OOM events, exit code 137, and cgroup limits
kubectl -n production describe pod <POD_NAME>

# 3. Pull previous crashed container logs before backoff hides stdout
kubectl -n production logs <POD_NAME> --previous --tail=200

# 4. Check live memory working set vs. configured limit & autoscaling/v2 HPA status
kubectl -n production top pod -l app.kubernetes.io/name=core-platform-api --containers
kubectl -n production get hpa core-platform-api
```

## 3. Root Cause Categories
1. **Under-Provisioned Memory Limit (FinOps Over-Tightening):** Working set spiked above `limits.memory: 256Mi` during burst traffic.
2. **Application Memory Leak:** Unbounded in-memory cache or unclosed HTTP/DB client sessions growing monotonically over hours.
3. **Bad ConfigMap / Secret / Missing Env Var:** Immediate Exit Code `1` on startup before `/health` responds.
4. **Karpenter `karpenter.sh/v1` Spot Node Pressure:** Node-level `Evicted (DiskPressure / MemoryPressure)` during consolidation.

## 4. Remediation Steps
- **If introduced by a new deployment:** Roll back immediately:
  ```bash
  kubectl -n production rollout undo deployment/core-platform-api
  ```
- **If legitimate traffic growth hit memory ceiling:** Right-size `resources.requests.memory` and `resources.limits.memory` (e.g., `256Mi -> 384Mi`) via GitOps PR so Kubernetes manifests and Kubecost baselines stay synchronized. Never leave manual `kubectl edit` drift in production.
- **Verify Recovery:** Confirm all pods reach `1/1 Running`, `READY=True`, and `python scripts/dynatrace_slo_checker.py` returns `PROMOTE_CANARY`.
