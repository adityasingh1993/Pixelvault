import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock
from datetime import datetime
from pixelvault.search.engine import SearchEngine
from pixelvault.search.filters import FilterExtractor
from pixelvault.models import SearchQuery, PhotoRecord, SourceType
from pixelvault.config import PixelVaultSettings

@pytest.fixture
def mock_components():
    db = MagicMock()
    vs = MagicMock()
    enc = MagicMock()
    settings = PixelVaultSettings()
    
    # Mock encoder
    enc.encode_text.return_value = [0.1] * 768
    
    return db, vs, enc, settings

@pytest.fixture
def search_engine(mock_components):
    db, vs, enc, settings = mock_components
    return SearchEngine(settings, db, vs, enc)

def test_filter_extractor():
    extractor = FilterExtractor()
    
    # Date extraction
    q = extractor.extract("summer photos 2023")
    assert q.clean_query == "summer photos"
    assert q.date_after == datetime(2023, 1, 1)
    assert q.date_before == datetime(2023, 12, 31, 23, 59, 59)
    
    # Source extraction
    q = extractor.extract("cats in google photos")
    assert q.clean_query == "cats in"
    assert q.source_types == [SourceType.GOOGLE_PHOTOS]
    
    # Simple query
    q = extractor.extract("sunset")
    assert q.clean_query == "sunset"
    assert q.date_after is None
    assert q.source_types is None

@pytest.mark.asyncio
async def test_search_execution(search_engine, mock_components):
    db, vs, enc, _ = mock_components
    
    # Mock vector search results
    vs.search.return_value = [
        {"photo_id": "p1", "score": 0.95},
        {"photo_id": "p2", "score": 0.88}
    ]
    
    # Mock metadata retrieval
    def get_photo(pid):
        if pid == "p1":
            return PhotoRecord(
                id="p1",
                source_type=SourceType.LOCAL,
                source_id="src1", 
                source_photo_id="photo1.jpg",
                filename="photo1.jpg",
                date_taken=datetime(2023, 6, 1)
            )
        return None
    db.get_photo.side_effect = get_photo
    
    results = await search_engine.search("summer vacation")
    
    # Check encoding called
    enc.encode_text.assert_called_with("summer vacation")
    
    # Check vector search called
    vs.search.assert_called()
    
    # Check results
    assert len(results) == 1 # p2 missing in DB so skipped
    r = results[0]
    assert r.photo_id == "p1"
    assert r.score == 0.95
    assert r.filename == "photo1.jpg"
    assert r.thumbnail_url == "/api/thumbnails/p1"

@pytest.mark.asyncio
async def test_search_empty(search_engine, mock_components):
    _, vs, _, _ = mock_components
    vs.search.return_value = []
    
    results = await search_engine.search("nothing")
    assert len(results) == 0


