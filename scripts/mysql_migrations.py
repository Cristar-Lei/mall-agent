from __future__ import annotations

from pathlib import Path
import subprocess

MIGRATIONS_DIR = (
    Path(__file__).resolve().parents[1] / "mall-service" / "db" / "init"
)
LEGACY_INITIAL_MIGRATIONS = (
    "001_schema.sql",
    "002_seed.sql",
    "003_seed_more_products.sql",
)


def _mysql_command(command_prefix: list[str]) -> list[str]:
    return [
        *command_prefix,
        "exec",
        "-T",
        "mysql",
        "sh",
        "-c",
        (
            'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" '
            'mysql -uroot -N -s "$MYSQL_DATABASE"'
        ),
    ]


def _run_sql(
    command_prefix: list[str],
    sql: str,
    *,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        _mysql_command(command_prefix),
        input=sql,
        text=True,
        capture_output=True,
        check=check,
    )


def apply_mysql_migrations(
    command_prefix: list[str],
) -> list[str]:
    """Apply ordered SQL migrations to an existing or newly created volume."""
    _run_sql(
        command_prefix,
        """
CREATE TABLE IF NOT EXISTS schema_migrations (
  version VARCHAR(100) NOT NULL,
  applied_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (version)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
""",
    )
    bootstrap_values = ", ".join(
        f"('{name}')" for name in LEGACY_INITIAL_MIGRATIONS
    )
    _run_sql(
        command_prefix,
        (
            "INSERT IGNORE INTO schema_migrations (version) VALUES "
            f"{bootstrap_values};"
        ),
    )
    applied = set(
        _run_sql(
            command_prefix,
            "SELECT version FROM schema_migrations;",
        ).stdout.splitlines()
    )

    applied_now: list[str] = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name in LEGACY_INITIAL_MIGRATIONS or path.name in applied:
            continue
        result = _run_sql(
            command_prefix,
            path.read_text(encoding="utf-8"),
            check=False,
        )
        if result.returncode != 0:
            raise SystemExit(
                f"MySQL migration failed: {path.name}\n{result.stderr.strip()}"
            )
        escaped_name = path.name.replace("'", "''")
        _run_sql(
            command_prefix,
            "INSERT IGNORE INTO schema_migrations (version) "
            f"VALUES ('{escaped_name}');",
        )
        applied_now.append(path.name)
    return applied_now
