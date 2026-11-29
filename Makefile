.PHONY: help setup up-storage up-sources up-compute up-orchestration up-observability up-ai up-mocks up-all down validate seed-small seed-medium test lint clean

VENV_DIR ?= .venv
PYTHON ?= $(shell if [ -x $(VENV_DIR)/bin/python ]; then echo $(VENV_DIR)/bin/python; else echo python3; fi)
RUFF ?= $(shell if [ -x $(VENV_DIR)/bin/ruff ]; then echo $(VENV_DIR)/bin/ruff; else echo ruff; fi)
PYTEST ?= $(shell if [ -x $(VENV_DIR)/bin/pytest ]; then echo $(VENV_DIR)/bin/pytest; else echo pytest; fi)
MYPY ?= $(shell if [ -x $(VENV_DIR)/bin/mypy ]; then echo $(VENV_DIR)/bin/mypy; else echo mypy; fi)
SEED_TARGET ?= postgres

help:
	@echo "HealthData Platform Infrastructure Commands:"
	@echo "  make setup            Create virtualenv (if needed) and install dependencies"
	@echo "  make up-storage       Start MinIO & PostgreSQL + pgvector"
	@echo "  make up-sources       Start SQL Server 2022, Oracle Free, and PostgreSQL"
	@echo "  make up-compute       Start Spark 3.5 cluster, Iceberg REST catalog, and MinIO"
	@echo "  make up-orchestration Start Airflow 2.10 webserver, scheduler, and PostgreSQL"
	@echo "  make up-observability Start OTel Collector, Prometheus, Loki, Tempo & Grafana"
	@echo "  make up-ai            Start Ollama local LLM engine"
	@echo "  make up-mocks         Start HashiCorp Vault dev server & HTTP webhook sink"
	@echo "  make up-all           Start full platform stack (--profile all, >=16GB RAM)"
	@echo "  make down             Stop all running services"
	@echo "  make validate         Validate Compose, OTel, Spark, Prometheus & Grafana configs"
	@echo "  make seed-small       Generate 1k synthetic patients and seed target ($(SEED_TARGET))"
	@echo "  make seed-medium      Generate 10k synthetic patients and seed target ($(SEED_TARGET))"
	@echo "  make test             Run pytest suite"
	@echo "  make lint             Run ruff and mypy"
	@echo "  make clean            Remove generated data and tool caches"

setup:
	@if [ -n "$$VIRTUAL_ENV" ]; then \
		uv pip install -e ".[dev,db,docs]"; \
	else \
		uv venv $(VENV_DIR) && uv pip install --python $(VENV_DIR)/bin/python -e ".[dev,db,docs]"; \
	fi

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

up-ai:
	docker compose --profile ai up -d

up-mocks:
	docker compose --profile mocks up -d

up-all:
	docker compose --profile all up -d

down:
	docker compose --profile "*" down

validate:
	PYTHONPATH=. $(PYTHON) -m cli.infra_cli validate-config

seed-small:
	PYTHONPATH=. $(PYTHON) -m generator.synth_generator --tier small --seed 42 --export-fhir --output data/output/small
	PYTHONPATH=. $(PYTHON) -m generator.seed_databases --data-dir data/output/small --target $(SEED_TARGET)

seed-medium:
	PYTHONPATH=. $(PYTHON) -m generator.synth_generator --tier medium --seed 42 --output data/output/medium
	PYTHONPATH=. $(PYTHON) -m generator.seed_databases --data-dir data/output/medium --target $(SEED_TARGET)

test:
	PYTHONPATH=. $(PYTEST) -v tests/

lint:
	$(RUFF) check .
	$(MYPY) cli/ generator/ tests/

clean:
	rm -rf data/output/* .pytest_cache .mypy_cache .ruff_cache
