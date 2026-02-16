import lancedb
import pyarrow as pa
import numpy as np
from pathlib import Path
from typing import List, Optional
from datetime import datetime
from pixelvault.config import PixelVaultSettings
from pixelvault.models import SearchQuery, SearchResult, SourceType
from pixelvault.exceptions import VectorStoreError

class VectorStore:
    def __init__(self, data_dir: Path):
        self.vectors_dir = data_dir / "vectors"
        self._init_db()

    def _init_db(self):
        try:
            self.db = lancedb.connect(self.vectors_dir)
            
            # Define schema
            self.schema = pa.schema([
                pa.field("photo_id", pa.string()),
                pa.field("vector", pa.list_(pa.float32(), 768)),
                pa.field("source_type", pa.string()),
                pa.field("date_taken", pa.string()),  # ISO string or null
            ])
            
            # Open or create table
            # Open or create table
            try:
                self.table = self.db.open_table("embeddings")
            except Exception:
                self.table = self.db.create_table("embeddings", schema=self.schema)
                
        except Exception as e:
            raise VectorStoreError(f"Failed to initialize VectorStore: {e}")

    def add_vectors(self, vectors: List[dict]):
        """
        Add vectors to the store.
        vectors: list of dicts with keys: photo_id, vector, source_type, date_taken
        """
        if not vectors:
            return
            
        try:
            self.table.add(vectors)
            
            # Create index if not exists (simple check, maybe refine later)
            # For Phase 1 MVP with small data, brute force is fine.
            # Building index takes time, maybe do it periodically or manually.
        except Exception as e:
            raise VectorStoreError(f"Failed to add vectors: {e}")

    def search(self, query_vector: np.ndarray, filters: SearchQuery, top_k: int = 50) -> List[SearchResult]:
        try:
            # LanceDB search
            qs = self.table.search(query_vector).limit(top_k)
            
            # Apply filters
            where_clauses = []
            if filters.source_types:
                sources = [f"'{st.value}'" for st in filters.source_types]
                where_clauses.append(f"source_type IN ({', '.join(sources)})")
            
            if filters.date_after:
                where_clauses.append(f"date_taken >= '{filters.date_after.isoformat()}'")
            if filters.date_before:
                where_clauses.append(f"date_taken <= '{filters.date_before.isoformat()}'")
                
            if where_clauses:
                qs = qs.where(" AND ".join(where_clauses))
                
            results = qs.to_list()
            
            return [
                {"photo_id": r["photo_id"], "score": 1 - r["_distance"]}
                for r in results
            ]

        except Exception as e:
            raise VectorStoreError(f"Failed to search vectors: {e}")
            
    def delete_vectors(self, photo_ids: List[str]):
        if not photo_ids:
            return
        try:
            ids_str = ", ".join([f"'{pid}'" for pid in photo_ids])
            self.table.delete(f"photo_id IN ({ids_str})")
        except Exception as e:
            raise VectorStoreError(f"Failed to delete vectors: {e}")
