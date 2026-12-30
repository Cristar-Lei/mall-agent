from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import app.main as main_module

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
    parameters = {
        parameter["name"]
        for parameter in paths["/v1/products"]["get"]["parameters"]
    }
    assert {"keyword", "max_price", "min_memory_gb", "sort_by"} <= parameters

