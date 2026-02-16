import pytest
from pathlib import Path
from PIL import Image
from pixelvault.ai.metadata import extract_metadata
from pixelvault.ai.dedup import compute_phash, is_duplicate
from pixelvault.ai.clip_encoder import CLIPEncoder

# Metadata Tests

def test_extract_metadata_no_exif(sample_image, temp_dir):
    path = temp_dir / "no_exif.jpg"
    sample_image.save(path)
    meta = extract_metadata(path)
    assert meta["width"] == 256
    assert meta["height"] == 256
    assert meta["date_taken"] is None

# Dedup Tests

def test_phash_computation(sample_image):
    h = compute_phash(sample_image)
    assert len(h) == 16  # standard implementation returns 16 hex chars for hash_size=8
    # actually imagehash.phash returns ImageHash object which stringifies to hex.
    # 8x8 hash = 64 bits = 16 hex chars. Correct.

def test_is_duplicate(sample_image):
    h1 = compute_phash(sample_image)
    # Same image -> duplicate
    assert is_duplicate(h1, h1)
    
    # Slightly modified image
    img2 = sample_image.copy()
    # Change one pixel
    img2.putpixel((0,0), (0,0,0))
    h2 = compute_phash(img2)
    # Should still be duplicate (very close hash)
    assert is_duplicate(h1, h2)


# CLIP Tests (Mocked)

@pytest.fixture
def mock_clip_encoder(monkeypatch):
    """Mock CLIPEncoder to avoid loading heavy model during unit tests."""
    import numpy as np
    
    class MockEncoder:
        def __init__(self, *args, **kwargs):
            self.embedding_dim = 768
            
        def encode_image(self, img):
            return np.zeros(768, dtype=np.float32)
            
        def encode_text(self, text):
            return np.zeros(768, dtype=np.float32)
            
        def encode_images_batch(self, images):
            return np.zeros((len(images), 768), dtype=np.float32)

    monkeypatch.setattr("pixelvault.ai.clip_encoder.CLIPEncoder", MockEncoder)


def test_clip_encoder_mocked(mock_clip_encoder):
    from pixelvault.ai.clip_encoder import CLIPEncoder
    encoder = CLIPEncoder("mock", "mock")
    assert encoder.embedding_dim == 768
    
    img = Image.new("RGB", (100, 100))
    vec = encoder.encode_image(img)
    assert vec.shape == (768,)
    
    vecs = encoder.encode_images_batch([img, img])
    assert vecs.shape == (2, 768)

@pytest.mark.skip(reason="Requires model download, slow. Run manually if needed.")
def test_clip_encoder_real():
    # Only run if you want to test real model loading
    encoder = CLIPEncoder("ViT-B-16-SigLIP-256", "webli", device="cpu")
    img = Image.new("RGB", (256, 256))
    vec = encoder.encode_image(img)
    assert vec.shape == (768,)
