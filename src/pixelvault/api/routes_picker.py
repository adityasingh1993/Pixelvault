"""
Google Photos Picker API routes.

Flow:
  1. POST /api/photos/session           → create picker session, return pickerUri
  2. GET  /api/photos/session/{id}      → poll session status
  3. POST /api/photos/import/{id}       → fetch picked items + trigger indexing
  4. DELETE /api/photos/session/{id}    → clean up session
"""
from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends
import logging
import json
import aiohttp
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request as GoogleAuthRequest

from .dependencies import get_indexer
from pixelvault.indexer.pipeline import IndexingPipeline

router = APIRouter()
logger = logging.getLogger(__name__)

PICKER_API_BASE = "https://photospicker.googleapis.com/v1"
SCOPES = ['https://www.googleapis.com/auth/photospicker.mediaitems.readonly']
CREDS_DIR = Path.home() / ".pixelvault" / "google_creds"


def _load_creds(source_id: str) -> Credentials:
    """Load and refresh credentials from file."""
    creds_file = CREDS_DIR / f"{source_id}.json"
    
    if not creds_file.exists():
        raise HTTPException(status_code=401, detail="Not authenticated. Connect Google Photos first.")
    
    with open(creds_file) as f:
        info = json.load(f)
    
    creds = Credentials.from_authorized_user_info(info, SCOPES)
    
    if creds.expired and creds.refresh_token:
        creds.refresh(GoogleAuthRequest())
        with open(creds_file, 'w') as f:
            json.dump(json.loads(creds.to_json()), f)
    
    if not creds.valid:
        raise HTTPException(status_code=401, detail="Token expired. Re-authenticate.")
    
    return creds


def _auth_headers(creds: Credentials) -> dict:
    return {
        "Authorization": f"Bearer {creds.token}",
        "Content-Type": "application/json"
    }


async def _fetch_picked_items(creds: Credentials, session_id: str) -> list:
    """Fetch all picked media items from a completed session."""
    all_items = []
    page_token = None
    
    async with aiohttp.ClientSession() as session:
        while True:
            params = {"sessionId": session_id}
            if page_token:
                params["pageToken"] = page_token
            
            async with session.get(
                f"{PICKER_API_BASE}/mediaItems",
                headers=_auth_headers(creds),
                params=params
            ) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    raise HTTPException(
                        status_code=resp.status,
                        detail=f"Failed to list items: {body}"
                    )
                
                data = await resp.json()
                items = data.get("mediaItems", [])
                all_items.extend(items)
                
                page_token = data.get("nextPageToken")
                if not page_token:
                    break
    
    return all_items


# ── Session Management ─────────────────────────────────────────

@router.post("/photos/session")
async def create_picker_session(source_id: str):
    """Create a new Picker session and return the pickerUri."""
    creds = _load_creds(source_id)
    
    async with aiohttp.ClientSession() as session:
        async with session.post(
            f"{PICKER_API_BASE}/sessions",
            headers=_auth_headers(creds),
            json={}
        ) as resp:
            if resp.status != 200:
                body = await resp.text()
                logger.error(f"Picker session create failed ({resp.status}): {body}")
                raise HTTPException(status_code=resp.status, detail=f"Google API error: {body}")
            
            data = await resp.json()
            logger.info(f"Picker session created: {data.get('id')}")
            
            return {
                "session_id": data["id"],
                "picker_uri": data["pickerUri"],
                "polling_config": data.get("pollingConfig", {})
            }


@router.get("/photos/session/{session_id}")
async def poll_picker_session(session_id: str, source_id: str):
    """Poll session to check if user finished selecting."""
    creds = _load_creds(source_id)
    
    async with aiohttp.ClientSession() as session:
        async with session.get(
            f"{PICKER_API_BASE}/sessions/{session_id}",
            headers=_auth_headers(creds)
        ) as resp:
            if resp.status != 200:
                body = await resp.text()
                logger.error(f"Poll failed ({resp.status}): {body}")
                raise HTTPException(status_code=resp.status, detail=f"Google API error: {body}")
            
            data = await resp.json()
            return {
                "session_id": data["id"],
                "media_items_set": data.get("mediaItemsSet", False),
                "picker_uri": data.get("pickerUri"),
                "polling_config": data.get("pollingConfig", {})
            }


