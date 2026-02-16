from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional
from pixelvault.models import PhotoMetadata, SourceConfig

class BaseConnector(ABC):
    """Abstract base for all photo source connectors.
    
    Connectors are READ-ONLY. They never modify, move, or delete photos.
    They enumerate photos, provide metadata, and serve thumbnails.
    """

    def __init__(self, source_config: SourceConfig):
        self.config = source_config

    @abstractmethod
    async def validate(self) -> bool:
        """Check if the source is accessible and credentials are valid.
        Raises SourceError with details if not."""
        ...

    @abstractmethod
    async def enumerate_photos(
        self, 
        since: Optional[str] = None  # ISO timestamp for incremental sync
    ) -> AsyncIterator[PhotoMetadata]:
        """Yield PhotoMetadata for each photo in the source.
        
        If `since` is provided, only yield photos added/modified after that time.
        Must handle pagination internally (e.g., Google Photos nextPageToken).
        """
        ...

    @abstractmethod
    async def get_thumbnail(self, photo: PhotoMetadata) -> bytes:
        """Return thumbnail image bytes (JPEG, max 256x256).
        
        For remote sources: download from thumbnail URL.
        For local sources: generate from original file.
        """
        ...

    @abstractmethod
    async def get_deep_link(self, photo: PhotoMetadata) -> str:
        """Return a URL or URI that opens this photo in its native app."""
        ...

    async def get_sync_cursor(self) -> Optional[str]:
        """Return an opaque cursor for the current sync position.
        Used for incremental sync on next run."""
        return self.config.sync_cursor
