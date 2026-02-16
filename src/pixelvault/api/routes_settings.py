from fastapi import APIRouter, Depends
from typing import Dict, Any
import logging
from .dependencies import get_settings, get_context

router = APIRouter()

@router.get("/settings")
def get_current_settings(settings = Depends(get_settings)) -> Dict[str, Any]:
    # Return safe subset of settings
    return {
        "data_dir": str(settings.data_dir),
        "device": settings.device,
        "clip_model": settings.clip_model,
        # Add more as needed
    }

@router.get("/health")
def health_check(ctx = Depends(get_context)):
    return {
        "status": "healthy",
        "version": "0.1.0",
        "device": ctx.settings.device,
        "model_loaded": ctx._encoder is not None
    }