@router.get("/photos/picked/{session_id}")
async def list_picked_items(session_id: str, source_id: str):
    """List picked media items in this session."""
    creds = _load_creds(source_id)
    all_items = await _fetch_picked_items(creds, session_id)
    
    logger.info(f"Retrieved {len(all_items)} picked items")
    return {"items": all_items, "total": len(all_items)}


# ── Import & Indexing ──────────────────────────────────────────

@router.post("/photos/import/{session_id}")
async def import_picked_photos(
    session_id: str,
    source_id: str,
    background_tasks: BackgroundTasks,
    indexer: IndexingPipeline = Depends(get_indexer)
):
    """Fetch picked items from session and run indexing pipeline."""
    creds = _load_creds(source_id)
    
    # Fetch picked items from Google
    picked_items = await _fetch_picked_items(creds, session_id)
    
    if not picked_items:
        raise HTTPException(status_code=400, detail="No items selected.")
    
    logger.info(f"Importing {len(picked_items)} photos from session {session_id}")
    
    # Get source from DB
    sources = indexer.db.get_sources()
    source = next((s for s in sources if s.id == source_id), None)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    
    # Run indexing in background
    background_tasks.add_task(
        _run_picker_indexing, indexer, source, picked_items
    )
    
    return {
        "status": "importing",
        "total_items": len(picked_items),
        "message": f"Importing {len(picked_items)} photos in background..."
    }


async def _run_picker_indexing(indexer: IndexingPipeline, source, picked_items: list):
    """Background task: create connector with pre-loaded items and index."""
    from pixelvault.sources.google_photos import GooglePhotosConnector
    
    try:
        # Create connector with picked items pre-loaded
        connector = GooglePhotosConnector(source)
        connector.picked_items = picked_items
        
        # The pipeline's index_source creates its own connector via get_connector,
        # so we need to process directly using the pipeline's _process_batch.
        indexer._is_running = True
        indexer._update_source_status(source, "indexing")
        
        import time
        start_time = time.time()
        processed = 0
        failed = 0
        
        # Validate credentials
        await connector.validate()
        
        # Enumerate and process in batches
        batch = []
        async for photo_meta in connector.enumerate_photos():
            batch.append(photo_meta)
            
            if len(batch) >= indexer.settings.batch_size:
                p, f = await indexer._process_batch(source, batch, connector)
                processed += p
                failed += f
                batch = []
        
        # Process remaining
        if batch:
            p, f = await indexer._process_batch(source, batch, connector)
            processed += p
            failed += f
        
        # Update source
        from datetime import datetime
        source.status = "active"
        source.last_sync = datetime.utcnow()
        source.photo_count = (source.photo_count or 0) + processed
        source.sync_cursor = datetime.utcnow().isoformat()
        source.error_msg = None
        indexer.db.update_source(source)
        indexer._is_running = False
        
        logger.info(f"Picker import done: {processed} indexed, {failed} failed")
        
    except Exception as e:
        logger.error(f"Picker import failed: {e}", exc_info=True)
        indexer._update_source_status(source, "error", str(e))
        indexer._is_running = False


# ── Cleanup ────────────────────────────────────────────────────

@router.delete("/photos/session/{session_id}")
async def delete_picker_session(session_id: str, source_id: str):
    """Clean up a completed picker session."""
    creds = _load_creds(source_id)
    
    async with aiohttp.ClientSession() as session:
        async with session.delete(
            f"{PICKER_API_BASE}/sessions/{session_id}",
            headers=_auth_headers(creds)
        ) as resp:
            if resp.status not in (200, 204):
                body = await resp.text()
                logger.warning(f"Session delete failed ({resp.status}): {body}")
            
    return {"status": "deleted"}
