# HealthData Platform Infrastructure

Production-grade shared infrastructure, standalone-composable Docker Compose service profiles, distributed OpenTelemetry LGTM observability stack, and Synthea-compatible longitudinal clinical EHR data generator for an end-to-end Healthcare Data Platform.

[![CI](https://github.com/pruthvi51/healthdata-platform-infra/actions/workflows/ci.yml/badge.svg)](https://github.com/pruthvi51/healthdata-platform-infra/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](pyproject.toml)
[![Docker](https://img.shields.io/badge/docker-compose%20profiles-2496ED?logo=docker&logoColor=white)](docker-compose.yml)

---

## Architecture Overview

Every Docker Compose profile is **standalone-usable** (automatically starting required backing stores such as MinIO for `compute` and PostgreSQL for `sources` and `orchestration`), isolating RAM and CPU usage on developer machines:

```mermaid
flowchart TD
    subgraph Storage ["Profile: storage"]
        MINIO["MinIO S3 / ADLS Gen2 Emulator (9000 / 9001)"]
        PG["PostgreSQL 16 + pgvector (5432)"]
    end

    subgraph Sources ["Profile: sources"]
        SQLS["Microsoft SQL Server 2022 (1433)"]
        ORCL["Oracle Database 23ai Free (1521)"]
    end

    subgraph Compute ["Profile: compute"]
        SPKM["Spark 3.5.3 Master (7077 / UI 8080)"]
        SPKW1["Spark Worker 1 (UI 8081)"]
        SPKW2["Spark Worker 2 (UI 8082)"]
        ICECAT["Apache Iceberg REST Catalog (8181)"]
        SPKM --> ICECAT
        ICECAT --> MINIO
    end

    subgraph Orchestration ["Profile: orchestration"]
        AFW["Airflow 2.10 Webserver (8085)"]
        AFS["Airflow 2.10 Scheduler"]
        AFW --> PG
        AFS --> PG
    end

    subgraph Observability ["Profile: observability (OTel LGTM)"]
        OTEL["OTel Collector (gRPC 4317 / HTTP 4318 / Prom 8889)"]
        PROM["Prometheus (9090)"]
        LOKI["Loki Log Store (3100)"]
        TEMPO["Tempo Trace Store (3200)"]
        GRAF["Grafana + Provisioned Dashboards (3000)"]
        PROM --> OTEL
        OTEL --> LOKI
        OTEL --> TEMPO
        GRAF --> PROM
        GRAF --> LOKI
        GRAF --> TEMPO
    end

    subgraph AI ["Profile: ai"]
        OLLAMA["Ollama LLM Engine (11434)"]
    end

    subgraph Mocks ["Profile: mocks"]
        VAULT["HashiCorp Vault Dev (8200)"]
        HOOK["Webhook Echo Sink (8088)"]
    end
```

---

## Compose Profiles

| Profile | Services Included | Host Ports | Typical RAM |
|---|---|---|---|
| `storage` | `minio`, `minio-init`, `postgres` | `9000`, `9001`, `5432` | ~1.5 GB |
| `sources` | `postgres`, `sqlserver`, `oracle` | `5432`, `1433`, `1521` | ~4.5 GB |
| `compute` | `minio`, `minio-init`, `iceberg-rest`, `spark-master`, `spark-worker-1`, `spark-worker-2` | `9000`, `9001`, `8181`, `7077`, `8080`, `8081`, `8082` | ~5.0 GB |
| `orchestration` | `postgres`, `airflow-init`, `airflow-webserver`, `airflow-scheduler` | `5432`, `8085` | ~2.5 GB |
| `observability` | `otel-collector`, `prometheus`, `loki`, `tempo`, `grafana` | `4317`, `4318`, `8889`, `9090`, `3100`, `3200`, `3000` | ~2.0 GB |
| `ai` | `ollama` | `11434` | ~4.0 GB+ |
| `mocks` | `vault`, `webhook-sink` | `8200`, `8088` | ~0.5 GB |
| `all` | All 20 services across the platform | All ports above | >=16 GB |

---

## Quick Start

### 1. Install CLI & Dependencies
```bash
make setup
```
Optional extras are organized cleanly in `pyproject.toml`:
- `pip install -e ".[db]"` — database & S3 drivers (`psycopg[binary]`, `pymssql`, `oracledb`, `boto3`)
- `pip install -e ".[docs]"` — MkDocs Material documentation site
- `pip install -e ".[dev]"` — `pytest`, `ruff`, `mypy`

### 2. Manage Infrastructure with `healthinfra` CLI or `make`
```bash
# Audit Docker Compose, Spark, OTel, Prometheus, Loki, Tempo & Grafana configs
healthinfra validate-config

# Inspect all Compose profiles, services, and host ports
healthinfra profiles

# Launch individual profiles (standalone-ready)
healthinfra up --profile storage
healthinfra up --profile compute
healthinfra up --profile observability

# Or via Makefile shortcuts
make up-storage
make up-sources
make up-compute
make up-orchestration
make up-observability
make up-ai
make up-mocks
make up-all

# Inspect container health and tail logs
healthinfra status
healthinfra logs --service otel-collector --tail 50

# Tear down running services
healthinfra down
```

### 3. Generate Longitudinal Synthea EHR Data & HL7 FHIR R4 Bundles
The generator produces **10 referentially intact Synthea CSV tables** (`organizations`, `providers`, `payers`, `patients`, `encounters`, `conditions`, `medications`, `observations`, `procedures`, `claims`), validated against strict Pydantic v2 contracts (`generator/schemas/clinical_models.py`), with physiologically realistic LOINC distributions and correlated SNOMED/RxNorm/ICD-10 histories:

```bash
# Generate 1,000 deterministic patients + FHIR R4 Bundles + dry-run DDL validation
healthinfra generate --tier small --seed 42 --export-fhir --seed-target dry-run --output data/output/small

# Direct generator & multi-target seeder CLI
python3 -m generator.synth_generator --tier small --seed 42 --export-fhir --output data/output/small
python3 -m generator.seed_databases --data-dir data/output/small --target postgres
python3 -m generator.seed_databases --data-dir data/output/small --target minio
python3 -m generator.seed_databases --data-dir data/output/small --target dry-run --dump-sql data/output/ddl.sql
```

---

## Provisioned Grafana Dashboards
Launching `--profile observability` provisions Prometheus (`http://prometheus:9090`), Loki (`http://loki:3100`), and Tempo (`http://tempo:3200`) datasources automatically into Grafana (`http://localhost:3000`, `admin` / `password123`) along with two pre-built dashboards:
1. **HealthData Platform Telemetry Overview** (`platform-telemetry.json`) — OTel Collector scrape health, OTLP span/metric/log ingestion rates, memory footprint, Loki structured logs, and Tempo TraceQL error/latency explorer.
2. **Clinical Pipeline & Lakehouse Throughput Overview** (`pipeline-throughput.json`) — Bronze-to-Silver EHR ingestion throughput, FHIR/Synthea data-contract pass rate gauge, Iceberg commit p95 latency, and Airflow 2.10 DAG run outcomes.

---

## Testing & Quality Checks
```bash
ruff check .
pytest -v
healthinfra validate-config
```

## Research & Education Citation
If you use this infrastructure in research or academic work:
```bibtex
@software{gattu2026healthinfra,
  author = {Gattu, Pruthvi Nag},
  title = {HealthData Platform Infrastructure},
  year = {2026},
  url = {https://github.com/pruthvi51/healthdata-platform-infra}
}
```
