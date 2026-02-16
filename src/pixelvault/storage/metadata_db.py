import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, List
from pixelvault.config import PixelVaultSettings
from pixelvault.models import PhotoRecord, SourceConfig, IndexProgress, SourceType
from pixelvault.exceptions import MetadataDBError

class MetadataDB:
    def __init__(self, data_dir: Path):
        self.db_path = data_dir / "metadata.db"
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            return conn
        except sqlite3.Error as e:
            raise MetadataDBError(f"Failed to connect to DB: {e}")

    def _init_db(self):
        try:
            with self._get_conn() as conn:
                # Enable WAL mode for concurrency
                conn.execute("PRAGMA journal_mode=WAL;")
                
                # Photos table
                conn.execute("""
                CREATE TABLE IF NOT EXISTS photos (
                    id              TEXT PRIMARY KEY,
                    phash           TEXT NOT NULL,
                    source_type     TEXT NOT NULL,
                    source_id       TEXT NOT NULL,
                    source_photo_id TEXT NOT NULL,
                    filename        TEXT NOT NULL,
                    file_format     TEXT,
                    file_size_bytes INTEGER,
                    width           INTEGER,
                    height          INTEGER,
                    date_taken      TEXT,
                    date_indexed    TEXT NOT NULL,
                    latitude        REAL,
                    longitude       REAL,
                    location_name   TEXT,
                    camera_make     TEXT,
                    camera_model    TEXT,
                    thumbnail_path  TEXT,
                    deep_link       TEXT,
                    is_duplicate    BOOLEAN DEFAULT 0,
                    duplicate_of    TEXT,
                    UNIQUE(source_type, source_id, source_photo_id)
                );
                """)
                conn.execute("CREATE INDEX IF NOT EXISTS idx_photos_phash ON photos(phash);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_photos_source ON photos(source_type, source_id);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_photos_date ON photos(date_taken);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_photos_location ON photos(latitude, longitude);")

                # Sources table
                conn.execute("""
                CREATE TABLE IF NOT EXISTS sources (
                    id          TEXT PRIMARY KEY,
                    type        TEXT NOT NULL,
                    name        TEXT NOT NULL,
                    config      TEXT NOT NULL,
                    last_sync   TEXT,
                    sync_cursor TEXT,
                    photo_count INTEGER DEFAULT 0,
                    status      TEXT DEFAULT 'active',
                    error_msg   TEXT,
                    created_at  TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at  TEXT DEFAULT CURRENT_TIMESTAMP
                );
                """)

                # Index state table
                conn.execute("""
                CREATE TABLE IF NOT EXISTS index_state (
                    source_id       TEXT NOT NULL,
                    batch_id        TEXT NOT NULL,
                    status          TEXT NOT NULL,
                    total_photos    INTEGER,
                    indexed_count   INTEGER DEFAULT 0,
                    failed_count    INTEGER DEFAULT 0,
                    started_at      TEXT,
                    completed_at    TEXT,
                    error_msg       TEXT,
                    PRIMARY KEY (source_id, batch_id)
                );
                """)
        except sqlite3.Error as e:
            raise MetadataDBError(f"Failed to initialize DB: {e}")

    def add_photo(self, photo: PhotoRecord):
        query = """
        INSERT OR REPLACE INTO photos (
            id, phash, source_type, source_id, source_photo_id, filename,
            file_format, file_size_bytes, width, height, date_taken, date_indexed,
            latitude, longitude, camera_make, camera_model, thumbnail_path, deep_link,
            is_duplicate, duplicate_of
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            photo.id, photo.phash, photo.source_type.value, photo.source_id, photo.source_photo_id,
            photo.filename, photo.file_format, photo.file_size_bytes, photo.width, photo.height,
            photo.date_taken.isoformat() if photo.date_taken else None,
            photo.date_indexed.isoformat(),
            photo.latitude, photo.longitude, photo.camera_make, photo.camera_model,
            photo.thumbnail_path, photo.deep_link,
            photo.is_duplicate, photo.duplicate_of
        )
        try:
            with self._get_conn() as conn:
                conn.execute(query, params)
        except sqlite3.Error as e:
            raise MetadataDBError(f"Failed to add photo: {e}")

    def get_photo(self, photo_id: str) -> Optional[PhotoRecord]:
        try:
            with self._get_conn() as conn:
                row = conn.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
                if not row:
                    return None
                return self._row_to_photo(row)
        except sqlite3.Error as e:
            raise MetadataDBError(f"Failed to get photo: {e}")

    def _row_to_photo(self, row: sqlite3.Row) -> PhotoRecord:
        d = dict(row)
        # Convert DB types back to Pydantic types
        if d['date_taken']:
            d['date_taken'] = datetime.fromisoformat(d['date_taken'])
        if d['date_indexed']:
            d['date_indexed'] = datetime.fromisoformat(d['date_indexed'])
        # Handle booleans (SQLite uses 0/1)
        d['is_duplicate'] = bool(d['is_duplicate'])
        return PhotoRecord(**d)

    def add_source(self, source: SourceConfig):
        self.update_source(source)

    def update_source(self, source: SourceConfig):
        query = """
        INSERT OR REPLACE INTO sources (
            id, type, name, config, last_sync, sync_cursor, photo_count, status, error_msg, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """
        params = (
            source.id, source.type.value, source.name, json.dumps(source.config),
            source.last_sync.isoformat() if source.last_sync else None,
            source.sync_cursor, source.photo_count, source.status, source.error_msg
        )
        try:
            with self._get_conn() as conn:
                conn.execute(query, params)
        except sqlite3.Error as e:
            raise MetadataDBError(f"Failed to update source: {e}")

    def get_sources(self) -> List[SourceConfig]:
        try:
            with self._get_conn() as conn:
                rows = conn.execute("SELECT * FROM sources").fetchall()
                return [self._row_to_source(row) for row in rows]
        except sqlite3.Error as e:
            raise MetadataDBError(f"Failed to get sources: {e}")

    def _row_to_source(self, row: sqlite3.Row) -> SourceConfig:
        d = dict(row)
        d['config'] = json.loads(d['config'])
        if d['last_sync']:
            d['last_sync'] = datetime.fromisoformat(d['last_sync'])
        # Start/updated at are not in SourceConfig model for now, but in DB
        # If needed, add to model. For now, ignore extra fields or update model.
        # Actually SourceConfig model doesn't have created_at/updated_at.
        # So we just pass matching fields.
        return SourceConfig(
            id=d['id'], type=d['type'], name=d['name'], config=d['config'],
            last_sync=d['last_sync'], sync_cursor=d['sync_cursor'],
            photo_count=d['photo_count'], status=d['status'], error_msg=d['error_msg']
        )

    def delete_source(self, source_id: str):
        try:
            with self._get_conn() as conn:
                conn.execute("DELETE FROM sources WHERE id = ?", (source_id,))
        except sqlite3.Error as e:
            raise MetadataDBError(f"Failed to delete source: {e}")

    def get_photo_ids_for_source(self, source_id: str) -> List[str]:
        try:
            with self._get_conn() as conn:
                rows = conn.execute("SELECT id FROM photos WHERE source_id = ?", (source_id,)).fetchall()
                return [row['id'] for row in rows]
        except sqlite3.Error as e:
            raise MetadataDBError(f"Failed to get photo IDs: {e}")

    def delete_photos_for_source(self, source_id: str):
        try:
            with self._get_conn() as conn:
                # Delete from photos table
                conn.execute("DELETE FROM photos WHERE source_id = ?", (source_id,))
                # Also clean up index_state
                conn.execute("DELETE FROM index_state WHERE source_id = ?", (source_id,))
        except sqlite3.Error as e:
            raise MetadataDBError(f"Failed to delete photos for source: {e}")
