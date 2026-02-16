"""
Google Photos connector using the Picker API.

The Picker API flow is session-based:
1. Backend creates a session → gets pickerUri
2. User opens pickerUri and selects photos
3. Backend polls session until mediaItemsSet=true
4. Backend lists picked items and downloads thumbnails

This connector handles step 4 (enumerate + download) after
the routes_picker.py endpoints manage the session.
"""
from typing import AsyncIterator, Optional
import json
import logging
from pathlib import Path
from datetime import datetime
import asyncio
import aiohttp

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request

from pixelvault.sources.base import BaseConnector
from pixelvault.models import PhotoMetadata, SourceConfig, SourceType
from pixelvault.exceptions import SourceError

logger = logging.getLogger(__name__)

SCOPES = ['https://www.googleapis.com/auth/photospicker.mediaitems.readonly']
PICKER_API_BASE = "https://photospicker.googleapis.com/v1"
CREDS_DIR = Path.home() / ".pixelvault" / "google_creds"


class GooglePhotosConnector(BaseConnector):
    """Connector for Google Photos using the Picker API."""
    
    def __init__(self, source_config: SourceConfig):
        super().__init__(source_config)
        self.creds: Optional[Credentials] = None
        # session_id is set by the indexing route before calling enumerate
        self.session_id: Optional[str] = None
        # picked_items can be pre-loaded by the import route
        self.picked_items: list = []
    
    async def validate(self) -> bool:
        """Check if we have valid credentials."""
        try:
            self._load_credentials()
            return True
        except Exception as e:
            logger.error(f"Validation failed: {e}")
            raise SourceError(f"Google Photos validation failed: {e}")
    
    async def enumerate_photos(
        self,
        since: Optional[str] = None
    ) -> AsyncIterator[PhotoMetadata]:
        """Yield PhotoMetadata for each picked photo.
        
        When used with Picker API, `picked_items` should be pre-loaded
        by calling `load_picked_items(session_id)` first.
        """
        if not self.picked_items:
            if self.session_id:
                await self.load_picked_items(self.session_id)
            else:
                logger.warning("No picked items and no session_id set.")
                return
        
        for item in self.picked_items:
            try:
                yield self._to_photo_metadata(item)
            except Exception as e:
                logger.error(f"Failed to parse item {item.get('id', '?')}: {e}")
    
    async def load_picked_items(self, session_id: str):
        """Fetch all picked items from a completed Picker session."""
        self._load_credentials()
        
        self.picked_items = []
        page_token = None
        
        async with aiohttp.ClientSession() as session:
            while True:
                params = {"sessionId": session_id}
                if page_token:
                    params["pageToken"] = page_token
                
                async with session.get(
                    f"{PICKER_API_BASE}/mediaItems",
                    headers=self._auth_headers(),
                    params=params
                ) as resp:
                    if resp.status != 200:
                        body = await resp.text()
                        raise SourceError(f"Failed to list picked items: {body}")
                    
                    data = await resp.json()
                    items = data.get("mediaItems", [])
                    self.picked_items.extend(items)
                    
                    page_token = data.get("nextPageToken")
                    if not page_token:
                        break
        
        logger.info(f"Loaded {len(self.picked_items)} picked items")
    
    async def get_thumbnail(self, photo: PhotoMetadata) -> bytes:
        """Download thumbnail from baseUrl (requires OAuth bearer token)."""
        base_url = photo.thumbnail_url
        if not base_url:
            raise SourceError(f"No baseUrl for photo {photo.source_photo_id}")
        
        # Picker API baseUrls require the auth token
        url = f"{base_url}=w256-h256-c"
        
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                headers={"Authorization": f"Bearer {self.creds.token}"}
            ) as resp:
                if resp.status != 200:
                    raise SourceError(
                        f"Thumbnail download failed ({resp.status}) for {photo.source_photo_id}"
                    )
                return await resp.read()
    
    async def get_deep_link(self, photo: PhotoMetadata) -> str:
        """Return a link to the photo in Google Photos."""
        return photo.deep_link or ""
    
    # --- Internal helpers ---
    
    def _load_credentials(self):
        """Load and refresh credentials from file."""
        creds_file = CREDS_DIR / f"{self.config.id}.json"
        
        if not creds_file.exists():
            raise SourceError("Not authenticated. Please connect Google Photos first.")
        
        with open(creds_file) as f:
            info = json.load(f)
        
        creds = Credentials.from_authorized_user_info(info, SCOPES)
        
        # Refresh if expired
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                # Save refreshed token
                with open(creds_file, 'w') as f:
                    json.dump(json.loads(creds.to_json()), f)
                logger.info("Credentials refreshed")
            except Exception as e:
                raise SourceError(f"Token refresh failed: {e}")
        
        if not creds.valid:
            raise SourceError("Token invalid. Please re-authenticate.")
        
        self.creds = creds
    
    def _auth_headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.creds.token}",
            "Content-Type": "application/json"
        }
    
    def _to_photo_metadata(self, item: dict) -> PhotoMetadata:
        """Convert a Picker API PickedMediaItem to PhotoMetadata."""
        # Picker API returns: id, type, mediaFile { mimeType, baseUrl }
        media_file = item.get("mediaFile", {})
        base_url = media_file.get("baseUrl", "")
        
        # Deep link opens photo in Google Photos web app (user must be logged in)
        deep_link = f"https://photos.google.com/photo/{item['id']}"
        
        return PhotoMetadata(
            source_type=SourceType.GOOGLE_PHOTOS,
            source_id=self.config.id,
            source_photo_id=item["id"],
            filename=f"google_{item['id'][:8]}.jpg",
            file_format=media_file.get("mimeType", "image/jpeg"),
            thumbnail_url=base_url,
            deep_link=deep_link
        )
