from .base import BaseConnector
from .local_folder import LocalFolderConnector
from .google_photos import GooglePhotosConnector
from pixelvault.models import SourceType

CONNECTOR_REGISTRY: dict[SourceType, type[BaseConnector]] = {
    SourceType.LOCAL: LocalFolderConnector,
    SourceType.GOOGLE_PHOTOS: GooglePhotosConnector,
}

def get_connector_class(source_type: SourceType) -> type[BaseConnector]:
    return CONNECTOR_REGISTRY.get(source_type)
