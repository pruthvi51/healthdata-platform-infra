# Architecture & Network Topology

All services communicate through a unified Docker bridge network (`healthdata-net`).

## Port Allocation Matrix
| Service | Container Name | Port Mapping | Description |
|---|---|---|---|
| MinIO S3 API | healthdata-minio | 9000:9000 | S3 / ADLS Gen2 compatible storage |
| MinIO Console | healthdata-minio | 9001:9001 | Web management console |
| PostgreSQL | healthdata-postgres | 5432:5432 | Primary metastore and vector store |
| SQL Server | healthdata-sqlserver | 1433:1433 | T-SQL staging source |
| Oracle Free | healthdata-oracle | 1521:1521 | Oracle PL/SQL staging source |
| Iceberg REST | healthdata-iceberg-rest | 8181:8181 | Apache Iceberg catalog REST server |
| Spark Master | healthdata-spark-master | 7077:7077 / 8080:8080 | Spark cluster scheduler and Web UI |
| Airflow Web | healthdata-airflow-webserver | 8085:8080 | Airflow orchestration UI |
| OTel Collector | healthdata-otel-collector | 4317:4317 / 4318:4318 | gRPC and HTTP OpenTelemetry ingestion |
| Grafana | healthdata-grafana | 3000:3000 | Telemetry visualization |
| Ollama | healthdata-ollama | 11434:11434 | Local LLM inference server |
