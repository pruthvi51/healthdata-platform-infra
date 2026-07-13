# HealthData Platform Infrastructure

Welcome to the shared infrastructure repository powering the Healthcare Data Platform portfolio.

## Key Capabilities
- **Modular Docker Compose Profiles**: Run only what you need on developer machines.
- **Heterogeneous Database Emulators**: SQL Server 2022, Oracle 23ai Free, PostgreSQL 16 + pgvector.
- **Apache Spark 3.5 Standalone Cluster**: Spark Master + 2 Workers with S3A MinIO and Tabular Iceberg REST Catalog.
- **Full Observability LGTM Stack**: OpenTelemetry Collector, Prometheus, Loki, Tempo, and Grafana.
- **Synthea-Compatible Data Generator**: Fast, deterministic patient generation across 1k, 100k, and 1M scale tiers.
