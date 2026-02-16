import os
import asyncio
from pathlib import Path
from typing import AsyncIterator, Optional, List, Set
from datetime import datetime
from PIL import Image
import io

# Optional: try importing pillow_heif for HEIC support
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

from pixelvault.models import PhotoMetadata, SourceConfig, SourceType
from pixelvault.exceptions import SourceError
from .base import BaseConnector

SUPPORTED_EXTENSIONS = {
    '.jpg', '.jpeg', '.png', '.heic', '.heif', '.webp', '.tiff', '.bmp', '.gif'
}

class LocalFolderConnector(BaseConnector):
    def __init__(self, source_config: SourceConfig):
        super().__init__(source_config)
        self.root_path = Path(source_config.config["path"])
        self.recursive = source_config.config.get("recursive", True)

    async def validate(self) -> bool:
        if not self.root_path.exists():
            raise SourceError(f"Path does not exist: {self.root_path}")
        if not self.root_path.is_dir():
            raise SourceError(f"Path is not a directory: {self.root_path}")
        return True

    async def enumerate_photos(
        self, 
        since: Optional[str] = None
    ) -> AsyncIterator[PhotoMetadata]:
        """Scan directory and yield photos."""
        
        # Convert since string to timestamp if provided
        since_ts = 0.0
        if since:
            try:
                # expecting ISO format
                dt = datetime.fromisoformat(since)
                since_ts = dt.timestamp()
            except ValueError:
                pass

        loop = asyncio.get_running_loop()
        
        # Run synchronous file scanning in executor
        # For very large dirs, os.walk is better than rglob for control but rglob is simpler
        # Let's use os.walk or scandir for better performance
        iterator = self._scan_files()
        
        for file_path in iterator:
            try:
                stat = file_path.stat()
                mtime = stat.st_mtime
                
                if mtime <= since_ts:
                    continue
                    
                # Create basic metadata
                # Note: Full metadata extraction happens in AI pipeline
                # Here we provide enough to identify the file
                
                rel_path = str(file_path.relative_to(self.root_path))
                
                yield PhotoMetadata(
                    source_photo_id=rel_path,
                    source_id=self.config.id,
                    source_type=SourceType.LOCAL,
                    filename=file_path.name,
                    file_format=file_path.suffix.lower().lstrip('.'),
                    file_size_bytes=stat.st_size,
                    date_taken=datetime.fromtimestamp(mtime), # Default to mtime
                    # deep_link will be absolute path
                    deep_link=str(file_path.absolute())
                )
                
                # Yield control to event loop occasionally to avoid blocking
                await asyncio.sleep(0)
                
            except Exception as e:
                print(f"Error processing {file_path}: {e}")
                continue

    def _scan_files(self):
        """Generator that yields Path objects."""
        if self.recursive:
            for root, dirs, files in os.walk(self.root_path):
                # Filter hidden directories
                dirs[:] = [d for d in dirs if not d.startswith('.')]
                
                for file in files:
                    if file.startswith('.'):
                        continue
                        
                    path = Path(root) / file
                    if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                        yield path
        else:
            for file in self.root_path.iterdir():
                if file.is_file() and file.suffix.lower() in SUPPORTED_EXTENSIONS and not file.name.startswith('.'):
                    yield file

    async def get_thumbnail(self, photo: PhotoMetadata) -> bytes:
        path = self.root_path / photo.source_photo_id
        
        def _generate():
            try:
                img = Image.open(path)
                img.thumbnail((256, 256))
                
                # Convert to RGB if needed
                if img.mode in ('RGBA', 'LA'):
                    background = Image.new('RGB', img.size, (255, 255, 255))
                    background.paste(img, mask=img.split()[-1])
                    img = background
                elif img.mode != 'RGB':
                    img = img.convert('RGB')
                    
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=85)
                return buf.getvalue()
            except Exception as e:
                raise SourceError(f"Failed to generate thumbnail for {path}: {e}")

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _generate)

    async def get_deep_link(self, photo: PhotoMetadata) -> str:
        return str((self.root_path / photo.source_photo_id).absolute().as_uri())

