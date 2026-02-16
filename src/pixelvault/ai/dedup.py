import imagehash
from PIL import Image
from pathlib import Path

DUPLICATE_THRESHOLD = 6

def compute_phash(image: Image.Image, hash_size: int = 8) -> str:
    """Compute perceptual hash of an image."""
    return str(imagehash.phash(image, hash_size=hash_size))

def is_duplicate(hash1: str, hash2: str) -> bool:
    """Check if two hashes represent the same image."""
    if not hash1 or not hash2:
        return False
    # imagehash.hex_to_hash returns ImageHash object
    # we can subtract them to get hamming distance
    try:
        h1 = imagehash.hex_to_hash(hash1)
        h2 = imagehash.hex_to_hash(hash2)
        return (h1 - h2) <= DUPLICATE_THRESHOLD
    except Exception:
        return False
