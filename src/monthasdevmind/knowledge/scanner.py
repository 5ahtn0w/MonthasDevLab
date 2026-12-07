import os
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

from monthasdevmind.knowledge.models import FileMetadata


class RepositoryScanner:
    """Scansiona un repository e individua i file sorgente."""

    EXCLUDED_DIRS: ClassVar[frozenset[str]] = frozenset({
    ".git",
    ".venv",
    ".sertor",
    "__pycache__",
    "node_modules",
    })

    SUPPORTED_EXTENSIONS: ClassVar[frozenset[str]] = frozenset({
        ".py",
        ".cs",
        ".js",
        ".ts",
        ".json",
        ".md",
    })

    def __init__(self, repository_path: str):
        self.repository_path = Path(repository_path).resolve()

    def scan(self) -> list[Path]:
        """Restituisce i file supportati presenti nel repository."""

        if not self.repository_path.is_dir():
            raise ValueError(
                f"Repository non valido: {self.repository_path}"
            )

        files = []

        for root, dirs, filenames in os.walk(self.repository_path):

            # Evitiamo di attraversare le directory escluse
            dirs[:] = [
                directory
                for directory in dirs
                if directory not in self.EXCLUDED_DIRS
            ]

            for filename in filenames:
                path = Path(root) / filename

                if path.suffix.lower() in self.SUPPORTED_EXTENSIONS:
                    files.append(path)

        return sorted(files)

    def scan_with_metadata(self) -> list[FileMetadata]:
        """Restituisce i metadati dei file del repository."""

        results = []

        for path in self.scan():
            stats = path.stat()

            metadata = FileMetadata(
                absolute_path=path,
                relative_path=path.relative_to(self.repository_path),
                extension=path.suffix.lower(),
                size_bytes=stats.st_size,
                last_modified=datetime.fromtimestamp(
                    stats.st_mtime,
                    tz=UTC,
                ),
            )

            results.append(metadata)

        return results