import pytest
import numpy as np
from pathlib import Path
from datetime import datetime
from pixelvault.storage.metadata_db import MetadataDB
from pixelvault.storage.vector_store import VectorStore
from pixelvault.storage.cache import ThumbnailCache
from pixelvault.models import PhotoRecord, SourceType, SourceConfig, SearchQuery
from pixelvault.exceptions import StorageError

# MetadataDB Tests

def test_metadata_db_init(data_dir):
    db = MetadataDB(data_dir)
    assert (data_dir / "metadata.db").exists()

def test_add_get_photo(data_dir):
    db = MetadataDB(data_dir)
    photo = PhotoRecord(
        source_type=SourceType.LOCAL,
        source_id="test_source",
        source_photo_id="/path/to/photo.jpg",
        filename="photo.jpg",
        date_indexed=datetime.utcnow()
    )
    db.add_photo(photo)
    
    retrieved = db.get_photo(photo.id)
    assert retrieved is not None
    assert retrieved.id == photo.id
    assert retrieved.filename == photo.filename

def test_add_get_source(data_dir):
    db = MetadataDB(data_dir)
    source = SourceConfig(
        type=SourceType.LOCAL,
        name="My Photos",
        config={"path": "/photos"}
    )
    db.add_source(source)
    
    sources = db.get_sources()
    assert len(sources) == 1
    assert sources[0].id == source.id
    assert sources[0].config["path"] == "/photos"


# VectorStore Tests

def test_vector_store_init(data_dir):
    store = VectorStore(data_dir)
    assert (data_dir / "vectors").exists()

def test_add_search_vectors(data_dir):
    store = VectorStore(data_dir)
    vectors = [
        {
            "photo_id": "p1",
            "vector": np.full(768, 0.1, dtype=np.float32),
            "source_type": "local",
            "date_taken": "2023-01-01"
        },
        {
            "photo_id": "p2",
            "vector": np.full(768, -0.1, dtype=np.float32),
            "source_type": "google_photos",
            "date_taken": "2022-01-01"
        }
    ]
    store.add_vectors(vectors)
    
    # Search
    query = np.full(768, 0.1, dtype=np.float32)
    results = store.search(query, SearchQuery(raw_query="test", clean_query="test"), top_k=1)
    
    assert len(results) == 1
    assert results[0]['photo_id'] == "p1"

def test_vector_store_filter(data_dir):
    store = VectorStore(data_dir)
    vectors = [
        {
            "photo_id": "p1",
            "vector": np.full(768, 0.1, dtype=np.float32),
            "source_type": "local",
            "date_taken": "2023-01-01T00:00:00"
        }
    ]
    store.add_vectors(vectors)
    
    # Filter out by source
    query = np.full(768, 0.1, dtype=np.float32)
    filters = SearchQuery(
        raw_query="", clean_query="",
        source_types=[SourceType.GOOGLE_PHOTOS] # Only want google photos
    )
    results = store.search(query, filters)
    assert len(results) == 0


# Cache Tests

def test_thumbnail_cache(settings, sample_image):
    cache = ThumbnailCache(settings)
    source_id = "src1"
    photo_id = "photo1"
    
    # Save
    path = cache.save_thumbnail(source_id, photo_id, sample_image)
    assert path.exists()
    assert path.name == f"{photo_id}.jpg"
    
    # Get
    retrieved_path = cache.get_thumbnail(source_id, photo_id)
    assert retrieved_path == path
    
    # Get non-existent
    assert cache.get_thumbnail("src1", "nonexistent") is None
