# ADR-001: Pairing OpenTelemetry Collector with Dynatrace for Vendor Neutrality & Ingestion FinOps

- **Status:** Accepted
- **Date:** 2026-12-09
- **Owners:** Platform SRE & FinOps Architecture (Chicago, IL)

## Context

Enterprise observability platforms like **Dynatrace** provide best-in-class AI root-cause analysis (Davis AI) and SLO burn-rate alerting, but instrumenting every microservice directly with proprietary vendor SDKs introduces two major risks:
1. **Vendor Lock-In:** Switching APM vendors or adding a secondary open-source backend (Prometheus/Grafana) requires modifying application code across dozens of microservices.
2. **Unbounded Ingestion Costs (Dynatrace DDUs / DPS):** Shipping raw, unfiltered high-cardinality metrics, health-check traces, and verbose debug logs directly to SaaS observability platforms causes telemetry bills to grow faster than compute spend.

## Decision

Standardize all application telemetry on **OpenTelemetry (OTLP)** routed through an **OpenTelemetry Collector** (`observability/otel-collector-config.yaml`) before forwarding to **Dynatrace OTLP (`otlphttp/dynatrace`)** in production and **Prometheus** locally at **$0 cost**:

- **Collector-Level FinOps Filtering:** Drop high-cardinality attributes (`http.user_agent`) and noisy health-probe spans via `attributes/finops_filter` and `memory_limiter` + `batch` processors before data ever hits Dynatrace DDU/DPS meters.
- **Zero-Cost Local Parity:** Developers and GitHub Actions CI run the exact same OTel Collector pipeline against local Prometheus (`docker-compose.observability.yml`) without needing a paid Dynatrace license.
- **Hybrid EKS Strategy:** Pair **Dynatrace OneAgent** (`observability/dynatrace-oneagent-values.yaml`) for zero-touch host/kernel infrastructure visibility with **OTLP** for vendor-neutral application metrics, traces, and SLO gating (`scripts/dynatrace_slo_checker.py`).

## Consequences

- **30–45% Lower Observability Spend:** Eliminates duplicate/noisy cardinality before SaaS ingestion.
- **Portability:** Migrating or dual-shipping telemetry to Datadog, Grafana Cloud, or AWS Managed Prometheus requires a 5-line YAML exporter update instead of code rewrites.
