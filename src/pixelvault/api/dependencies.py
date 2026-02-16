from functools import lru_cache
from typing import Optional
from fastapi import Request, Depends
from pixelvault.config import PixelVaultSettings
from pixelvault.storage.metadata_db import MetadataDB
from pixelvault.storage.vector_store import VectorStore
from pixelvault.storage.cache import ThumbnailCache
from pixelvault.ai.clip_encoder import CLIPEncoder
from pixelvault.indexer.pipeline import IndexingPipeline
from pixelvault.search.engine import SearchEngine

class GlobalContext:
    def __init__(self):
        self.settings = PixelVaultSettings()
        # Ensure data dir exists
        if not self.settings.data_dir.exists():
            self.settings.data_dir.mkdir(parents=True)
            
        self.db = MetadataDB(self.settings.data_dir)
        self.vector_store = VectorStore(self.settings.data_dir)
        self.cache = ThumbnailCache(self.settings)
        self._encoder: Optional[CLIPEncoder] = None

    @property
    def encoder(self) -> CLIPEncoder:
        if not self._encoder:
            self._encoder = CLIPEncoder(
                self.settings.clip_model,
                self.settings.clip_pretrained,
                self.settings.device
            )
        return self._encoder
    
    def get_indexer(self) -> IndexingPipeline:
        return IndexingPipeline(
            self.settings, self.db, self.vector_store, self.cache, self.encoder
        )

    def get_search_engine(self) -> SearchEngine:
        return SearchEngine(
            self.settings, self.db, self.vector_store, self.encoder
        )

# Global singleton
_ctx = GlobalContext()

def get_context() -> GlobalContext:
    return _ctx

def get_settings() -> PixelVaultSettings:
    return _ctx.settings

def get_db() -> MetadataDB:
    return _ctx.db

def get_vector_store() -> VectorStore:
    return _ctx.vector_store

def get_search_engine() -> SearchEngine:
    return _ctx.get_search_engine()

def get_indexer() -> IndexingPipeline:
    return _ctx.get_indexer()
