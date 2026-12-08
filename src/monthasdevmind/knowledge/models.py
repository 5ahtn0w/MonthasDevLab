from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class FileMetadata:
    """Contiene i metadati di un file."""

    absolute_path: Path
    relative_path: Path
    extension: str
    size_bytes: int
    last_modified: datetime
