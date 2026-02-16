import asyncio
import click
import logging
from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.logging import RichHandler

from pixelvault.config import PixelVaultSettings
from pixelvault.storage.metadata_db import MetadataDB
from pixelvault.storage.vector_store import VectorStore
from pixelvault.storage.cache import ThumbnailCache
from pixelvault.ai.clip_encoder import CLIPEncoder
from pixelvault.indexer.pipeline import IndexingPipeline
from pixelvault.search.engine import SearchEngine
from pixelvault.models import SourceConfig, SourceType, IndexProgress

# Setup logging
logging.basicConfig(
    level="INFO",
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True, markup=True)]
)
logger = logging.getLogger("pixelvault")
console = Console()

class Application:
    def __init__(self):
        self.settings = PixelVaultSettings()
        
        # Ensure directories exist
        if not self.settings.data_dir.exists():
            self.settings.data_dir.mkdir(parents=True)
            
        self.db = MetadataDB(self.settings.data_dir)
        self.vector_store = VectorStore(self.settings.data_dir)
        self.cache = ThumbnailCache(self.settings)
        
        # Lazy load CLIP
        self._encoder = None

    @property
    def encoder(self):
        if not self._encoder:
            console.print("[bold yellow]Loading CLIP model...[/bold yellow]")
            self._encoder = CLIPEncoder(
                self.settings.clip_model,
                self.settings.clip_pretrained,
                self.settings.device
            )
            console.print("[bold green]Model loaded.[/bold green]")
        return self._encoder

    def get_indexer(self):
        return IndexingPipeline(
            self.settings, self.db, self.vector_store, self.cache, self.encoder
        )

    def get_search_engine(self):
        return SearchEngine(
            self.settings, self.db, self.vector_store, self.encoder
        )

app_ctx = Application()

@click.group()
def cli():
    """PixelVault: AI-powered Photo Search."""
    pass

@cli.command()
@click.argument("path", type=click.Path(exists=True, file_okay=False))
def index(path):
    """Index a local folder of photos."""
    
    async def _run():
        pipeline = app_ctx.get_indexer()
        
        # Create or get source config
        abs_path = str(Path(path).absolute())
        source = SourceConfig(
            type=SourceType.LOCAL,
            name=f"Local: {Path(path).name}",
            config={"path": abs_path}
        )
        
        # Check if source exists in DB (by path) to update config?
        # For simplicity, just add/update by ID if we persisted it. 
        # But here we generate new UUID.
        # Ideally we should deduplicate sources by config.
        # Skipping for MVP.
        
        app_ctx.db.add_source(source)
        
        console.print(f"[bold]Indexing {abs_path}...[/bold]")
        
        def on_progress(p: IndexProgress):
            console.print(f"Indexed: {p.indexed_count} | Failed: {p.failed_count} | Current: {p.current_file}")
            
        await pipeline.index_source(source, progress_callback=on_progress)
        console.print("[bold green]Indexing complete![/bold green]")

    asyncio.run(_run())

@cli.command()
@click.argument("query")
@click.option("--limit", "-n", default=10, help="Max results")
def search(query, limit):
    """Search for photos using natural language."""
    
    async def _run():
        engine = app_ctx.get_search_engine()
        results = await engine.search(query, limit=limit)
        
        if not results:
            console.print("[yellow]No results found.[/yellow]")
            return
            
        table = Table(title=f"Search Results: '{query}'")
        table.add_column("Score", justify="right", style="cyan", no_wrap=True)
        table.add_column("Date", style="magenta")
        table.add_column("File", style="green")
        table.add_column("Path", style="dim")
        
        for r in results:
            date_str = r.date_taken.strftime("%Y-%m-%d") if r.date_taken else "?"
            table.add_row(
                f"{r.score:.4f}",
                date_str,
                r.filename,
                r.deep_link or ""
            )
            
        console.print(table)

    asyncio.run(_run())

if __name__ == "__main__":
    cli()
