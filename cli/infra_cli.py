"""
Command Line Interface for managing the unified HealthData Platform infrastructure.
"""
import click
import subprocess
from rich.console import Console
from rich.table import Table

console = Console()

@click.group()
def cli():
    """HealthData Platform Infrastructure CLI"""
    pass

@cli.command()
@click.option("--profile", default="storage", help="Docker Compose profile to launch")
def start(profile: str):
    """Start Docker Compose profile services."""
    console.print(f"[bold green]Starting profile:[/bold green] {profile}...")
    cmd = ["docker", "compose", "--profile", profile, "up", "-d"]
    res = subprocess.run(cmd)
    if res.returncode == 0:
        console.print("[bold green]Services started successfully![/bold green]")
    else:
        console.print("[bold red]Failed to start services.[/bold red]")

@cli.command()
def status():
    """Check running container health status."""
    res = subprocess.run(["docker", "ps", "--format", "{{.Names}}	{{.Status}}	{{.Ports}}"], capture_output=True, text=True)
    table = Table(title="HealthData Platform Container Status")
    table.add_column("Container", style="cyan")
    table.add_column("Status", style="green")
    table.add_column("Ports", style="yellow")
    for line in res.stdout.strip().split("\n"):
        if line:
            parts = line.split("\t")
            if len(parts) >= 3:
                table.add_row(parts[0], parts[1], parts[2])
    console.print(table)

if __name__ == "__main__":
    cli()
