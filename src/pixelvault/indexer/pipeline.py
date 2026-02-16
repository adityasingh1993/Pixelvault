import asyncio
import logging
import time
import io
from datetime import datetime
from typing import List, Callable, Optional, Tuple
from pathlib import Path
from PIL import Image

from pixelvault.config import PixelVaultSettings
from pixelvault.models import (
    SourceConfig, PhotoMetadata, PhotoRecord, IndexProgress, SourceType
)
from pixelvault.storage.metadata_db import MetadataDB
from pixelvault.storage.vector_store import VectorStore
from pixelvault.storage.cache import ThumbnailCache
from pixelvault.ai.clip_encoder import CLIPEncoder
from pixelvault.ai.metadata import extract_metadata
from pixelvault.ai.dedup import compute_phash
from pixelvault.sources.base import BaseConnector
from pixelvault.sources.local_folder import LocalFolderConnector
from pixelvault.exceptions import PixelVaultError

logger = logging.getLogger(__name__)

class IndexingPipeline:
    def __init__(
        self,
        settings: PixelVaultSettings,
        metadata_db: MetadataDB,
        vector_store: VectorStore,
        cache: ThumbnailCache,
        clip_encoder: CLIPEncoder
    ):
        self.settings = settings
        self.db = metadata_db
        self.vector_store = vector_store
        self.cache = cache
        self.encoder = clip_encoder
        self._shutdown_event = asyncio.Event()
        self._is_running = False

    def get_connector(self, source: SourceConfig) -> BaseConnector:
        if source.type == SourceType.LOCAL:
            return LocalFolderConnector(source)
        elif source.type == SourceType.GOOGLE_PHOTOS:
            from pixelvault.sources.google_photos import GooglePhotosConnector
            return GooglePhotosConnector(source)
        # Add other types here
        raise NotImplementedError(f"Unsupported source type: {source.type}")

    @property
    def is_running(self) -> bool:
        return self._is_running

    async def index_source(
        self, 
        source: SourceConfig, 
        full_reindex: bool = False, 
        progress_callback: Optional[Callable[[IndexProgress], None]] = None
    ):
        """Run indexing pipeline for a single source."""
        self._is_running = True
        connector = self.get_connector(source)
        
        # Validate connection
        try:
            await connector.validate()
        except PixelVaultError as e:
            logger.error(f"Source validation failed: {e}")
            self._update_source_status(source, "error", str(e))
            return

        self._update_source_status(source, "indexing")
        
        start_time = time.time()
        processed_count = 0
        failed_count = 0
        batch = []
        
        try:
            if not source.sync_cursor:
                # If full scan, maybe clear old data? 
                # For MVP, just append/upsert.
                pass

            async for photo_meta in connector.enumerate_photos(since=source.sync_cursor):
                if self._shutdown_event.is_set():
                    break
                
                batch.append(photo_meta)
                
                if len(batch) >= self.settings.batch_size:
                    p, f = await self._process_batch(source, batch, connector)
                    processed_count += p
                    failed_count += f
                    batch = []
                    
                    if progress_callback:
                        self._report_progress(progress_callback, source, processed_count, failed_count, photo_meta.filename, start_time)

            # Process remaining
            if batch:
                p, f = await self._process_batch(source, batch, connector)
                processed_count += p
                failed_count += f
            
            # Update source state
            source.status = "active"
            source.last_sync = datetime.utcnow()
            source.photo_count += processed_count
            source.sync_cursor = datetime.utcnow().isoformat()
            source.error_msg = None
            
            self.db.update_source(source)

        except Exception as e:
            logger.exception(f"Indexing failed for {source.name}")
            self._update_source_status(source, "error", str(e))

    async def _process_batch(
        self, 
        source: SourceConfig, 
        batch: List[PhotoMetadata],
        connector: BaseConnector
    ) -> Tuple[int, int]:
        """Process a batch of photos: dedup -> metadata -> embedding -> save."""
        processed = 0
        failed = 0
        
        loop = asyncio.get_running_loop()
        
        # Lists to hold data for batch operations
        final_records: List[PhotoRecord] = []
        imgs_for_clip: List[Image.Image] = []
        vectors_to_save: List[dict] = []
        
        for meta in batch:
            try:
                # 1. Get Thumbnail
                thumb_bytes = await connector.get_thumbnail(meta)
                img = Image.open(io.BytesIO(thumb_bytes))
                
                # 2. Compute pHash
                phash = compute_phash(img)
                
                # 3. Create Record
                record = PhotoRecord(
                    # Copy fields from metadata
                    source_type=meta.source_type,
                    source_id=meta.source_id,
                    source_photo_id=meta.source_photo_id,
                    filename=meta.filename,
                    file_format=meta.file_format,
                    file_size_bytes=meta.file_size_bytes,
                    width=meta.width if meta.width else img.width,
                    height=meta.height if meta.height else img.height,
                    date_taken=meta.date_taken,
                    deep_link=meta.deep_link,
                    # Add computed fields
                    phash=phash
                )
                
                # 4. Extract EXIF (if local path available)
                # Note: Remote sources might provide EXIF in PhotoMetadata directly
                if meta.original_path:
                    exif = extract_metadata(Path(meta.original_path))
                    # Update record with EXIF data if present in extracted but missing in record
                    if exif.get("date_taken") and not record.date_taken:
                        record.date_taken = exif["date_taken"]
                    if exif.get("latitude"): record.latitude = exif["latitude"]
                    if exif.get("longitude"): record.longitude = exif["longitude"]
                    if exif.get("camera_make"): record.camera_make = exif["camera_make"]
                    if exif.get("camera_model"): record.camera_model = exif["camera_model"]
                
                # 5. Save Thumbnail to Cache
                self.cache.save_thumbnail(source.id, record.id, img)
                record.thumbnail_path = f"{source.id}/{record.id}.jpg"
                
                final_records.append(record)
                imgs_for_clip.append(img)
                
            except Exception as e:
                logger.error(f"Failed to process {meta.filename}: {e}")
                failed += 1

        if not final_records:
            return 0, failed

        # 6. CLIP Embedding (Batch)
        try:
            # Run blocking CLIP encoding in executor
            embeddings = await loop.run_in_executor(
                None, self.encoder.encode_images_batch, imgs_for_clip
            )
            
            # 7. Prepare Vectors
            for record, emb in zip(final_records, embeddings):
                vectors_to_save.append({
                    "photo_id": record.id,
                    "vector": emb,
                    "source_type": record.source_type.value,
                    "date_taken": record.date_taken.isoformat() if record.date_taken else None
                })
            
            # 8. DB Transaction (SQLite + LanceDB)
            # Add photos to SQLite
            for record in final_records:
                self.db.add_photo(record)
                
            # Add vectors to LanceDB
            self.vector_store.add_vectors(vectors_to_save)
            
            processed = len(final_records)
            
        except Exception as e:
            logger.error(f"Batch embedding/save failed: {e}")
            # If batch save fails, mark all as failed
            failed += len(final_records)
            processed = 0
            
        return processed, failed

    def _update_source_status(self, source: SourceConfig, status: str, msg: str = None):
        source.status = status
        source.error_msg = msg
        self.db.update_source(source)

    def _report_progress(self, callback, source, processed, failed, current_file, start_time):
        progress = IndexProgress(
            source_id=source.id,
            source_name=source.name,
            status="indexing",
            total_photos=0,
            indexed_count=processed,
            failed_count=failed,
            current_file=current_file,
            elapsed_seconds=time.time() - start_time
        )
        callback(progress)
