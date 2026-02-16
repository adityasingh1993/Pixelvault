import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, AsyncMock, PropertyMock
from datetime import datetime

from pixelvault.api.app import app
from pixelvault.api.dependencies import get_db, get_vector_store, get_search_engine, get_indexer, get_settings, get_context
from pixelvault.models import SourceConfig, SourceType, SearchResult

client = TestClient(app)

@pytest.fixture
def mock_deps():
    db = MagicMock()
    vs = MagicMock()
    engine = AsyncMock()
    indexer = MagicMock() # Not AsyncMock because it has properties
    
    # Mock is_running property
    p = PropertyMock(return_value=False)
    type(indexer).is_running = p
    
    settings = MagicMock()
    settings.device = "cpu"
    settings.clip_model = "test-model"
    settings.data_dir = "test-dir"
    
    ctx = MagicMock()
    ctx.settings = settings
    ctx._encoder = "mock_encoder"
    
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_vector_store] = lambda: vs
    # For async dependencies, we return the AsyncMock directly or a callable?
    # Depends expectation is a callable.
    app.dependency_overrides[get_search_engine] = lambda: engine
    app.dependency_overrides[get_indexer] = lambda: indexer
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_context] = lambda: ctx
    
    yield db, vs, engine, indexer, settings, ctx
    
    app.dependency_overrides = {}

def test_health_check(mock_deps):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["model_loaded"] is True

def test_list_sources(mock_deps):
    db, _, _, _, _, _ = mock_deps
    db.get_sources.return_value = [
        SourceConfig(type=SourceType.LOCAL, name="Test", config={"path": "/tmp"})
    ]
    
    response = client.get("/api/sources")
    assert response.status_code == 200
    assert len(response.json()["sources"]) == 1
    assert response.json()["sources"][0]["name"] == "Test"

def test_create_source(mock_deps):
    db, _, _, _, _, _ = mock_deps
    
    payload = {
        "type": "local",
        "name": "New Source",
        "config": {"path": "/photos"}
    }
    response = client.post("/api/sources", json=payload)
    assert response.status_code == 201
    assert response.json()["source"]["name"] == "New Source"
    db.add_source.assert_called_once()

def test_delete_source(mock_deps):
    db, _, _, _, _, _ = mock_deps
    # Mock finding source
    db.get_sources.return_value = [
        SourceConfig(id="s1", type=SourceType.LOCAL, name="Test", config={})
    ]
    
    response = client.delete("/api/sources/s1")
    assert response.status_code == 200
    db.delete_source.assert_called_with("s1")

@pytest.mark.asyncio
async def test_search(mock_deps):
    _, _, engine, _, _, _ = mock_deps
    
    # Mock search results
    engine.search.return_value = [
        SearchResult(
            photo_id="p1", 
            score=0.9, 
            filename="photo.jpg", 
            thumbnail_url="/thumb/p1", 
            source_type=SourceType.LOCAL,
            date_taken=datetime(2023, 1, 1)
        )
    ]
    
    # TestClient for async endpoints works synchronously usually
    response = client.get("/api/search?q=test")
    assert response.status_code == 200
    data = response.json()
    assert data["total_results"] == 1
    assert data["results"][0]["photo_id"] == "p1"
    
    # Check if engine was called
    engine.search.assert_awaited_once()

def test_trigger_indexing(mock_deps):
    _, _, _, indexer, _, _ = mock_deps
    
    response = client.post("/api/index")
    assert response.status_code == 200
    assert response.json()["status"] == "started"
    
    # Background tasks are hard to test with TestClient as they might run after.
    # But usually starlette TestClient runs them.
    # We can check if indexer methods were called if meaningful.
    # But run_indexing calls indexer.db.get_sources.
    # We just want to ensure 200 OK for now.
