from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class PixelVaultSettings(BaseSettings):
    # Paths
    data_dir: Path = Path.home() / ".pixelvault"
    cache_dir: Path | None = None  # defaults to data_dir / "cache"
    vectors_dir: Path | None = None  # defaults to data_dir / "vectors"
    
    # AI
    clip_model: str = "ViT-B-16-SigLIP-256"
    clip_pretrained: str = "webli"
    device: str = "auto"  # "auto", "cpu", "cuda", "mps"
    batch_size: int = 64
    
    # Indexing
    max_memory_mb: int = 2048  # memory ceiling for indexing
    thumbnail_size: int = 256
    thumbnail_quality: int = 85
    
    # Server
    host: str = "127.0.0.1"
    port: int = 8000
    
    # Search
    default_top_k: int = 50
    max_top_k: int = 200
    
    model_config = SettingsConfigDict(env_prefix="PIXELVAULT_", env_file=".env")

    def model_post_init(self, __context):
        if self.cache_dir is None:
            self.cache_dir = self.data_dir / "cache"
        if self.vectors_dir is None:
            self.vectors_dir = self.data_dir / "vectors"
