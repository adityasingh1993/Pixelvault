from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import FileResponse
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field

from pixelvault.search.engine import SearchEngine
from pixelvault.storage.metadata_db import MetadataDB
from pixelvault.models import SearchResult, SourceType
from pixelvault.config import PixelVaultSettings
from pixelvault.exceptions import PixelVaultError
from .dependencies import get_search_engine, get_db, get_settings
from pathlib import Path

router = APIRouter()

class SearchResponse(BaseModel):
    query: str
    filters_detected: dict
    total_results: int
    results: List[SearchResult]
    search_time_ms: float

@router.get("/search", response_model=SearchResponse)
async def search(
    q: str = Query("", description="Natural language search query"),
    limit: int = Query(50, ge=1, le=200, description="Max results"),
    source: Optional[str] = Query(None, description="Filter by source type"),
    date_after: Optional[str] = Query(None, description="ISO date"),
    date_before: Optional[str] = Query(None, description="ISO date"),
    engine: SearchEngine = Depends(get_search_engine)
):
    start_time = datetime.now()
    
    # 1. Parse Query
    if not q or not q.strip():
        return SearchResponse(
            query="",
            filters_detected={},
            total_results=0,
            results=[],
            search_time_ms=0
        )
    
    try:
        results = await engine.search(q, limit=limit)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
        
    # 2. Apply explicit filters (on top of engine's extraction if needed, 
    # but engine handles extraction. Explicit params should override/augment)
    # For MVP, engine handles extraction. We can pass explicit filters to engine later
    # by modifying SearchEngine.search signature to accept overrides.
    # For now, let's just use what engine gives + post-filter if critical.
    # Actually, the spec says source filter takes precedence.
    # We should update SearchEngine to accept overrides.
    # But for MVP step 1, let's rely on query parsing or simple post-filter.
    
    if source:
        try:
            st = SourceType(source)
            results = [r for r in results if r.source_type == st]
        except ValueError:
            pass # Ignore invalid source type
            
    # Date filters from query params - simple post-filter for MVP
    if date_after:
        try:
            da = datetime.fromisoformat(date_after)
            results = [r for r in results if r.date_taken and r.date_taken >= da]
        except ValueError:
            pass
            
    if date_before:
        try:
            db = datetime.fromisoformat(date_before)
            results = [r for r in results if r.date_taken and r.date_taken <= db]
        except ValueError:
            pass

    duration = (datetime.now() - start_time).total_seconds() * 1000
    
    # Get extracted filters from last query? Engine doesn't return them easily yet.
    # We'd need to expose them. For now, empty dict.
    
    return SearchResponse(
        query=q,
        filters_detected={}, # TODO: Expose from engine
        total_results=len(results),
        results=results,
        search_time_ms=duration
    )

@router.get("/thumbnails/{photo_id}")
async def get_thumbnail(
    photo_id: str,
    db: MetadataDB = Depends(get_db),
    settings: PixelVaultSettings = Depends(get_settings)
):
    record = db.get_photo(photo_id)
    if not record:
        raise HTTPException(status_code=404, detail="Photo not found")
        
    if not record.thumbnail_path:
        raise HTTPException(status_code=404, detail="Thumbnail not generated")
        
    # Serve file
    # Resolve absolute path if stored relative to cache_dir
    thumb_path = Path(record.thumbnail_path)
    if not thumb_path.is_absolute():
        thumb_path = settings.cache_dir / thumb_path
        
    if not thumb_path.exists():
        raise HTTPException(status_code=404, detail="Thumbnail file missing")
    
    return FileResponse(thumb_path, media_type="image/jpeg")
