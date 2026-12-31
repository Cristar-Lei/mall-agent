from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import app.main as main_module
from app.config import load_settings

client = TestClient(main_module.app)


def test_health_reports_mysql_when_database_is_available(monkeypatch):
    monkeypatch.setattr(
        main_module,
        "probe_database",
        lambda: ("8.4.0", "my_mall"),
    )

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "mall-service"
    assert body["database"] == "up"
    assert body["checks"] == {"api": "ok", "database": "ok"}


def test_health_is_degraded_when_mysql_is_unavailable(monkeypatch):
    def fail():
        raise OperationalError("SELECT VERSION()", {}, Exception("offline"))

    monkeypatch.setattr(main_module, "probe_database", fail)

    response = client.get("/health")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == "down"
    assert body["checks"]["database"] == "error"


def test_business_routes_include_catalog_filters_and_favorites():
    paths = main_module.app.openapi()["paths"]

    assert "/v1/favorites" in paths
    assert "/v1/favorites/{product_id}" in paths
    assert "/v1/cart" in paths
    assert "/v1/cart/items/{product_id}" in paths
    assert "/v1/cart/checkout" in paths
    parameters = {
        parameter["name"]
        for parameter in paths["/v1/products"]["get"]["parameters"]
    }
    assert {"keyword", "max_price", "min_memory_gb", "sort_by"} <= parameters


def test_config_folder_yaml_provides_mall_configuration():
    example = Path(__file__).resolve().parents[2] / "config" / "config.example.yaml"
    settings = load_settings(example)

    assert settings.service_name == "mall-service"
    assert settings.database_url.startswith("mysql+pymysql://mall:")
    assert settings.database_url.endswith("/my_mall?charset=utf8mb4")


def test_mysql_password_is_url_encoded(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text(
        """
mall:
  service_name: mall-service
mysql:
  host: mysql
  port: 3306
  database: my_mall
  user: mall
  password: "p@ss:word/with space"
  root_password: "root@secret"
""".strip(),
        encoding="utf-8",
    )

    settings = load_settings(config)

    assert "p%40ss%3Aword%2Fwith%20space" in settings.database_url
    assert settings.database_url.endswith("@mysql:3306/my_mall?charset=utf8mb4")

