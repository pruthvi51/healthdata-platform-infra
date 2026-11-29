"""Click CLI tests verifying profile listing, config validation, status parsing, and exit codes."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from cli import infra_cli
from cli.infra_cli import COMPOSE_FILE, REPO_ROOT, VALID_PROFILES, cli


def test_cli_profiles_lists_all_eight_profiles() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["profiles"])
    assert result.exit_code == 0
    for prof in VALID_PROFILES:
        assert prof in result.output


def test_cli_validate_config_passes() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["validate-config"])
    assert result.exit_code == 0, result.output
    assert "All platform configurations are valid!" in result.output


def test_cli_status_preserves_portless_containers(monkeypatch: pytest.MonkeyPatch) -> None:
    sample_stdout = (
        "healthdata-minio\tUp 4 minutes (healthy)\t0.0.0.0:9000-9001->9000-9001/tcp\n"
        "healthdata-airflow-scheduler\tUp 3 minutes\t\n"
        "healthdata-minio-init\tExited (0) 4 minutes ago\n"
    )

    def fake_run(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=["docker", "ps"],
            returncode=0,
            stdout=sample_stdout,
            stderr="",
        )

    monkeypatch.setattr(infra_cli.subprocess, "run", fake_run)
    runner = CliRunner()
    result = runner.invoke(cli, ["status"], env={"COLUMNS": "200"})
    assert result.exit_code == 0
    assert "healthdata-minio" in result.output
    assert "healthdata-airflow-scheduler" in result.output
    assert "healthdata-minio-init" in result.output


def test_cli_status_propagates_nonzero_exit_code(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=["docker", "ps"],
            returncode=1,
            stdout="",
            stderr="Cannot connect to the Docker daemon",
        )

    monkeypatch.setattr(infra_cli.subprocess, "run", fake_run)
    runner = CliRunner()
    result = runner.invoke(cli, ["status"])
    assert result.exit_code == 1
    assert "Unable to query container status" in result.output


def test_cli_up_down_logs_use_repo_root_compose_and_propagate_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorded_cmds: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        recorded_cmds.append(cmd)
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(infra_cli.subprocess, "run", fake_run)
    monkeypatch.chdir(tmp_path)  # Run from outside repository root!

    runner = CliRunner()
    assert COMPOSE_FILE == REPO_ROOT / "docker-compose.yml"

    res_up = runner.invoke(cli, ["up", "--profile", "observability"])
    assert res_up.exit_code == 0
    assert recorded_cmds[-1] == [
        "docker",
        "compose",
        "-f",
        str(COMPOSE_FILE),
        "--profile",
        "observability",
        "up",
        "-d",
    ]

    res_down = runner.invoke(cli, ["down", "--volumes"])
    assert res_down.exit_code == 0
    assert recorded_cmds[-1] == [
        "docker",
        "compose",
        "-f",
        str(COMPOSE_FILE),
        "--profile",
        "*",
        "down",
        "--volumes",
    ]

    res_logs = runner.invoke(cli, ["logs", "--service", "grafana", "--tail", "25"])
    assert res_logs.exit_code == 0
    assert recorded_cmds[-1] == [
        "docker",
        "compose",
        "-f",
        str(COMPOSE_FILE),
        "--profile",
        "*",
        "logs",
        "--tail",
        "25",
        "grafana",
    ]

    # Verify non-zero exit code propagation when docker compose fails
    def failing_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=cmd, returncode=17, stdout="", stderr="")

    monkeypatch.setattr(infra_cli.subprocess, "run", failing_run)
    res_fail = runner.invoke(cli, ["up", "--profile", "storage"])
    assert res_fail.exit_code == 17


def test_cli_generate_with_fhir_and_dry_run_seeder(tmp_path: Path) -> None:
    out_dir = tmp_path / "cli_gen"
    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "generate",
            "--patients",
            "10",
            "--seed",
            "500",
            "--export-fhir",
            "--seed-target",
            "dry-run",
            "--output",
            str(out_dir),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (out_dir / "patients.csv").exists()
    assert len(list((out_dir / "fhir").glob("*.json"))) == 10
