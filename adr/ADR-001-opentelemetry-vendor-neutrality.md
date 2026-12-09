# ADR-001: Pairing OpenTelemetry Collector with Dynatrace for Vendor Neutrality & Ingestion FinOps

- **Status:** Accepted
- **Date:** 2026-12-09
- **Owner:** `platform-sre-team` (`CostCenter = "CC-401-PLATFORM"`, `Application = "core-platform-api"`)

## Context

Enterprise observability platforms like **Dynatrace** provide industry-leading causal AI root-cause analysis (Davis AI), host/kernel profiling via OneAgent, and automated SLO burn-rate alerting. However, instrumenting every microservice directly with proprietary vendor SDKs introduces two major architectural and financial risks:

1. **Vendor Lock-In:** Switching APM backends or adding an open-source secondary sink (Prometheus/Grafana) requires modifying application code across dozens of microservices.
2. **Unbounded Ingestion Costs (Dynatrace DDUs / DPS):** Shipping raw, unfiltered high-cardinality metrics, noisy `/health` probe spans, and verbose debug logs directly to SaaS observability platforms causes telemetry spend to grow faster than underlying EKS compute costs.

## Decision

Standardize all `core-platform-api` (`https://api.example.com`) application telemetry on **OpenTelemetry (OTLP)** routed through an **OpenTelemetry Collector** (`observability/otel-collector-config.yaml`) before forwarding to **Dynatrace OTLP (`otlphttp/dynatrace`)** in enterprise production and **Prometheus** locally at **$0.00 cost**:

- **Collector-Level FinOps Filtering:** Drop high-cardinality attributes (`http.user_agent`), enforce `memory_limiter` + `batch` processors, and normalize mandatory FinOps attribution tags (`cost_center=CC-401-PLATFORM`, `owner=platform-sre-team`, `application=core-platform-api`) via `attributes/finops_filter` before telemetry reaches SaaS ingestion meters.
- **Zero-Cost ($0) Local & CI Parity:** Engineers and public GitHub Actions workflows run the exact same OTel Collector pipeline against local Prometheus (`observability/docker-compose.observability.yml`) without requiring a paid Dynatrace SaaS token.
- **Hybrid EKS 1.31+ Strategy:** Pair **Dynatrace OneAgent** (`observability/dynatrace-oneagent-values.yaml`) for zero-touch node/kernel visibility with **OTLP** for vendor-neutral application metrics, distributed traces, and automated CI/CD SLO rollback gating (`scripts/dynatrace_slo_checker.py`).

## Consequences

- **30–45% Lower SaaS Observability Spend:** Eliminates high-cardinality noise and health-check spam before Dynatrace DDU/DPS ingestion billing.
- **Vendor Portability:** Migrating or dual-shipping telemetry to AWS Managed Prometheus, Grafana Cloud, or Datadog requires a 5-line Collector YAML exporter update with zero microservice code changes.
