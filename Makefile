.PHONY: help setup up-storage up-sources up-compute up-orchestration up-observability up-all down seed-small test lint clean

help:
	@echo "Available commands:"
	@echo "  make setup            Install Python dependencies with uv"
	@echo "  make up-storage       Start MinIO & Postgres"
	@echo "  make up-sources       Start SQL Server, Oracle Free, Postgres"
	@echo "  make up-compute       Start Spark standalone cluster & Iceberg REST catalog"
	@echo "  make up-orchestration Start Airflow webserver and scheduler"
	@echo "  make up-observability Start OTel Collector & Grafana LGTM"
	@echo "  make up-all           Start all services (requires >=16GB RAM)"
	@echo "  make down             Stop all running services"
	@echo "  make seed-small       Generate 1k synthetic patients and seed source DBs"
	@echo "  make test             Run test suite"
	@echo "  make lint             Run ruff and mypy"

setup:
	uv pip install -e ".[dev]"

up-storage:
	docker compose --profile storage up -d

up-sources:
	docker compose --profile sources up -d

up-compute:
	docker compose --profile compute up -d

up-orchestration:
	docker compose --profile orchestration up -d

up-observability:
	docker compose --profile observability up -d

up-all:
	docker compose --profile storage --profile sources --profile compute --profile orchestration --profile observability up -d

down:
	docker compose --profile "*" down

seed-small:
	python3 -m generator.synth_generator --patients 1000 --output data/output/small
	python3 -m generator.seed_databases --data-dir data/output/small

test:
	pytest -v tests/

lint:
	ruff check .
	mypy cli/ generator/ tests/

clean:
	rm -rf data/output/* .pytest_cache .mypy_cache .ruff_cache
