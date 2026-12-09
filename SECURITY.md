# Security Policy

## Automation Safety & Credential Hygiene

- **Dry-Run by Default:** All remediation and cloud audit CLI scripts default to `--dry-run` offline mode so accidental execution never mutates live AWS infrastructure or incurs unexpected API/resource charges.
- **Zero Hardcoded Secrets:** Dynatrace API tokens and AWS credentials are never committed. Live execution reads tokens exclusively from environment variables (`DYNATRACE_API_TOKEN`, `DYNATRACE_OTLP_ENDPOINT`) or AWS IAM / OIDC ambient credentials.
- **Least-Privilege Read-Only Audits:** Health auditing and FinOps scanning require strictly read-only IAM permissions (`elasticloadbalancing:Describe*`, `ec2:Describe*`, `ce:GetAnomalies`) unless explicit `--execute` remediation is authorized.

## Reporting a Vulnerability

Please report security issues privately through GitHub Security Advisories.
