import re
from datetime import datetime
from typing import Optional, List
from pixelvault.models import SearchQuery, SourceType

class FilterExtractor:
    """Extracts structured filters from natural language queries."""

    # Simple regex for year: 4 digits starting with 19 or 20
    YEAR_PATTERN = re.compile(r'\b(19|20)\d{2}\b')

    def extract(self, raw_query: str) -> SearchQuery:
        """Parse raw query into structured SearchQuery."""
        clean_query = raw_query
        date_after = None
        date_before = None
        source_types = None
        
        # 1. Date Extraction (Year only for now)
        # "photos from 2023" -> date range 2023-01-01 to 2023-12-31
        year_match = self.YEAR_PATTERN.search(raw_query)
        if year_match:
            year = int(year_match.group(0))
            date_after = datetime(year, 1, 1)
            date_before = datetime(year, 12, 31, 23, 59, 59)
            
            # Remove year from query to avoid matching it visually (optional)
            # clean_query = self.YEAR_PATTERN.sub("", clean_query).strip()
            # actually, keeping it might help CLIP if it's "2023 party"
            # But usually we want to filter by date metadata, not semantic match to number.
            # Let's remove it for now.
            clean_query = self.YEAR_PATTERN.sub("", clean_query).strip()
            
        # 2. Source Extraction (Simple keyword check)
        # "google photos from 2023"
        lower_q = clean_query.lower()
        if "google" in lower_q:
            source_types = [SourceType.GOOGLE_PHOTOS]
            clean_query = re.sub(r'\bgoogle(\s+photos)?\b', '', clean_query, flags=re.IGNORECASE).strip()
        elif "apple" in lower_q:
            source_types = [SourceType.APPLE_PHOTOS]
            clean_query = re.sub(r'\bapple(\s+photos)?\b', '', clean_query, flags=re.IGNORECASE).strip()
            
        # Cleanup extra spaces
        clean_query = re.sub(r'\s+', ' ', clean_query).strip()
        
        return SearchQuery(
            raw_query=raw_query,
            clean_query=clean_query,
            date_after=date_after,
            date_before=date_before,
            source_types=source_types
        )
