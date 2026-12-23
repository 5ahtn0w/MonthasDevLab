import os
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

from monthasdevmind.knowledge.models import FileMetadata
from monthasdevmind.knowledge.policy import (
    ConfigurationError,
    FileAccessPolicy,
    PolicyConfig,
    PolicyDecision,
    ReasonCode,
)


class RepositoryScanner:
    """Scansiona un repository e individua i file sorgente."""

    EXCLUDED_DIRS: ClassVar[frozenset[str]] = frozenset(
        {
            ".git",
            ".venv",
            ".sertor",
            "__pycache__",
            "node_modules",
        }
    )

    SUPPORTED_EXTENSIONS: ClassVar[frozenset[str]] = frozenset(
        {
            ".py",
            ".cs",
            ".js",
            ".mjs",
            ".cjs",
            ".jsx",
            ".ts",
            ".tsx",
            ".mts",
            ".cts",
            ".json",
            ".md",
        }
    )

    def __init__(
        self,
        repository_path: str,
        policy: FileAccessPolicy | None = None,
    ):
        self.repository_path = Path(repository_path).resolve()
        if policy is not None and policy.config.root.resolve() != self.repository_path:
            raise ConfigurationError(
                "La root della policy non coincide con il repository"
            )
        self._policy = policy
        self._denials: list[tuple[Path, PolicyDecision]] = []

    @property
    def denials(self) -> tuple[tuple[Path, PolicyDecision], ...]:
        """Elementi negati dall'ultima scansione, ordinati per percorso."""
        return tuple(sorted(self._denials, key=lambda item: str(item[0])))

    def _active_policy(self) -> FileAccessPolicy:
        # Senza policy esplicita si applica quella predefinita (Q2).
        if self._policy is None:
            self._policy = FileAccessPolicy(PolicyConfig(root=self.repository_path))
        return self._policy

    def scan(self) -> list[Path]:
        """Restituisce i file supportati e consentiti dalla policy.

        Filtra solo a livello di percorso (confinamento, esclusioni, symlink,
        tipo di file): la dimensione NON e' controllata qui, quindi un file
        troppo grande puo' comparire in ``scan()`` ma non in
        ``scan_with_metadata()`` (Q4).

        I file e le directory negati (symlink esterni o rotti, file sensibili,
        directory illeggibili, ecc.) non interrompono la scansione: vengono
        omessi e registrati in ``denials``.
        """

        if not self.repository_path.is_dir():
            raise ValueError(f"Repository non valido: {self.repository_path}")

        policy = self._active_policy()
        self._denials = []
        files = []

        def record_walk_error(error: OSError) -> None:
            # Solo il tipo dell'errore: il messaggio puo' contenere percorsi.
            code = (
                ReasonCode.PERMISSION_DENIED
                if isinstance(error, PermissionError)
                else ReasonCode.IO_ERROR
            )
            location = Path(error.filename) if error.filename else self.repository_path
            self._denials.append(
                (location, PolicyDecision(False, code, type(error).__name__))
            )

        for root, dirs, filenames in os.walk(
            self.repository_path, onerror=record_walk_error
        ):
            # Evitiamo di attraversare le directory escluse o negate
            allowed_dirs = []
            for directory in dirs:
                if directory in self.EXCLUDED_DIRS:
                    continue
                decision = policy.evaluate_directory(Path(root) / directory)
                if decision.allowed:
                    allowed_dirs.append(directory)
                else:
                    self._denials.append((Path(root) / directory, decision))
            dirs[:] = allowed_dirs

            for filename in filenames:
                path = Path(root) / filename

                if path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
                    continue

                decision = policy.evaluate_path(path)
                if decision.allowed:
                    files.append(path)
                else:
                    self._denials.append((path, decision))

        return sorted(files)

    def scan_with_metadata(self) -> list[FileMetadata]:
        """Restituisce i metadati dei file consentiti, entro il limite di size.

        Applica ``scan()`` e in piu' i controlli sui metadati (dimensione ed
        estensioni binarie): e' il sottoinsieme di ``scan()`` adatto alla
        lettura. I file scartati o con errori di ``stat`` sono registrati in
        ``denials``.
        """

        results = []
        paths = self.scan()
        policy = self._active_policy()

        for path in paths:
            try:
                stats = path.stat()
            except OSError as exc:
                decision = PolicyDecision(
                    False, ReasonCode.IO_ERROR, type(exc).__name__
                )
                self._denials.append((path, decision))
                continue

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

            decision = policy.evaluate_metadata(metadata)
            if not decision.allowed:
                self._denials.append((path, decision))
                continue

            results.append(metadata)

        return results
