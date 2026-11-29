# Docker Compose Profiles & CLI Reference

Each profile includes its required backing infrastructure so any profile can be launched standalone.

## Launching Profiles
```bash
# Storage (MinIO + bucket init + PostgreSQL 16)
healthinfra up --profile storage

# Clinical relational sources (PostgreSQL + SQL Server 2022 + Oracle Free)
healthinfra up --profile sources

# Compute (Spark 3.5.3 Master + 2 Workers + Iceberg REST + MinIO)
healthinfra up --profile compute

# Orchestration (Airflow 2.10 Init + Webserver + Scheduler + PostgreSQL)
healthinfra up --profile orchestration

# Observability (OTel Collector + Prometheus + Loki + Tempo + Grafana)
healthinfra up --profile observability

# AI inference (Ollama)
healthinfra up --profile ai

# Dev security & webhook mocks (HashiCorp Vault + HTTP echo sink)
healthinfra up --profile mocks

# Full platform stack
healthinfra up --profile all
```

## `healthinfra` CLI Commands
- `healthinfra profiles` — Display all profiles, constituent services, and host ports.
- `healthinfra validate-config` — Statically validate Compose, Spark, OTel, Prometheus, Loki, Tempo, and Grafana configurations.
- `healthinfra up --profile <name>` — Start services for a profile (works from any working directory).
- `healthinfra down [--volumes]` — Stop all running containers across all profiles.
- `healthinfra status` — Show live container states and ports (including headless/portless workers).
- `healthinfra logs [--service <svc>] [--tail 100] [-f]` — Inspect container logs.
- `healthinfra generate` — Generate deterministic Synthea CSVs and optional HL7 FHIR R4 bundles.
