"""Command Line Interface for managing the unified HealthData Platform infrastructure."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import click
import yaml
from rich.console import Console
from rich.table import Table

from generator.seed_databases import SeederError, SeedTarget, run_seed
from generator.synth_generator import (
    ScaleTier,
    generate_dataset,
    resolve_patient_count,
)

REPO_ROOT: Path = Path(__file__).resolve().parents[1]
COMPOSE_FILE: Path = REPO_ROOT / "docker-compose.yml"

VALID_PROFILES: tuple[str, ...] = (
    "storage",
    "sources",
    "compute",
    "orchestration",
    "observability",
    "ai",
    "mocks",
    "all",
)

PROFILE_DESCRIPTIONS: dict[str, str] = {
    "storage": "MinIO S3/ADLS-Gen2 + PostgreSQL 16 (pgvector)",
    "sources": "Heterogeneous EHR sources (SQL Server 2022, Oracle Free, Postgres)",
    "compute": "Apache Spark 3.5.3 cluster + Iceberg REST catalog + MinIO warehouse",
    "orchestration": "Apache Airflow 2.10 webserver/scheduler + Postgres metastore",
    "observability": "Distributed OTel Collector + Prometheus + Loki + Tempo + Grafana",
    "ai": "Ollama local LLM inference engine",
    "mocks": "HashiCorp Vault dev secrets + HTTP webhook sink",
    "all": "Full platform stack across all domains",
}

console = Console()


@dataclass(frozen=True)
class ConfigCheckResult:
    """Single validation check outcome emitted by ``validate_platform_configs``."""

    component: str
    passed: bool
    detail: str


def _parse_spark_conf(path: Path) -> dict[str, str]:
    props: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) == 2:
            props[parts[0]] = parts[1]
    return props


def validate_platform_configs(repo_root: Path = REPO_ROOT) -> list[ConfigCheckResult]:
    """Statically validate Docker Compose, Spark, OTel, Prometheus, Loki, Tempo, and Grafana configs."""
    results: list[ConfigCheckResult] = []
    compose_path = repo_root / "docker-compose.yml"

    if not compose_path.exists():
        results.append(ConfigCheckResult("docker-compose.yml", False, "File missing"))
        return results

    compose_data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    if not isinstance(compose_data, dict):
        results.append(ConfigCheckResult("docker-compose.yml", False, "Invalid YAML mapping"))
        return results

    has_deprecated_version = "version" in compose_data
    services: dict[str, Any] = compose_data.get("services", {})
    discovered_profiles: set[str] = set()
    missing_mounts: list[str] = []

    for svc_name, svc_cfg in services.items():
        for prof in svc_cfg.get("profiles", []):
            discovered_profiles.add(str(prof))
        for vol in svc_cfg.get("volumes", []):
            vol_str = str(vol)
            if vol_str.startswith("./"):
                host_rel = vol_str.split(":", 1)[0]
                if not (repo_root / host_rel).exists():
                    missing_mounts.append(f"{svc_name}:{host_rel}")

    missing_profiles = set(VALID_PROFILES) - discovered_profiles
    minio_profiles = set(services.get("minio", {}).get("profiles", []))
    pg_profiles = set(services.get("postgres", {}).get("profiles", []))
    standalone_ok = (
        "compute" in minio_profiles
        and "sources" in pg_profiles
        and "orchestration" in pg_profiles
    )

    compose_ok = (
        not has_deprecated_version
        and not missing_profiles
        and not missing_mounts
        and standalone_ok
    )
    compose_msg = (
        f"{len(services)} services across {len(discovered_profiles)} standalone-ready profiles"
        if compose_ok
        else (
            f"deprecated_version={has_deprecated_version}, "
            f"missing_profiles={sorted(missing_profiles)}, "
            f"missing_mounts={missing_mounts}, standalone_ok={standalone_ok}"
        )
    )
    results.append(ConfigCheckResult("docker-compose.yml", compose_ok, compose_msg))

    # Spark defaults check
    spark_conf_path = repo_root / "config/spark/spark-defaults.conf"
    if spark_conf_path.exists():
        spark_props = _parse_spark_conf(spark_conf_path)
        pkgs = spark_props.get("spark.jars.packages", "")
        warehouse = spark_props.get("spark.sql.catalog.iceberg.warehouse", "")
        spark_ok = (
            "iceberg-spark-runtime-3.5_2.12" in pkgs
            and "iceberg-aws-bundle" in pkgs
            and warehouse == "s3://iceberg-warehouse/"
        )
        results.append(
            ConfigCheckResult(
                "config/spark/spark-defaults.conf",
                spark_ok,
                f"warehouse={warehouse}, iceberg runtime + aws bundle configured",
            )
        )
    else:
        results.append(
            ConfigCheckResult("config/spark/spark-defaults.conf", False, "File missing")
        )

    # OTel Collector check
    otel_path = repo_root / "config/otel/otel-collector-config.yaml"
    if otel_path.exists():
        otel_cfg = yaml.safe_load(otel_path.read_text(encoding="utf-8")) or {}
        exporters = set((otel_cfg.get("exporters") or {}).keys())
        pipelines = (otel_cfg.get("service") or {}).get("pipelines") or {}
        otel_ok = (
            "logging" not in exporters
            and {"prometheus", "otlp/tempo", "loki", "debug"}.issubset(exporters)
            and {"traces", "metrics", "logs"}.issubset(pipelines.keys())
        )
        results.append(
            ConfigCheckResult(
                "config/otel/otel-collector-config.yaml",
                otel_ok,
                f"exporters={sorted(exporters)}, pipelines={sorted(pipelines.keys())}",
            )
        )
    else:
        results.append(
            ConfigCheckResult("config/otel/otel-collector-config.yaml", False, "File missing")
        )

    # Prometheus, Loki, Tempo checks
    prom_path = repo_root / "config/prometheus/prometheus.yml"
    if prom_path.exists():
        prom_cfg = yaml.safe_load(prom_path.read_text(encoding="utf-8")) or {}
        scrape_targets = [
            t
            for job in prom_cfg.get("scrape_configs", [])
            for sc in job.get("static_configs", [])
            for t in sc.get("targets", [])
        ]
        prom_ok = "otel-collector:8889" in scrape_targets
        results.append(
            ConfigCheckResult(
                "config/prometheus/prometheus.yml",
                prom_ok,
                f"targets={scrape_targets}",
            )
        )
    else:
        results.append(ConfigCheckResult("config/prometheus/prometheus.yml", False, "File missing"))

    loki_path = repo_root / "config/loki/loki-config.yaml"
    if loki_path.exists():
        loki_cfg = yaml.safe_load(loki_path.read_text(encoding="utf-8")) or {}
        loki_port = (loki_cfg.get("server") or {}).get("http_listen_port")
        results.append(
            ConfigCheckResult(
                "config/loki/loki-config.yaml",
                loki_port == 3100,
                f"http_listen_port={loki_port}",
            )
        )
    else:
        results.append(ConfigCheckResult("config/loki/loki-config.yaml", False, "File missing"))

    tempo_path = repo_root / "config/tempo/tempo.yaml"
    if tempo_path.exists():
        tempo_cfg = yaml.safe_load(tempo_path.read_text(encoding="utf-8")) or {}
        tempo_port = (tempo_cfg.get("server") or {}).get("http_listen_port")
        has_otlp = "otlp" in ((tempo_cfg.get("distributor") or {}).get("receivers") or {})
        results.append(
            ConfigCheckResult(
                "config/tempo/tempo.yaml",
                tempo_port == 3200 and has_otlp,
                f"http_listen_port={tempo_port}, otlp_receiver={has_otlp}",
            )
        )
    else:
        results.append(ConfigCheckResult("config/tempo/tempo.yaml", False, "File missing"))

    # Grafana datasources & dashboards
    ds_path = repo_root / "config/grafana/provisioning/datasources/datasources.yaml"
    if ds_path.exists():
        ds_cfg = yaml.safe_load(ds_path.read_text(encoding="utf-8")) or {}
        urls = {d.get("type"): d.get("url") for d in ds_cfg.get("datasources", [])}
        ds_ok = (
            urls.get("prometheus") == "http://prometheus:9090"
            and urls.get("loki") == "http://loki:3100"
            and urls.get("tempo") == "http://tempo:3200"
        )
        results.append(
            ConfigCheckResult(
                "config/grafana/datasources.yaml",
                ds_ok,
                f"urls={urls}",
            )
        )
    else:
        results.append(ConfigCheckResult("config/grafana/datasources.yaml", False, "File missing"))

    dash_dir = repo_root / "config/grafana/provisioning/dashboards"
    dash_files = sorted(dash_dir.glob("*.json")) if dash_dir.is_dir() else []
    valid_dashboards: list[str] = []
    dash_errors: list[str] = []
    for df in dash_files:
        try:
            payload = json.loads(df.read_text(encoding="utf-8"))
            panels = payload.get("panels", [])
            uid = payload.get("uid")
            if isinstance(panels, list) and len(panels) > 0 and uid:
                valid_dashboards.append(f"{df.name} ({len(panels)} panels)")
            else:
                dash_errors.append(f"{df.name}: missing uid or panels")
        except json.JSONDecodeError as exc:
            dash_errors.append(f"{df.name}: {exc}")

    dash_ok = len(valid_dashboards) >= 2 and not dash_errors
    results.append(
        ConfigCheckResult(
            "config/grafana/dashboards/*.json",
            dash_ok,
            ", ".join(valid_dashboards) if dash_ok else "; ".join(dash_errors or ["<2 dashboards"]),
        )
    )
    return results


def _run_compose(args: list[str]) -> int:
    cmd = ["docker", "compose", "-f", str(COMPOSE_FILE), *args]
    res = subprocess.run(cmd, check=False)
    return res.returncode


@click.group()
def cli() -> None:
    """HealthData Platform Infrastructure CLI."""


def _up_impl(profile: str, build: bool) -> None:
    console.print(f"[bold green]Starting profile:[/bold green] {profile} ({COMPOSE_FILE})...")
    compose_args = ["--profile", profile, "up", "-d"]
    if build:
        compose_args.append("--build")
    code = _run_compose(compose_args)
    if code == 0:
        console.print("[bold green]Services started successfully![/bold green]")
        return
    console.print(f"[bold red]Failed to start services (exit code {code}).[/bold red]")
    raise click.exceptions.Exit(code)


@cli.command(name="up")
@click.option(
    "--profile",
    type=click.Choice(VALID_PROFILES),
    default="storage",
    show_default=True,
    help="Docker Compose profile to launch.",
)
@click.option("--build/--no-build", default=False, help="Build images before starting containers.")
def up(profile: str, build: bool) -> None:
    """Start Docker Compose services for the selected profile."""
    _up_impl(profile=profile, build=build)


@cli.command(name="start")
@click.option(
    "--profile",
    type=click.Choice(VALID_PROFILES),
    default="storage",
    show_default=True,
    help="Docker Compose profile to launch.",
)
@click.option("--build/--no-build", default=False, help="Build images before starting containers.")
def start(profile: str, build: bool) -> None:
    """Alias for `up`: start Docker Compose profile services."""
    _up_impl(profile=profile, build=build)


@cli.command()
@click.option(
    "--volumes",
    "-v",
    is_flag=True,
    default=False,
    help="Also remove named volumes declared in docker-compose.yml.",
)
def down(volumes: bool) -> None:
    """Stop and remove running containers across all profiles."""
    console.print("[bold yellow]Stopping all HealthData Platform services...[/bold yellow]")
    compose_args = ["--profile", "*", "down"]
    if volumes:
        compose_args.append("--volumes")
    code = _run_compose(compose_args)
    if code == 0:
        console.print("[bold green]All services stopped cleanly.[/bold green]")
        return
    console.print(f"[bold red]Failed to stop services (exit code {code}).[/bold red]")
    raise click.exceptions.Exit(code)


@cli.command()
def status() -> None:
    """Check running container health and port status."""
    res = subprocess.run(
        ["docker", "ps", "--format", "{{.Names}}\t{{.Status}}\t{{.Ports}}"],
        check=False,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        err = res.stderr.strip() or "docker daemon unavailable"
        console.print(f"[bold red]Unable to query container status:[/bold red] {err}")
        raise click.exceptions.Exit(res.returncode)

    table = Table(title="HealthData Platform Container Status")
    table.add_column("Container", style="cyan", overflow="fold")
    table.add_column("Status", style="green", overflow="fold")
    table.add_column("Ports", style="yellow", overflow="fold")

    for raw_line in res.stdout.splitlines():
        if not raw_line.strip():
            continue
        parts = raw_line.split("\t")
        name = parts[0].strip()
        state = parts[1].strip() if len(parts) > 1 and parts[1].strip() else "unknown"
        ports = parts[2].strip() if len(parts) > 2 and parts[2].strip() else "-"
        table.add_row(name, state, ports)

    console.print(table)


@cli.command()
def profiles() -> None:
    """List available Docker Compose profiles, constituent services, and host ports."""
    if not COMPOSE_FILE.exists():
        console.print(f"[bold red]Missing compose file:[/bold red] {COMPOSE_FILE}")
        raise click.exceptions.Exit(1)

    compose_data = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8")) or {}
    services: dict[str, Any] = compose_data.get("services", {})

    table = Table(title="HealthData Platform Compose Profiles")
    table.add_column("Profile", style="bold cyan")
    table.add_column("Services", style="green")
    table.add_column("Host Ports", style="yellow")
    table.add_column("Description", style="white")

    for prof in VALID_PROFILES:
        matched_services: list[str] = []
        matched_ports: list[str] = []
        for svc_name, svc_cfg in services.items():
            if prof in svc_cfg.get("profiles", []):
                matched_services.append(svc_name)
                for p in svc_cfg.get("ports", []):
                    host_port = str(p).split(":", 1)[0]
                    if host_port not in matched_ports:
                        matched_ports.append(host_port)
        table.add_row(
            prof,
            ", ".join(matched_services),
            ", ".join(matched_ports) if matched_ports else "-",
            PROFILE_DESCRIPTIONS.get(prof, ""),
        )

    console.print(table)


@cli.command()
@click.option("--patients", type=int, default=None, help="Explicit patient count (overrides --tier).")
@click.option(
    "--tier",
    type=click.Choice(("small", "medium", "large")),
    default="small",
    show_default=True,
    help="Cohort scale preset: small (1k), medium (10k), large (100k).",
)
@click.option(
    "--output",
    type=click.Path(path_type=Path),
    default=Path("data/output/small"),
    show_default=True,
    help="Output directory for generated Synthea CSVs and FHIR bundles.",
)
@click.option("--seed", type=int, default=42, show_default=True, help="Deterministic RNG seed.")
@click.option(
    "--export-fhir/--no-export-fhir",
    default=False,
    show_default=True,
    help="Also emit HL7 FHIR R4 Bundle JSONs.",
)
@click.option(
    "--seed-target",
    type=click.Choice(("postgres", "sqlserver", "oracle", "minio", "dry-run")),
    default=None,
    help="Optionally load or dry-run seed generated CSVs after generation.",
)
def generate(
    patients: int | None,
    tier: str,
    output: Path,
    seed: int,
    export_fhir: bool,
    seed_target: str | None,
) -> None:
    """Generate deterministic Synthea clinical EHR tables and optional FHIR R4 bundles."""
    try:
        cohort_size = resolve_patient_count(
            patients=patients,
            tier=cast("ScaleTier", tier),
        )
        summary = generate_dataset(
            num_patients=cohort_size,
            output_dir=output,
            seed=seed,
            export_fhir=export_fhir,
        )
        if seed_target is not None:
            run_seed(data_dir=output, target=cast("SeedTarget", seed_target))
    except (ValueError, SeederError) as exc:
        console.print(f"[bold red]Generation/seeding failed:[/bold red] {exc}")
        raise click.exceptions.Exit(1) from exc

    table = Table(title=f"Synthea Cohort Generated (seed={summary.seed})")
    table.add_column("Artifact", style="cyan")
    table.add_column("Count", justify="right", style="green")
    for label, val in (
        ("organizations.csv", summary.organizations),
        ("providers.csv", summary.providers),
        ("payers.csv", summary.payers),
        ("patients.csv", summary.patients),
        ("encounters.csv", summary.encounters),
        ("conditions.csv", summary.conditions),
        ("medications.csv", summary.medications),
        ("observations.csv", summary.observations),
        ("procedures.csv", summary.procedures),
        ("claims.csv", summary.claims),
    ):
        table.add_row(label, str(val))
    if export_fhir:
        table.add_row("FHIR R4 Bundles", str(summary.fhir_bundles))
    console.print(table)


@cli.command(name="validate-config")
def validate_config() -> None:
    """Validate Docker Compose, Spark, OTel, Prometheus, Loki, Tempo, and Grafana configs."""
    checks = validate_platform_configs(REPO_ROOT)
    table = Table(title="HealthData Platform Configuration Audit")
    table.add_column("Component", style="cyan")
    table.add_column("Status", style="bold")
    table.add_column("Details", style="white")

    failed = 0
    for chk in checks:
        badge = "[green]PASS[/green]" if chk.passed else "[red]FAIL[/red]"
        if not chk.passed:
            failed += 1
        table.add_row(chk.component, badge, chk.detail)

    console.print(table)
    if failed > 0:
        console.print(f"[bold red]{failed} configuration check(s) failed.[/bold red]")
        raise click.exceptions.Exit(1)
    console.print("[bold green]All platform configurations are valid![/bold green]")


@cli.command()
@click.option("--service", default=None, help="Optional Docker Compose service name to filter.")
@click.option("--tail", type=int, default=100, show_default=True, help="Number of lines to tail.")
@click.option("--follow", "-f", is_flag=True, default=False, help="Follow log output.")
def logs(service: str | None, tail: int, follow: bool) -> None:
    """View container logs for all services or a specific service."""
    compose_args = ["--profile", "*", "logs", "--tail", str(tail)]
    if follow:
        compose_args.append("--follow")
    if service is not None:
        compose_args.append(service)
    code = _run_compose(compose_args)
    if code != 0:
        raise click.exceptions.Exit(code)


if __name__ == "__main__":
    cli()
