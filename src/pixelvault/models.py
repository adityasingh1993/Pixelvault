from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum
from typing import Optional
import uuid


class SourceType(str, Enum):
    LOCAL = "local"
    GOOGLE_PHOTOS = "google_photos"
    APPLE_PHOTOS = "apple_photos"


class PhotoMetadata(BaseModel):
    """Represents a single photo discovered by a source connector."""
    source_type: SourceType
    source_id: str
    source_photo_id: str
    filename: str
    file_format: Optional[str] = None
    file_size_bytes: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    date_taken: Optional[datetime] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    camera_make: Optional[str] = None
    camera_model: Optional[str] = None
    thumbnail_url: Optional[str] = None       # for remote sources
    original_path: Optional[str] = None        # for local sources
    deep_link: Optional[str] = None


class PhotoRecord(PhotoMetadata):
    """Full database record for a photo."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    phash: str = ""
    thumbnail_path: Optional[str] = None
    date_indexed: datetime = Field(default_factory=datetime.utcnow)
    is_duplicate: bool = False
    duplicate_of: Optional[str] = None


class SourceConfig(BaseModel):
    """Registered source connection."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    type: SourceType
    name: str
    config: dict
    last_sync: Optional[datetime] = None
    sync_cursor: Optional[str] = None
    photo_count: int = 0
    status: str = "active"
    error_msg: Optional[str] = None


class SearchQuery(BaseModel):
    """Parsed search request."""
    raw_query: str
    clean_query: str                           # query with filters removed
    date_after: Optional[datetime] = None
    date_before: Optional[datetime] = None
    source_types: Optional[list[SourceType]] = None
    top_k: int = 50


class SearchResult(BaseModel):
    """Single search result item."""
    photo_id: str
    score: float                               # cosine similarity 0-1
    filename: str
    thumbnail_url: str                         # /api/thumbnails/{photo_id}
    source_type: SourceType
    date_taken: Optional[datetime] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    deep_link: Optional[str] = None


class IndexProgress(BaseModel):
    """Real-time indexing progress (sent via WebSocket)."""
    source_id: str
    source_name: str
    status: str                                # "scanning" | "indexing" | "completed" | "error"
    total_photos: int
    indexed_count: int
    failed_count: int
    current_file: Optional[str] = None
    elapsed_seconds: float
    estimated_remaining_seconds: Optional[float] = None
