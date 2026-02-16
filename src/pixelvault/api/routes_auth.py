from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse
import logging
import os
import json
from pathlib import Path
from google_auth_oauthlib.flow import Flow

# Allow Google to return additional scopes without oauthlib raising an error
os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"

TOKEN_KEYRING_SERVICE = "pixelvault_google_photos"
SCOPES = ['https://www.googleapis.com/auth/photospicker.mediaitems.readonly']
CLIENT_SECRETS_FILE = "client_secrets.json"

# File-based credential storage
CREDS_DIR = Path.home() / ".pixelvault" / "google_creds"

router = APIRouter()
logger = logging.getLogger(__name__)

def _get_creds_path(source_id: str) -> Path:
    CREDS_DIR.mkdir(parents=True, exist_ok=True)
    return CREDS_DIR / f"{source_id}.json"

def get_flow(request: Request):
    base_url = str(request.base_url).rstrip("/")
    redirect_uri = f"{base_url}/api/auth/google/callback"
    logger.info(f"OAuth redirect_uri: {redirect_uri}")
    
    if not os.path.exists(CLIENT_SECRETS_FILE):
        raise HTTPException(status_code=500, detail="client_secrets.json not found")

    return Flow.from_client_secrets_file(
        CLIENT_SECRETS_FILE,
        scopes=SCOPES,
        redirect_uri=redirect_uri
    )

@router.get("/auth/google/start")
async def auth_google_start(request: Request, source_id: str):
    """Start OAuth flow for Google Photos Picker."""
    try:
        logger.info(f"Starting Google auth for source_id={source_id}")
        flow = get_flow(request)
        authorization_url, state = flow.authorization_url(
            access_type='offline',
            prompt='consent',
            state=source_id
        )
        return RedirectResponse(authorization_url)
    except Exception as e:
        logger.error(f"Failed to start auth: {e}", exc_info=True)
        if "client_secrets.json" in str(e):
             return RedirectResponse("/#settings?error=missing_secrets")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/auth/google/callback")
async def auth_google_callback(request: Request, code: str, state: str = None):
    """Handle OAuth callback — save credentials for Picker API."""
    try:
        if not state:
            raise HTTPException(status_code=400, detail="Missing state (source_id)")
            
        source_id = state
        logger.info(f"Auth callback for source_id={source_id}")
        
        flow = get_flow(request)
        flow.fetch_token(code=code)
        
        creds = flow.credentials
        logger.info(f"Token obtained. valid={creds.valid}, refresh={bool(creds.refresh_token)}")
        
        # Save to file
        creds_data = json.loads(creds.to_json())
        creds_path = _get_creds_path(source_id)
        with open(creds_path, 'w') as f:
            json.dump(creds_data, f)
        
        logger.info(f"Credentials saved to {creds_path}")
        return RedirectResponse("/#settings?google_auth=success")
        
    except Exception as e:
        logger.error(f"Auth callback failed: {e}", exc_info=True)
        return RedirectResponse(f"/#settings?error=auth_failed&details={str(e)}")
