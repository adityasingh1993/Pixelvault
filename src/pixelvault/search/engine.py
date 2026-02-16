import logging
import asyncio
from typing import List
from pixelvault.config import PixelVaultSettings
from pixelvault.models import SearchQuery, SearchResult
from pixelvault.storage.metadata_db import MetadataDB
from pixelvault.storage.vector_store import VectorStore
from pixelvault.ai.clip_encoder import CLIPEncoder
from .filters import FilterExtractor

logger = logging.getLogger(__name__)

class SearchEngine:
    def __init__(
        self,
        settings: PixelVaultSettings,
        metadata_db: MetadataDB,
        vector_store: VectorStore,
        clip_encoder: CLIPEncoder
    ):
        self.settings = settings
        self.db = metadata_db
        self.vector_store = vector_store
        self.encoder = clip_encoder
        self.filter_extractor = FilterExtractor()

    async def search(self, raw_query: str, limit: int = 50) -> List[SearchResult]:
        """Execute a natural language search."""
        
        # 1. Parse Query
        query = self.filter_extractor.extract(raw_query)
        if limit:
            query.top_k = min(limit, self.settings.max_top_k)
            
        logger.info(f"Searching for: '{query.clean_query}' with filters: {query}")
        
        # 2. Encode Text Query
        # Run in executor to avoid blocking
        loop = asyncio.get_running_loop()
        try:
            query_vector = await loop.run_in_executor(
                None, self.encoder.encode_text, query.clean_query
            )
        except Exception as e:
            logger.error(f"Text encoding failed: {e}")
            return []
            
        # 3. Vector Search
        # Returns list of dicts: {'photo_id': str, 'score': float}
        vector_results = self.vector_store.search(query_vector, query, top_k=query.top_k)
        
        if not vector_results:
            return []
            
        # 4. Hydrate Results
        results: List[SearchResult] = []
        
        # Collect IDs to fetch in batch (if DB supports it, for now loop)
        # Or better yet, implement get_photos(ids) in MetadataDB
        
        for res in vector_results:
            photo_id = res["photo_id"]
            score = res["score"]
            
            record = self.db.get_photo(photo_id)
            if not record:
                logger.warning(f"Photo {photo_id} returned by vector store but not found in metadata DB")
                continue
                
            # Construct SearchResult
            # Thumbnail URL: assuming local dev server structure
            # In a real app, this should be absolute or handled by API router
            thumbnail_url = f"/api/thumbnails/{photo_id}"
            
            result = SearchResult(
                photo_id=record.id,
                score=score,
                filename=record.filename,
                thumbnail_url=thumbnail_url,
                source_type=record.source_type,
                date_taken=record.date_taken,
                latitude=record.latitude,
                longitude=record.longitude,
                deep_link=record.deep_link
            )
            results.append(result)
            
        return results
