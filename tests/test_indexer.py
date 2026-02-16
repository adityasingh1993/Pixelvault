import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
from pathlib import Path
from PIL import Image
from datetime import datetime

from pixelvault.indexer.pipeline import IndexingPipeline
from pixelvault.models import SourceConfig, SourceType, PhotoMetadata, IndexProgress
from pixelvault.config import PixelVaultSettings

@pytest.fixture
def mock_settings():
    s = PixelVaultSettings()
    s.batch_size = 2  # Small batch for testing
    return s

@pytest.fixture
def mock_components():
    db = MagicMock()
    vector_store = MagicMock()
    cache = MagicMock()
    encoder = MagicMock()
    
    # Mock encoder methods
    encoder.encode_images_batch = MagicMock(return_value=[[0.1]*768, [0.1]*768])
    
    return db, vector_store, cache, encoder

@pytest.fixture
def pipeline(mock_settings, mock_components):
    db, vs, cache, enc = mock_components
    return IndexingPipeline(mock_settings, db, vs, cache, enc)

@pytest.fixture
def mock_connector():
    connector = AsyncMock()
    connector.validate.return_value = True
    
    # Mock enumerate_photos to yield some metadata
    async def _enumerate(since=None):
        yield PhotoMetadata(
            source_type=SourceType.LOCAL,
            source_id="src1",
            source_photo_id="photo1.jpg",
            filename="photo1.jpg"
        )
        yield PhotoMetadata(
            source_type=SourceType.LOCAL,
            source_id="src1",
            source_photo_id="photo2.jpg",
            filename="photo2.jpg"
        )
    connector.enumerate_photos = _enumerate
    
    # Mock thumbnail with valid JPEG
    img = Image.new("RGB", (10, 10), color="red")
    import io
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    valid_jpeg = buf.getvalue()
    
    connector.get_thumbnail.return_value = valid_jpeg
    
    return connector

@pytest.mark.asyncio
async def test_index_source_success(pipeline, mock_connector, mock_components):
    db, vs, cache, enc = mock_components
    
    source = SourceConfig(
        id="src1",
        type=SourceType.LOCAL,
        name="Test Source",
        config={"path": "/tmp"}
    )
    
    # Mock get_connector to return our mock
    pipeline.get_connector = MagicMock(return_value=mock_connector)
    
    # Run pipeline
    progress_calls = []
    def on_progress(p: IndexProgress):
        progress_calls.append(p)
        
    await pipeline.index_source(source, progress_callback=on_progress)
    
    # Verify connector usage
    mock_connector.validate.assert_called_once()
    
    # Verify processing
    # Batch size is 2, and we yield 2 photos => 1 batch processed
    assert enc.encode_images_batch.call_count >= 1
    assert db.add_photo.call_count == 2
    assert vs.add_vectors.call_count == 1
    
    # Verify source update
    assert source.status == "active"
    assert source.photo_count == 2
    assert db.update_source.call_count >= 2 # Once for indexing status, once for completion

@pytest.mark.asyncio
async def test_index_source_error(pipeline, mock_connector, mock_components):
    db, vs, _, _ = mock_components
    source = SourceConfig(type=SourceType.LOCAL, name="Error Source", config={})
    
    # Simulate validation error
    from pixelvault.exceptions import SourceError
    mock_connector.validate.side_effect = SourceError("Invalid path")
    pipeline.get_connector = MagicMock(return_value=mock_connector)
    
    await pipeline.index_source(source)
    
    assert source.status == "error"
    assert "Invalid path" in source.error_msg
    db.update_source.assert_called()


