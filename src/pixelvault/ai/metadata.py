from PIL import Image
from PIL.ExifTags import TAGS
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

def extract_metadata(image_path: Path) -> Dict[str, Any]:
    """Extract EXIF metadata from an image file."""
    result = {
        "width": None,
        "height": None,
        "date_taken": None,
        "latitude": None,
        "longitude": None,
        "camera_make": None,
        "camera_model": None,
    }

    try:
        img = Image.open(image_path)
        result["width"] = img.width
        result["height"] = img.height
        
        exif_data = img._getexif()
        if not exif_data:
            return result

        # Date
        for tag_key in ["DateTimeOriginal", "DateTimeDigitized", "DateTime"]:
            tag_id = next((k for k, v in TAGS.items() if v == tag_key), None)
            if tag_id and tag_id in exif_data:
                try:
                    date_str = exif_data[tag_id]
                    # Handle multiple formats if needed, standard is YYYY:MM:DD HH:MM:SS
                    result["date_taken"] = datetime.strptime(
                        date_str, "%Y:%m:%d %H:%M:%S"
                    )
                    break 
                except ValueError:
                    continue

        # GPS
        gps_tag = next((k for k, v in TAGS.items() if v == "GPSInfo"), None)
        if gps_tag and gps_tag in exif_data:
            gps = exif_data[gps_tag]
            result["latitude"] = _gps_to_decimal(gps, 2, 1) # GPSLatitude, GPSLatitudeRef keys within GPSInfo are usually numeric.. wait PIL returns dict with numeric keys.
            # actually PIL's GPSInfo keys are constants from GPSTAGS, but _getexif returns raw dict for GPSInfo usually or we need to look it up.
            # Let's stick to the implementation from ai-pipeline.md which uses helper function.
            # But wait, ai-pipeline.md didn't show `_gps_to_decimal` implementation! It just called it.
            # I need to implement `_gps_to_decimal`.
            
            # Re-implementing correctly based on standard PIL usage
            # GPSInfo keys: 1: LatRef, 2: Lat, 3: LonRef, 4: Lon.
            result["latitude"] = _convert_gps(gps.get(2), gps.get(1))
            result["longitude"] = _convert_gps(gps.get(4), gps.get(3))

        # Camera
        make_tag = next((k for k, v in TAGS.items() if v == "Make"), None)
        model_tag = next((k for k, v in TAGS.items() if v == "Model"), None)
        if make_tag and make_tag in exif_data:
            result["camera_make"] = str(exif_data[make_tag]).strip()
        if model_tag and model_tag in exif_data:
            result["camera_model"] = str(exif_data[model_tag]).strip()

    except Exception:
        pass

    return result

def _convert_gps(coords, ref):
    if not coords or not ref:
        return None
    try:
        degrees = float(coords[0])
        minutes = float(coords[1])
        seconds = float(coords[2])
        decimal = degrees + (minutes / 60.0) + (seconds / 3600.0)
        if ref in ['S', 'W']:
            decimal = -decimal
        return decimal
    except Exception:
        return None
