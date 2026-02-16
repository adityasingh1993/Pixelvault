from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, BackgroundTasks, HTTPException
from typing import Optional, List, Dict, Any
from threading import Lock
import logging
import asyncio
from datetime import datetime

from pixelvault.indexer.pipeline import IndexingPipeline
from pixelvault.models import IndexProgress
from .dependencies import get_indexer

logger = logging.getLogger(__name__)

router = APIRouter()

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self._lock = Lock()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        with self._lock:
            self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        with self._lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)

    async def broadcast(self, message: Dict[str, Any]):
        # Iterate over a copy to avoid modification during iteration issues if implementation changes
        # efficiently using lock
        conns = []
        with self._lock:
            conns = list(self.active_connections)
            
        for connection in conns:
            try:
                await connection.send_json(message)
            except Exception:
                # If send fails, assume disconnected or error, handle lazily or let disconnect handle it
                pass

manager = ConnectionManager() # Global manager for simplicity

@router.post("/index")
async def trigger_indexing(
    background_tasks: BackgroundTasks,
    source_id: Optional[str] = None,
    full_reindex: bool = False,
    indexer: IndexingPipeline = Depends(get_indexer)
):
    if indexer.is_running:
        raise HTTPException(status_code=409, detail="Indexing already in progress")
        
    # Start in background
    background_tasks.add_task(run_indexing, indexer, source_id, full_reindex)
    
    return {"status": "started", "message": "Indexing started in background"}

async def run_indexing(indexer: IndexingPipeline, source_id: Optional[str], full_reindex: bool):
    loop = asyncio.get_running_loop()
    
    def on_progress(p: IndexProgress):
        # Broadcast progress using create_task since we are in the loop
        # Check if loop is running/open just in case, though it should be.
        if loop.is_running():
            loop.create_task(manager.broadcast({
                "type": "progress",
                "data": p.dict()
            }))
        
    try:
        # Get sources from DB
        sources = indexer.db.get_sources()
        if source_id:
            sources = [s for s in sources if s.id == source_id]
            
        if not sources:
            logger.warning("No sources to index")
            await manager.broadcast({"type": "error", "data": {"message": "No sources found"}})
            return

        for source in sources:
             await indexer.index_source(source, full_reindex=full_reindex, progress_callback=on_progress)
             
        await manager.broadcast({"type": "completed", "data": {"message": "All sources indexed"}})
        
    except Exception as e:
        logger.error(f"Indexing failed: {e}", exc_info=True)
        await manager.broadcast({"type": "error", "data": {"message": str(e)}})

@router.get("/index/status")
async def get_status(indexer: IndexingPipeline = Depends(get_indexer)):
    return {"is_running": indexer.is_running}

@router.websocket("/index/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
