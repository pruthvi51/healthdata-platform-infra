# Architecture & Network Topology

All services communicate over a unified Docker bridge network (`healthdata-net`).

## Port Allocation Matrix
| Service | Container Name | Port Mapping | Profile(s) | Description |
|---|---|---|---|---|
| MinIO S3 API | `healthdata-minio` | `9000:9000` | `storage`, `compute`, `all` | S3 / ADLS Gen2 compatible object store |
| MinIO Console | `healthdata-minio` | `9001:9001` | `storage`, `compute`, `all` | Web management console |
| PostgreSQL 16 | `healthdata-postgres` | `5432:5432` | `storage`, `sources`, `orchestration`, `all` | Primary metastore, EHR target & `pgvector` |
| SQL Server 2022 | `healthdata-sqlserver` | `1433:1433` | `sources`, `all` | T-SQL clinical staging source |
| Oracle 23ai Free | `healthdata-oracle` | `1521:1521` | `sources`, `all` | Oracle PL/SQL clinical staging source |
| Iceberg REST | `healthdata-iceberg-rest` | `8181:8181` | `compute`, `all` | Apache Iceberg REST catalog (`s3://iceberg-warehouse/`) |
| Spark Master | `healthdata-spark-master` | `7077:7077`, `8080:8080` | `compute`, `all` | Spark 3.5.3 standalone master & Web UI |
| Spark Worker 1 | `healthdata-spark-worker-1` | `8081:8081` | `compute`, `all` | Spark 3.5.3 worker node 1 |
| Spark Worker 2 | `healthdata-spark-worker-2` | `8082:8082` | `compute`, `all` | Spark 3.5.3 worker node 2 |
| Airflow Web | `healthdata-airflow-webserver` | `8085:8080` | `orchestration`, `all` | Apache Airflow 2.10 UI |
| OTel Collector | `healthdata-otel-collector` | `4317:4317`, `4318:4318`, `8889:8889` | `observability`, `all` | OTLP gRPC/HTTP receiver & Prometheus exporter |
| Prometheus | `healthdata-prometheus` | `9090:9090` | `observability`, `all` | Metrics TSDB scraping `otel-collector:8889` |
| Loki | `healthdata-loki` | `3100:3100` | `observability`, `all` | Log aggregation store |
| Tempo | `healthdata-tempo` | `3200:3200` | `observability`, `all` | Distributed trace backend |
| Grafana | `healthdata-grafana` | `3000:3000` | `observability`, `all` | Provisioned LGTM dashboards |
| Ollama | `healthdata-ollama` | `11434:11434` | `ai`, `all` | Local LLM inference server |
| HashiCorp Vault | `healthdata-vault` | `8200:8200` | `mocks`, `all` | Secrets dev server (`IPC_LOCK`) |
| Webhook Sink | `healthdata-webhook-sink` | `8088:8080` | `mocks`, `all` | HTTP echo sink for alert/webhook testing |
