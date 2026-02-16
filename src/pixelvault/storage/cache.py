import shutil
from pathlib import Path
from typing import Optional
from PIL import Image
import os
from pixelvault.config import PixelVaultSettings
from pixelvault.exceptions import StorageError

class ThumbnailCache:
    def __init__(self, settings: PixelVaultSettings):
        self.cache_dir = settings.cache_dir
        self.max_size_mb = 5000  # Default 5GB, should come from settings if added there
        self.thumbnail_size = (settings.thumbnail_size, settings.thumbnail_size)
        self.quality = settings.thumbnail_quality
        self._init_cache()

    def _init_cache(self):
        if not self.cache_dir.exists():
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def get_thumbnail_path(self, source_id: str, photo_id: str) -> Path:
        """Return the expected path for a thumbnail."""
        source_dir = self.cache_dir / source_id
        return source_dir / f"{photo_id}.jpg"

    def save_thumbnail(self, source_id: str, photo_id: str, image: Image.Image) -> Path:
        """Save a thumbnail to the cache."""
        try:
            source_dir = self.cache_dir / source_id
            source_dir.mkdir(exist_ok=True)
            
            path = self.get_thumbnail_path(source_id, photo_id)
            
            # Resize/Crop logic
            # simple resize for now, potentially crop to square later
            img = image.copy()
            img.thumbnail(self.thumbnail_size)
            
            # Create a new white background image if RGBA
            if img.mode in ('RGBA', 'LA'):
                background = Image.new('RGB', img.size, (255, 255, 255))
                background.paste(img, mask=img.split()[-1])
                img = background
            
            img.save(path, "JPEG", quality=self.quality)
            return path
        except Exception as e:
            raise StorageError(f"Failed to save thumbnail: {e}")

    def get_thumbnail(self, source_id: str, photo_id: str) -> Optional[Path]:
        """Return path if exists, else None."""
        path = self.get_thumbnail_path(source_id, photo_id)
        if path.exists():
            # Update access time for LRU
            os.utime(path, None)
            return path
        return None

    def evict_if_needed(self):
        """Check cache size and evict LRU items if over limit."""
        # Simple implementation: calculate total size
        # If > max_size, delete oldest files until under limit
        try:
            total_size = sum(f.stat().st_size for f in self.cache_dir.glob('**/*.jpg'))
            limit_bytes = self.max_size_mb * 1024 * 1024
            
            if total_size > limit_bytes:
                # Find all files with mtime
                files = list(self.cache_dir.glob('**/*.jpg'))
                files.sort(key=lambda f: f.stat().st_atime)
                
                deleted_size = 0
                for f in files:
                    s = f.stat().st_size
                    f.unlink()
                    deleted_size += s
                    total_size -= s
                    if total_size <= limit_bytes:
                        break
        except Exception as e:
            # Don't crash on eviction failure, just log it
            print(f"Warning: Cache eviction failed: {e}")
