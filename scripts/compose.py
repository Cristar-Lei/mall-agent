from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from mysql_migrations import apply_mysql_migrations

try:
    import yaml
except ModuleNotFoundError as exc:
    raise SystemExit(
        "缺少 PyYAML。请先运行：python -m pip install PyYAML"
    ) from exc

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "config.yaml"
RUNTIME_DIR = PROJECT_ROOT / "config" / ".runtime"
SYNC_SQL_PATH = RUNTIME_DIR / "mysql-accounts.sql"
SYNC_OVERRIDE_PATH = RUNTIME_DIR / "mysql-sync.compose.yml"
MYSQL_VOLUME = "my-mall_mysql_data"


def build_environment(config: dict) -> dict[str, str]:
    mysql = config.get("mysql") or {}
    session_archive = config.get("session_archive") or {}
    ports = dict(
        (config.get("deployment") or {}).get("host_ports") or {}
    )
    ports.setdefault("cache", 6379)
    ports.setdefault("archive", 27017)

    required = {
        "mysql.database": mysql.get("database"),
        "mysql.user": mysql.get("user"),
        "mysql.password": mysql.get("password"),
        "mysql.root_password": mysql.get("root_password"),
        "deployment.host_ports.web": ports.get("web"),
        "deployment.host_ports.agent": ports.get("agent"),
        "deployment.host_ports.mall": ports.get("mall"),
        "deployment.host_ports.mysql": ports.get("mysql"),
        "deployment.host_ports.cache": ports.get("cache"),
        "deployment.host_ports.archive": ports.get("archive"),
    }
    missing = [name for name, value in required.items() if value in (None, "")]
    if missing:
        raise SystemExit("配置不完整：" + "、".join(missing))

    environment = os.environ.copy()
    environment.update(
        {
            "COMPOSE_DISABLE_ENV_FILE": "1",
            "MYSQL_DATABASE": str(mysql["database"]),
            "MYSQL_USER": str(mysql["user"]),
            "MYSQL_PASSWORD": str(mysql["password"]),
            "MYSQL_ROOT_PASSWORD": str(mysql["root_password"]),
            "WEB_PORT": str(ports["web"]),
            "AGENT_SERVICE_PORT": str(ports["agent"]),
            "MALL_SERVICE_PORT": str(ports["mall"]),
            "MYSQL_PORT": str(ports["mysql"]),
            "SESSION_CACHE_PORT": str(ports["cache"]),
            "SESSION_ARCHIVE_PORT": str(ports["archive"]),
            "SESSION_ARCHIVE_DATABASE": str(
                session_archive.get("database") or "my_mall_agent"
            ),
        }
    )
    return environment


def _sql_string(value: object) -> str:
    return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"


def _sql_identifier(value: object) -> str:
    return "`" + str(value).replace("`", "``") + "`"


def build_mysql_sync_sql(config: dict) -> str:
    mysql = config["mysql"]
    database = _sql_identifier(mysql["database"])
    user = _sql_string(mysql["user"])
    password = _sql_string(mysql["password"])
    root_password = _sql_string(mysql["root_password"])
    return "\n".join(
        [
            f"CREATE DATABASE IF NOT EXISTS {database} "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;",
            f"CREATE USER IF NOT EXISTS {user}@'%' IDENTIFIED BY {password};",
            f"ALTER USER {user}@'%' IDENTIFIED BY {password};",
            f"GRANT ALL PRIVILEGES ON {database}.* TO {user}@'%';",
            f"ALTER USER 'root'@'localhost' IDENTIFIED BY {root_password};",
            "FLUSH PRIVILEGES;",
            "",
        ]
    )


def _mysql_volume_is_initialized() -> bool:
    inspect = subprocess.run(
        ["docker", "volume", "inspect", MYSQL_VOLUME],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if inspect.returncode != 0:
        return False
    check = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--entrypoint",
            "sh",
            "-v",
            f"{MYSQL_VOLUME}:/var/lib/mysql",
            "mysql:8.4",
            "-c",
            "test -d /var/lib/mysql/mysql",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return check.returncode == 0


def prepare_mysql_sync(config: dict) -> bool:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    if not _mysql_volume_is_initialized():
        for path in (SYNC_SQL_PATH, SYNC_OVERRIDE_PATH):
            path.unlink(missing_ok=True)
        return False

    SYNC_SQL_PATH.write_text(build_mysql_sync_sql(config), encoding="utf-8")
    if os.name != "nt":
        try:
            SYNC_SQL_PATH.chmod(0o600)
        except OSError:
            pass
    override = """services:
  mysql:
    command:
      - --character-set-server=utf8mb4
      - --collation-server=utf8mb4_0900_ai_ci
      - --default-time-zone=+00:00
      - --init-file=/run/mysql-sync/accounts.sql
    volumes:
      - ./config/.runtime/mysql-accounts.sql:/run/mysql-sync/accounts.sql:ro
"""
    SYNC_OVERRIDE_PATH.write_text(override, encoding="utf-8")
    print(
        "MySQL existing volume detected: synchronizing accounts from config/config.yaml.",
        file=sys.stderr,
    )
    return True


def main() -> int:
    if not CONFIG_PATH.is_file():
        raise SystemExit(
            "缺少 config/config.yaml。请先运行 make config 或 python configure.py。"
        )
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
    environment = build_environment(config)
    arguments = sys.argv[1:]
    command_prefix = ["docker", "compose"]
    if arguments and arguments[0] in {"up", "start", "restart"}:
        if prepare_mysql_sync(config):
            command_prefix.extend(
                [
                    "-f",
                    "docker-compose.yml",
                    "-f",
                    "config/.runtime/mysql-sync.compose.yml",
                ]
            )
    command = [*command_prefix, *arguments]
    completed = subprocess.run(command, cwd=PROJECT_ROOT, env=environment)
    if (
        completed.returncode == 0
        and arguments
        and arguments[0] in {"up", "start", "restart"}
    ):
        applied = apply_mysql_migrations(command_prefix)
        for name in applied:
            print(f"Applied MySQL migration: {name}", file=sys.stderr)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
