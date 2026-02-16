from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Body
from typing import List, Dict, Any
from pydantic import BaseModel
import logging

from pixelvault.storage.metadata_db import MetadataDB
from pixelvault.storage.vector_store import VectorStore
from pixelvault.models import SourceConfig, SourceType
from .dependencies import get_db, get_vector_store

logger = logging.getLogger(__name__)

router = APIRouter()

class SourceCreateRequest(BaseModel):
    type: SourceType
    name: str
    config: Dict[str, Any] = {}

@router.get("/sources", response_model=Dict[str, List[SourceConfig]])
async def list_sources(db: MetadataDB = Depends(get_db)):
    sources = db.get_sources()
    return {"sources": sources}

@router.post("/sources", status_code=201)
async def create_source(
    request: SourceCreateRequest,
    db: MetadataDB = Depends(get_db)
):
    source = SourceConfig(
        type=request.type,
        name=request.name,
        config=request.config,
        status="active"
    )
    
    try:
        db.add_source(source)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create source: {e}")
        
    return {"source": source}

@router.delete("/sources/{source_id}")
async def delete_source(
    source_id: str,
    delete_data: bool = False,
    db: MetadataDB = Depends(get_db),
    vector_store: VectorStore = Depends(get_vector_store)
):
    # verify exists
    sources = db.get_sources()
    source = next((s for s in sources if s.id == source_id), None)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
        
    try:
        if delete_data:
            # 1. Get photo IDs
            photo_ids = db.get_photo_ids_for_source(source_id)
            
            # 2. Delete vectors
            if photo_ids:
                vector_store.delete_vectors(photo_ids)
                
            # 3. Delete photos data
            db.delete_photos_for_source(source_id)
            
        # 4. Delete source record
        db.delete_source(source_id)
        
    except Exception as e:
        logger.error(f"Failed to delete source {source_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    return {"deleted": True, "message": "Source deleted"}


