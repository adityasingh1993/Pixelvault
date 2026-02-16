import pytest
import tempfile
from pathlib import Path
from PIL import Image
import random
import shutil

@pytest.fixture
def temp_dir():
    """Temporary directory that's cleaned up after test."""
    d = Path(tempfile.mkdtemp())
    yield d
    shutil.rmtree(d, ignore_errors=True)

@pytest.fixture
def sample_images(temp_dir):
    """Create 10 sample JPEG images in a temp directory."""
    paths = []
    for i in range(10):
        img = Image.new("RGB", (640, 480), color=(
            random.randint(0, 255),
            random.randint(0, 255),
            random.randint(0, 255)
        ))
        path = temp_dir / f"photo_{i:03d}.jpg"
        img.save(path, "JPEG")
        paths.append(path)
    return paths

@pytest.fixture
def sample_image():
    """Single PIL Image for unit tests."""
    import numpy as np
    # Create a gradient image which is stable for phash
    width, height = 256, 256
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    for y in range(height):
        for x in range(width):
            arr[y, x] = [x % 255, y % 255, (x+y) % 255]
    return Image.fromarray(arr, "RGB")

@pytest.fixture
def data_dir(temp_dir):
    """Configured data directory with subdirs."""
    vectors = temp_dir / "vectors"
    cache = temp_dir / "cache"
    vectors.mkdir()
    cache.mkdir()
    return temp_dir

@pytest.fixture
def settings(data_dir):
    """PixelVaultSettings configured for testing."""
    from pixelvault.config import PixelVaultSettings
    return PixelVaultSettings(
        data_dir=data_dir,
        cache_dir=data_dir / "cache",
        vectors_dir=data_dir / "vectors",
        device="cpu",
        batch_size=4,  # small for fast tests
    )
