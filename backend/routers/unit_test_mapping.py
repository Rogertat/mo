import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, patch
from mapping_routes import router
from fastapi import FastAPI
from sqlmodel import Session
from types import SimpleNamespace

app = FastAPI()
app.include_router(router)

@pytest.fixture
def client():
    return TestClient(app)

@pytest.fixture
def mock_db():
    return MagicMock(spec=Session)

def override_get_db(mock_db):
    def _override():
        yield mock_db
    return _override

@patch("mapping_routes.get_db")
def test_get_kpis_by_categories_success(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.exec.side_effect = [
        [SimpleNamespace(id=1), SimpleNamespace(id=2)],
        [
            SimpleNamespace(
                kpi_id_bigint=10, kpi_category_id_bigint=1, kpi_goal_id=100, is_active=True
            ),
            SimpleNamespace(
                kpi_id_bigint=20, kpi_category_id_bigint=2, kpi_goal_id=200, is_active=True
            ),
        ],
        [
            SimpleNamespace(id=10, name="KPI 10", is_active=True),
            SimpleNamespace(id=20, name="KPI 20", is_active=False),
        ],
    ]
    payload = {
        "kpi_category_ids": [1, 2],
        "kpi_goal_id": [100, 200],
        "is_active": True
    }
    response = client.post("/api/kpi-categories/kpis", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 2
    assert any(k["kpi_id"] == 10 for k in data["data"])
    assert any(k["kpi_id"] == 20 for k in data["data"])

@patch("mapping_routes.get_db")
def test_get_kpis_by_categories_missing_category(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.exec.side_effect = [
        [SimpleNamespace(id=1)],
    ]
    payload = {
        "kpi_category_ids": [1, 2],
        "kpi_goal_id": [],
        "is_active": True
    }
    response = client.post("/api/kpi-categories/kpis", json=payload)
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()

@patch("mapping_routes.get_db")
def test_add_kpi_categories_to_goals_missing_goal(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.query.return_value.filter.return_value.all.return_value = []
    payload = {"goalIds": [1, 2]}
    response = client.post("/api/goals/kpi-categories", json=payload)
    assert response.status_code == 404 or response.status_code == 400

@patch("mapping_routes.get_db")
def test_add_kpi_categories_to_goals_success(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    # Mock goals
    mock_db.query.return_value.filter.return_value.all.side_effect = [
        [SimpleNamespace(id=1, name="Goal1", is_active=True), SimpleNamespace(id=2, name="Goal2", is_active=False)],
        [SimpleNamespace(goal_id_bigint=1, kpi_category_id_bigint=10), SimpleNamespace(goal_id_bigint=2, kpi_category_id_bigint=20)],
        [SimpleNamespace(id=10, name="Cat1", is_active=True), SimpleNamespace(id=20, name="Cat2", is_active=False)]
    ]
    payload = {"goalIds": [1, 2]}
    response = client.post("/api/goals/kpi-categories", json=payload)
    assert response.status_code == 200
    assert "goals" in response.json()

@patch("mapping_routes.get_db")
def test_add_kpi_categories_to_goal_missing_goal(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.get.return_value = None
    response = client.post("/api/goals/1/kpi-categories")
    assert response.status_code == 404 or response.status_code == 400

@patch("mapping_routes.get_db")
def test_add_kpi_categories_to_goal_success(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.get.return_value = SimpleNamespace(id=1, name="Goal1")
    mock_db.query.return_value.filter.return_value.all.side_effect = [
        [SimpleNamespace(kpi_category_id_bigint=10), SimpleNamespace(kpi_category_id_bigint=20)],
        [SimpleNamespace(id=10, name="Cat1", is_active=True), SimpleNamespace(id=20, name="Cat2", is_active=False)]
    ]
    response = client.post("/api/goals/1/kpi-categories")
    assert response.status_code == 200
    assert "goal_id" in response.json()

@patch("mapping_routes.get_db")
def test_remove_kpi_categories_from_goal_no_goal(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.query.return_value.filter.return_value.first.return_value = None
    response = client.delete("/api/goals/1/kpi-categories", json=[1, 2])
    assert response.status_code == 404 or response.status_code == 400

@patch("mapping_routes.get_db")
def test_remove_kpi_categories_from_goal_no_mappings(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.query.return_value.filter.return_value.first.return_value = SimpleNamespace(id=1, name="Goal", is_active=True)
    mock_db.query.return_value.filter.return_value.all.return_value = []
    response = client.delete("/api/goals/1/kpi-categories", json=[1, 2])
    assert response.status_code == 200 or response.status_code == 404

@patch("mapping_routes.get_db")
def test_get_map_goal_kpi_categories_success(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.exec.return_value = [
        SimpleNamespace(id=1, goal_id_bigint=1, kpi_category_id_bigint=10, is_active=True, created_date=None)
    ]
    response = client.get("/api/map-goal-kpi-category")
    assert response.status_code == 200
    assert "count" in response.json()

@patch("mapping_routes.get_db")
def test_get_map_kpi_category_kpis_success(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.query.return_value.all.return_value = [
        SimpleNamespace(id=1, kpi_category_id_bigint=1, kpi_id_bigint=2, kpi_goal_id=3, is_active=True, created_date=None)
    ]
    response = client.get("/api/map-kpi-category-kpi")
    assert response.status_code == 200
    assert "count" in response.json()

@patch("mapping_routes.get_db")
def test_get_kpis_by_category_not_found(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.query.return_value.filter.return_value.first.return_value = None
    response = client.get("/api/kpi-categories/1/kpis")
    assert response.status_code == 404

@patch("mapping_routes.get_db")
def test_get_kpis_by_category_success(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.query.return_value.filter.return_value.first.return_value = SimpleNamespace(id=1, name="Cat1")
    mock_db.query.return_value.filter.return_value.all.return_value = [
        SimpleNamespace(kpi_id_bigint=10)
    ]
    mock_db.exec.return_value = [SimpleNamespace(id=10, name="KPI 10", is_active=True)]
    response = client.get("/api/kpi-categories/1/kpis")
    assert response.status_code == 200
    assert "kpi_category_id" in response.json()

@patch("mapping_routes.get_db")
def test_add_kpis_to_category_missing_kpi(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.query.return_value.filter.return_value.first.return_value = SimpleNamespace(id=1, name="Cat", is_active=True)
    mock_db.query.return_value.filter.return_value.all.side_effect = [
        [SimpleNamespace(id=1, name="Cat", is_active=True)],
        [],
    ]
    response = client.post("/api/kpi-categories/1/kpis", json=[99])
    assert response.status_code == 404 or response.status_code == 400

@patch("mapping_routes.get_db")
def test_get_metrics_and_dimensions_by_kpis_success(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.query.return_value.filter.return_value.all.return_value = [
        SimpleNamespace(id=1), SimpleNamespace(id=2)
    ]
    def query_side_effect(*args, **kwargs):
        m = MagicMock()
        m.filter.return_value.all.return_value = []
        return m
    mock_db.query.side_effect = query_side_effect
    mock_db.query.return_value.filter.return_value.all.return_value = []
    response = client.post("/api/kpis/metrics-and-dimensions", json={"kpi_ids": [1, 2]})
    assert response.status_code == 200

@patch("mapping_routes.get_db")
def test_get_metrics_and_dimensions_by_kpis_missing_kpi(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.query.return_value.filter.return_value.all.return_value = []
    response = client.post("/api/kpis/metrics-and-dimensions", json={"kpi_ids": [99]})
    assert response.status_code == 404 or response.status_code == 400

@patch("mapping_routes.get_db")
def test_get_map_metric_events_success(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    mock_db.query.return_value.all.return_value = [
        SimpleNamespace(id=1, metric_id_bigint=1, event_id_bigint=2, is_active=True, created_date=None)
    ]
    response = client.get("/api/map-metric-event")
    assert response.status_code == 200
    assert "count" in response.json()

# Add more tests for other endpoints as needed, following the above structure.
@patch("mapping_routes.get_db")
def test_get_kpis_by_categories_success(mock_get_db, client, mock_db):
    # Arrange
    mock_get_db.side_effect = override_get_db(mock_db)
    # Mock DB results
    mock_db.exec.side_effect = [
        # First exec: existing_categories_stmt
        [SimpleNamespace(id=1), SimpleNamespace(id=2)],
        # Second exec: mappings_stmt
        [
            SimpleNamespace(
                kpi_id_bigint=10, kpi_category_id_bigint=1, kpi_goal_id=100, is_active=True
            ),
            SimpleNamespace(
                kpi_id_bigint=20, kpi_category_id_bigint=2, kpi_goal_id=200, is_active=True
            ),
        ],
        # Third exec: statement for KpiDB
        [
            SimpleNamespace(id=10, name="KPI 10", is_active=True),
            SimpleNamespace(id=20, name="KPI 20", is_active=False),
        ],
    ]
    payload = {
        "kpi_category_ids": [1, 2],
        "kpi_goal_id": [100, 200],
        "is_active": True
    }
    # Act
    response = client.post("/api/kpi-categories/kpis", json=payload)
    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 2
    assert any(k["kpi_id"] == 10 for k in data["data"])
    assert any(k["kpi_id"] == 20 for k in data["data"])

@patch("mapping_routes.get_db")
def test_get_kpis_by_categories_missing_category(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    # Only one category found
    mock_db.exec.side_effect = [
        [SimpleNamespace(id=1)],
    ]
    payload = {
        "kpi_category_ids": [1, 2],
        "kpi_goal_id": [],
        "is_active": True
    }
    response = client.post("/api/kpi-categories/kpis", json=payload)
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()

@patch("mapping_routes.get_db")
def test_add_kpi_categories_to_goals_missing_goal(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    # No goals found
    mock_db.query.return_value.filter.return_value.all.return_value = []
    payload = {"goalIds": [1, 2]}
    response = client.post("/api/goals/kpi-categories", json=payload)
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()

@patch("mapping_routes.get_db")
def test_get_metrics_and_dimensions_by_kpis_success(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    # Mock for existing_kpis
    mock_db.query.return_value.filter.return_value.all.return_value = [
        SimpleNamespace(id=1), SimpleNamespace(id=2)
    ]
    # Mock for metrics/dimensions
    def query_side_effect(*args, **kwargs):
        # Return a mock with .filter().all() chain
        m = MagicMock()
        m.filter.return_value.all.return_value = []
        return m
    mock_db.query.side_effect = query_side_effect
    mock_db.query.return_value.filter.return_value.all.return_value = []
    response = client.post("/api/kpis/metrics-and-dimensions", json={"kpi_ids": [1, 2]})
    assert response.status_code == 200
    assert "metrics" in response.json()["1"]
    assert "dimensions" in response.json()["1"]

@patch("mapping_routes.get_db")
def test_get_metrics_and_dimensions_by_kpis_missing_kpi(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    # No KPIs found
    mock_db.query.return_value.filter.return_value.all.return_value = []
    response = client.post("/api/kpis/metrics-and-dimensions", json={"kpi_ids": [99]})
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()

@patch("mapping_routes.get_db")
def test_add_kpis_to_category_missing_kpi(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    # KPI category exists
    mock_db.query.return_value.filter.return_value.first.return_value = SimpleNamespace(id=1, name="Cat", is_active=True)
    # No KPIs found
    mock_db.query.return_value.filter.return_value.all.side_effect = [
        [SimpleNamespace(id=1, name="Cat", is_active=True)],  # For category
        [],  # For KPIs
    ]
    response = client.post("/api/kpi-categories/1/kpis", json=[99])
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()

@patch("mapping_routes.get_db")
def test_remove_kpi_categories_from_goal_no_mappings(mock_get_db, client, mock_db):
    mock_get_db.side_effect = override_get_db(mock_db)
    # Goal exists
    mock_db.query.return_value.filter.return_value.first.return_value = SimpleNamespace(id=1, name="Goal", is_active=True)
    # No mappings
    mock_db.query.return_value.filter.return_value.all.return_value = []
    response = client.delete("/api/goals/1/kpi-categories", json=[1, 2])
    assert response.status_code == 200
    assert response.json()["deleted_count"] == 0