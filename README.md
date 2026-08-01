# HealthData Platform Infrastructure

Production-grade shared infrastructure, Docker Compose service profiles, observability stack, and synthetic clinical data generation pipeline for an end-to-end Healthcare Data Platform.

[![CI](https://github.com/pruthvi51/healthdata-platform-infra/actions/workflows/ci.yml/badge.svg)](https://github.com/pruthvi51/healthdata-platform-infra/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](pyproject.toml)
[![Docker](https://img.shields.io/badge/docker-compose%20profiles-2496ED?logo=docker&logoColor=white)](docker-compose.yml)

---

## Architecture Overview

The platform uses **modular Docker Compose profiles** to isolate resource consumption, allowing high-performance execution on developer workstations (Apple Silicon / Linux / Windows) without exhausting host RAM:

```mermaid
flowchart TD
    subgraph Storage ["Profile: storage"]
        MINIO["MinIO S3 / ADLS Gen2 Emulator (Port 9000/9001)"]
        PG["PostgreSQL 16 + pgvector (Port 5432)"]
    end

    subgraph Sources ["Profile: sources"]
        SQLS["Microsoft SQL Server 2022 (Port 1433)"]
        ORCL["Oracle Database 23ai Free (Port 1521)"]
    end

    subgraph Compute ["Profile: compute"]
        SPKM["Spark 3.5.3 Master (Port 7077, UI 8080)"]
        SPKW1["Spark Worker 1 (Port 8081)"]
        SPKW2["Spark Worker 2 (Port 8082)"]
        ICECAT["Apache Iceberg REST Catalog (Port 8181)"]
        SPKM --> ICECAT
        SPKM --> MINIO
    end

    subgraph Orchestration ["Profile: orchestration"]
        AFW["Airflow Webserver (Port 8085)"]
        AFS["Airflow Scheduler"]
        AFW --> AFS
        AFS --> SPKM
    end

    subgraph Observability ["Profile: observability"]
        OTEL["OpenTelemetry Collector (Port 4317/4318)"]
        GRAF["Grafana Dashboards (Port 3000)"]
        LOKI["Loki Log Aggregator"]
        PROM["Prometheus Metrics"]
        TEMPO["Tempo Distributed Tracing"]
        OTEL --> GRAF
        OTEL --> LOKI
        OTEL --> PROM
        OTEL --> TEMPO
    end

    subgraph AI ["Profile: ai"]
        OLLAMA["Ollama LLM Engine (Port 11434)"]
    end
```

## Quick Start

### 1. Requirements
- Docker Desktop with $\ge$12GB RAM allocated (16GB recommended for full stack)
- Python 3.11+
- `uv` package manager (`brew install uv` or `pip install uv`)

### 2. Launch Specific Profiles
```bash
# Start MinIO object store & Postgres
make up-storage

# Start heterogeneous clinical source databases
make up-sources

# Start Apache Spark cluster & Iceberg catalog
make up-compute

# Start observability pipeline
make up-observability
```

### 3. Generate Synthetic Clinical Patient Data
```bash
# Generate 1,000 synthetic patients with full FHIR/EHR clinical histories
make seed-small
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
