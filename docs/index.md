# HealthData Platform Infrastructure

Welcome to the shared infrastructure repository powering the Healthcare Data Platform portfolio.

## Key Capabilities
- **Standalone Composable Docker Compose Profiles**: Run `storage`, `sources`, `compute`, `orchestration`, `observability`, `ai`, `mocks`, or `all` independently without broken cross-profile dependencies.
- **Heterogeneous Clinical Source Emulators**: Microsoft SQL Server 2022, Oracle Database 23ai Free, and PostgreSQL 16 + `pgvector`.
- **Apache Spark 3.5.3 + Iceberg Lakehouse**: Spark Master + 2 Workers pre-configured with `iceberg-spark-runtime-3.5_2.12`, `iceberg-aws-bundle`, `S3FileIO`, Tabular Iceberg REST Catalog, and MinIO S3 buckets.
- **Apache Airflow 2.10 Orchestration**: Health-gated Airflow Init, Webserver, and Scheduler mounting `./dags` with a built-in platform connectivity DAG.
- **Distributed OpenTelemetry LGTM Stack**: OpenTelemetry Collector (`debug`, `prometheus`, `loki`, `otlp/tempo`), Prometheus, Loki, Tempo, and Grafana with 2 provisioned clinical/telemetry dashboards.
- **Synthea-Compatible Longitudinal EHR & FHIR R4 Generator**: Deterministic `--seed` generation across 10 relational CSV tables + HL7 FHIR R4 patient bundles, validated via Pydantic v2 contracts and multi-target DB/S3 seeders.
