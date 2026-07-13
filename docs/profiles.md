# Docker Compose Profiles

Use profiles to manage RAM and CPU consumption:

```bash
# Storage only (MinIO + Postgres) ~1.5 GB RAM
docker compose --profile storage up -d

# Compute (Spark Master + Workers + Iceberg) ~4.5 GB RAM
docker compose --profile compute up -d

# Observability (OTel + Grafana) ~1.5 GB RAM
docker compose --profile observability up -d
```
