import pytest
import os
from pathlib import Path
from PIL import Image
import asyncio
from datetime import datetime, timedelta
from pixelvault.sources.local_folder import LocalFolderConnector
from pixelvault.models import SourceConfig, SourceType, PhotoMetadata
from pixelvault.exceptions import SourceError

@pytest.fixture
def source_config(temp_dir):
    return SourceConfig(
        type=SourceType.LOCAL,
        name="Test Photos",
        config={"path": str(temp_dir / "photos"), "recursive": True}
    )

@pytest.fixture
def photos_dir(temp_dir):
    p = temp_dir / "photos"
    p.mkdir()
    return p

@pytest.mark.asyncio
async def test_validate_success(source_config, photos_dir):
    connector = LocalFolderConnector(source_config)
    assert await connector.validate() is True

@pytest.mark.asyncio
async def test_validate_fail(source_config):
    # Path doesn't exist
    source_config.config["path"] = "/non/existent/path"
    connector = LocalFolderConnector(source_config)
    with pytest.raises(SourceError):
        await connector.validate()

@pytest.mark.asyncio
async def test_enumerate_photos(source_config, photos_dir, sample_image):
    # Create some photos
    photo1 = photos_dir / "photo1.jpg"
    sample_image.save(photo1)
    
    # Subdirectory
    sub = photos_dir / "vacation"
    sub.mkdir()
    photo2 = sub / "photo2.png"
    sample_image.save(photo2)
    
    # Text file (should be ignored)
    (photos_dir / "notes.txt").write_text("not a photo")
    
    connector = LocalFolderConnector(source_config)
    photos = []
    async for photo in connector.enumerate_photos():
        photos.append(photo)
        
    assert len(photos) == 2
    filenames = {p.filename for p in photos}
    assert "photo1.jpg" in filenames
    assert "photo2.png" in filenames
    
    # Check metadata
    p1 = next(p for p in photos if p.filename == "photo1.jpg")
    assert p1.source_type == SourceType.LOCAL
    assert p1.source_id == source_config.id
    assert p1.source_photo_id == "photo1.jpg"

@pytest.mark.asyncio
async def test_enumerate_incremental(source_config, photos_dir, sample_image):
    connector = LocalFolderConnector(source_config)
    
    # Create old photo
    photo1 = photos_dir / "old.jpg"
    sample_image.save(photo1)
    
    # Set mtime to past
    past = (datetime.now() - timedelta(days=10)).timestamp()
    os.utime(photo1, (past, past))
    
    # Create new photo
    photo2 = photos_dir / "new.jpg"
    sample_image.save(photo2)
    
    # Sync since yesterday
    yesterday = (datetime.now() - timedelta(days=1)).isoformat()
    
    photos = []
    async for photo in connector.enumerate_photos(since=yesterday):
        photos.append(photo)
        
    assert len(photos) == 1
    assert photos[0].filename == "new.jpg"

@pytest.mark.asyncio
async def test_get_thumbnail(source_config, photos_dir, sample_image):
    photo_path = photos_dir / "thumb_test.jpg"
    sample_image.save(photo_path)
    
    connector = LocalFolderConnector(source_config)
    
    # Create dummy metadata
    meta = PhotoMetadata(
        source_type=SourceType.LOCAL,
        source_id=source_config.id,
        source_photo_id="thumb_test.jpg",
        filename="thumb_test.jpg"
    )
    
    thumb_bytes = await connector.get_thumbnail(meta)
    assert len(thumb_bytes) > 0
    assert thumb_bytes.startswith(b"\xff\xd8")  # JPEG header


