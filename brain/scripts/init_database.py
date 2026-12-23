"""
PostgreSQL + pgvector Database Setup and Verification Script.
1. Checks if Docker is running.
2. Starts the PostgreSQL container via docker-compose.
3. Initializes the pgvector extension and creates all tables.
4. Verifies vector insert and cosine similarity search.
"""

import sys
import time
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rich.console import Console
from rich.panel import Panel

console = Console()


def check_docker():
    try:
        res = subprocess.run(["docker", "ps"], capture_output=True, text=True)
        if res.returncode == 0:
            return True, "Docker daemon is running"
        return False, "Docker is installed but the Docker Desktop daemon is not running."
    except Exception as e:
        return False, str(e)


def start_postgres_container():
    compose_file = ROOT / "docker" / "docker-compose.yml"
    if not compose_file.exists():
        return False, f"docker-compose.yml not found at {compose_file}"

    console.print("[cyan]Starting PostgreSQL + pgvector container via docker-compose...[/cyan]")
    cmd = ["docker", "compose", "-f", str(compose_file), "up", "-d", "postgres", "pgadmin"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return False, f"Failed to start container: {res.stderr}"

    console.print("  Waiting 5 seconds for PostgreSQL to be ready...")
    time.sleep(5)
    return True, "Containers started successfully"


def verify_pgvector():
    from brain.db.connection import init_db, get_session
    from brain.db.repository import DatabaseRepository
    import numpy as np

    console.print("\n[cyan]Initializing PostgreSQL schema and pgvector extension...[/cyan]")
    init_db()

    repo = DatabaseRepository(session_factory=get_session)

    console.print("Testing vector enrollment in PostgreSQL...")
    dummy_vec = np.random.randn(512).astype(np.float32)
    dummy_vec /= np.linalg.norm(dummy_vec)

    person = repo.add_person("DB_Test_User", [dummy_vec])
    console.print(f"  [green]✓ Successfully inserted test person (ID: {person.id}, Name: {person.name})[/green]")

    console.print("Testing native pgvector cosine search...")
    res = repo.search_face(dummy_vec)
    console.print(f"  [green]✓ Search result: {res.outcome.value} (Matched: {res.matched_name}, Score: {res.similarity:.4f})[/green]")

    repo.delete_person("DB_Test_User")
    console.print("  [green]✓ Cleanup test record: PASS[/green]")

    return True


def main():
    console.print(Panel(
        "[bold cyan]AI Attendance System — PostgreSQL + pgvector Initializer[/bold cyan]\n"
        "Configures PostgreSQL 16 with pgvector native vector search & pgAdmin visual dashboard",
        border_style="cyan"
    ))

    # 1. Check Docker
    docker_ok, msg = check_docker()
    if not docker_ok:
        console.print(f"\n[bold red]❌ {msg}[/bold red]\n")
        console.print("[yellow]Please start Docker Desktop on your laptop from the Windows Start menu or taskbar.[/yellow]")
        console.print("[yellow]Once Docker Desktop is open and showing green 'Engine running', re-run this script.[/yellow]\n")
        return

    console.print(f"[green]✓ {msg}[/green]")

    # 2. Start container
    ok, err = start_postgres_container()
    if not ok:
        console.print(f"[bold red]❌ {err}[/bold red]")
        return
    console.print(f"[green]✓ {err}[/green]")

    # 3. Verify schema & pgvector
    try:
        verify_pgvector()
        console.print(Panel(
            "[bold green]PostgreSQL + pgvector is 100% operational![/bold green]\n\n"
            "• Database: ai_attendance on localhost:5432\n"
            "• pgAdmin Web Dashboard: http://localhost:5050\n"
            "    Login Email:    admin@attendance.local\n"
            "    Login Password: adminpassword",
            border_style="green"
        ))
    except Exception as e:
        console.print(f"\n[bold red]Database initialization error: {e}[/bold red]\n")


if __name__ == "__main__":
    main()

