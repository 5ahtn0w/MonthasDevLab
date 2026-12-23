"""Indice locale di un repository: indicizzazione incrementale (F012 Linux V1) e ricerca.

Collega i pezzi già esistenti: scanner e policy (F001/F004), lettura protetta e
chunking (F003/F007), archivio SQLite (F008), embedding (F009), ricerca lessicale,
semantica e ibrida (F010/F011).

Perimetro V1, utente singolo su POSIX: il processo che indicizza è lo stesso utente
che possiede la directory di stato (0700) e il database (0600, controllati da F008).
Non c'è un broker separato come nel percorso Windows di F012: l'autorizzazione è un
gettone casuale di processo, valido solo per le azioni di questa indicizzazione.

Incrementale: un file è ripubblicato solo se cambia il contenuto, la pipeline o lo
spazio di embedding; i file non più eleggibili sono cancellati dall'indice.
La prontezza per la ricerca è calcolata dall'archivio al momento della ricerca e
legata al gettone di revisione dell'archivio, che la ricerca riconvalida alla fine.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import stat
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Literal

from monthasdevmind.knowledge.chunking.code import CodeAwareChunker
from monthasdevmind.knowledge.embeddings import (
    EmbeddingError,
    EmbeddingProvider,
    EmbeddingTimeoutError,
    ProviderRegistry,
)
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    FileAccessPolicy,
    PolicyConfig,
)
from monthasdevmind.knowledge.reader import ContentReader
from monthasdevmind.knowledge.scanner import RepositoryScanner
from monthasdevmind.knowledge.search.hybrid import (
    HybridReadinessDescriptor,
    HybridSearch,
    LexicalReadinessDescriptor,
    LexicalSearch,
)
from monthasdevmind.knowledge.search.semantic import (
    ReadinessDescriptor,
    SemanticSearch,
    _F008VectorIndex,
)
from monthasdevmind.knowledge.state_store import compute_repository_identity
from monthasdevmind.knowledge.store import (
    EmbeddingSet,
    FrozenJSONObject,
    MutationAuthorization,
    Publication,
    SourceChangedError,
)
from monthasdevmind.knowledge.store._sqlite import (
    MutationAction,
    OpenMode,
    SQLiteKnowledgeStore,
)
from monthasdevmind.private_fs import open_private, private_dir

_LOG = logging.getLogger("monthasdevmind.knowledge.index")


def _log_failure(path: str, kind: str) -> None:
    """Evento strutturato (F043): percorso relativo e tipo di errore, mai il contenuto."""
    _LOG.warning(
        "index_file_failed",
        extra={
            "event": "index_file_failed",
            "component": "knowledge",
            "status": "failed",
            "fields": {"path": path, "kind": kind},
        },
    )


__all__ = [
    "EmbeddingsRequiredError",
    "IncompleteIndexError",
    "IndexReport",
    "SearchResult",
    "StaleGraphError",
    "graph_database",
    "index_repository",
    "knowledge_database",
    "load_code_graph",
    "search_repository",
]

PIPELINE_VERSION = 1
_PAGE = 100  # MAX_PAGE_ROWS di F008
type SearchMode = Literal["auto", "lexical", "semantic", "hybrid"]


@dataclass(slots=True)
class IndexReport:
    """Esito di un giro di indicizzazione: conteggi e file non pubblicati."""

    indexed: int = 0
    unchanged: int = 0
    removed: int = 0
    chunks: int = 0
    embedded_chunks: int = 0
    space: tuple[str, str, str, int, str] | None = None
    failed: list[tuple[str, str]] = field(default_factory=list)
    graph_files: int = 0
    graph_updated: int = 0
    graph_failed: list[tuple[str, str]] = field(default_factory=list)
    graph_warnings: list[tuple[str, str]] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.failed and not self.graph_failed


@dataclass(frozen=True, slots=True)
class SearchResult:
    path: str
    start_line: int | None
    end_line: int | None
    excerpt: str
    score: float
    rank: int
    mode: str


class _ProcessAuthorizer:
    """Autorizza solo le azioni di questa indicizzazione, con un gettone casuale di processo."""

    def __init__(self, database: Path) -> None:
        self.grant = MutationAuthorization(secrets.token_bytes(32))
        self._database = database

    def authorize(
        self, authorization, /, *, action, repository_id, target, policy_fingerprint
    ) -> bool:
        del repository_id, policy_fingerprint
        if authorization != self.grant:
            return False
        if action is MutationAction.CREATE:
            return target == self._database
        return action in (MutationAction.UPSERT, MutationAction.DELETE)


def knowledge_database(state_dir: Path, root: Path) -> Path:
    """Percorso del database di conoscenza di un repository, nella directory di stato."""
    identity = compute_repository_identity(root)
    return state_dir / f"{identity.removeprefix('v1:')}.knowledge.sqlite3"


def _private_dir(path: Path) -> None:
    private_dir(path)
    info = path.stat()
    if os.name != "nt" and (
        info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise PermissionError("la directory di stato deve essere privata (0700)")


def _pipeline_fingerprint(chunk_size: int, overlap: int, space: tuple | None) -> str:
    manifest = {
        "schema_version": PIPELINE_VERSION,
        "chunker": "code-aware",
        "chunk_size": chunk_size,
        "overlap": overlap,
        "space": list(space) if space else None,
    }
    return sha256(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


# F008 rilegge ogni sorgente prima di restituirne i chunk e rifiuta un file cambiato o
# sparito (SourceChangedError): per sapere quali file erano nell'indice serve quindi un
# registro proprio dei percorsi pubblicati, accanto al database e con gli stessi permessi.
def _paths_file(database: Path) -> Path:
    return database.with_name(database.name.removesuffix(".sqlite3") + ".paths.json")


class EmbeddingsRequiredError(RuntimeError):
    """L'indice ha vettori ma il provider manca: senza consenso esplicito non si degradano."""


class StaleGraphError(RuntimeError):
    """Il grafo del codice non corrisponde ai file attuali: rilanciare `index`."""


class IncompleteIndexError(RuntimeError):
    """L'ultimo giro di indicizzazione non è arrivato in fondo: va rilanciato."""


def _load_paths(database: Path) -> dict:
    try:
        data = json.loads(_paths_file(database).read_text("utf-8"))
    except FileNotFoundError:
        return {"paths": {}, "space": None, "complete": True}
    paths = data.get("paths") if isinstance(data, dict) else None
    if not isinstance(paths, dict) or not all(
        isinstance(k, str) and isinstance(v, list) and len(v) == 2
        for k, v in paths.items()
    ):
        raise ValueError("registro dei percorsi indicizzati non valido")
    return data


def _save_paths(
    database: Path, paths: dict[str, list[int]], space, *, complete: bool
) -> None:
    target = _paths_file(database)
    temporary = target.with_name(target.name + ".tmp")
    descriptor = open_private(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(
            {
                "version": 1,
                "complete": complete,
                "space": list(space) if space else None,
                "paths": paths,
            },
            handle,
            sort_keys=True,
        )
    os.replace(temporary, target)


def index_repository(
    root: Path,
    state_dir: Path,
    *,
    provider: EmbeddingProvider | None = None,
    chunk_size: int = 1000,
    overlap: int = 150,
    on_file: Callable[[str, str], None] | None = None,
    lexical_only: bool = False,
) -> IndexReport:
    """Indicizza (o aggiorna) il repository.

    Senza provider l'indice è lessicale. Se l'indice ha già vettori e il provider manca,
    il giro è rifiutato (EmbeddingsRequiredError) salvo ``lexical_only=True``: un Ollama
    spento non deve cancellare in silenzio la parte semantica.
    """
    root = root.resolve(strict=True)
    state_dir = state_dir.resolve()
    _private_dir(state_dir)
    policy = FileAccessPolicy(PolicyConfig(root=root))
    database = knowledge_database(state_dir, root)
    authorizer = _ProcessAuthorizer(database)
    space = provider.space.identity if provider else None
    fingerprint = _pipeline_fingerprint(chunk_size, overlap, space)
    chunker = CodeAwareChunker(chunk_size, overlap)
    report = IndexReport(space=space)
    if database.exists():
        store = SQLiteKnowledgeStore.open(
            database, policy, mode=OpenMode.READ_WRITE_EXISTING, authorizer=authorizer
        )
    else:
        store = SQLiteKnowledgeStore.create(
            database, policy, authorizer=authorizer, authorization=authorizer.grant
        )
    claim = _load_paths(database)
    if provider is None and claim.get("space") and not lexical_only:
        store.close()
        raise EmbeddingsRequiredError(
            "indice semantico: serve il provider o lexical_only"
        )
    registry = claim["paths"]  # percorso -> [chunk, chunk con vettore]
    with closing(store):
        scanner = RepositoryScanner(repository_path=str(root), policy=policy)
        # scan_with_metadata applica anche il limite di dimensione (scan() no, Q4 di F001).
        eligible = sorted(
            item.relative_path.as_posix() for item in scanner.scan_with_metadata()
        )
        # Il registro si scrive PRIMA di pubblicare: un giro interrotto lascia «complete: false»
        # e tutti i percorsi che il DB potrebbe contenere, così il giro dopo li ritrova.
        for name in eligible:
            registry.setdefault(name, [0, 0])
        _save_paths(database, registry, space, complete=False)
        # Grafo del codice (F013-F015): passata propria, prima degli embedding, con freschezza
        # da hash del contenuto + versione degli estrattori. Così un indice M1 già esistente
        # ottiene il grafo anche se nessun file è cambiato, e senza aspettare Ollama.
        _update_graph(root, policy, eligible, database, report)
        for name in eligible:
            relative = Path(name)
            try:
                try:
                    existing = store.get_document(relative)
                except SourceChangedError:
                    existing = (
                        None  # contenuto cambiato dall'ultimo giro: si ripubblica
                    )
                expected = store.observe(relative)
                source = store.admit_source(relative)
                if (
                    existing is not None
                    and existing.content_hash == source.content_hash
                    and existing.pipeline_fingerprint == fingerprint
                ):
                    report.unchanged += 1
                    registry[name] = [
                        existing.chunk_count,
                        existing.chunk_count if provider else 0,
                    ]
                    if on_file:
                        on_file(name, "unchanged")
                    continue
                result = chunker.chunk_text(source.text, name)
                embeddings = None
                if provider is not None and result.chunks:
                    embeddings = EmbeddingSet(
                        provider.space, _embed_all(provider, result.chunks)
                    )
                publication = Publication(
                    source, fingerprint, result, FrozenJSONObject({}), embeddings
                )
                store.upsert_document(
                    publication, expected=expected, authorization=authorizer.grant
                )
                registry[name] = [
                    len(result.chunks),
                    len(result.chunks) if embeddings else 0,
                ]
                report.indexed += 1
                if on_file:
                    on_file(name, "indexed")
            except (EmbeddingError, Exception) as error:  # noqa: BLE001 - un file non blocca il giro
                report.failed.append((name, type(error).__name__))
                _log_failure(name, type(error).__name__)
                # Un file non ripubblicato non deve restare nell'indice con il contenuto vecchio.
                _forget(store, name, registry, authorizer.grant)
                if on_file:
                    on_file(name, "failed")
        consistent = True
        for name in sorted(set(registry) - set(eligible)):
            outcome = _forget(store, name, registry, authorizer.grant)
            if outcome is None:
                consistent = False
                report.failed.append((name, "delete_failed"))
                _log_failure(name, "delete_failed")
            elif outcome:
                report.removed += 1
    _save_paths(database, registry, space, complete=consistent)
    report.chunks = sum(counts[0] for counts in registry.values())
    report.embedded_chunks = sum(counts[1] for counts in registry.values())
    return report


def _graph_path(database: Path) -> Path:
    return database.with_name(database.name.replace(".knowledge.", ".graph."))


def graph_database(state_dir: Path, root: Path) -> Path:
    """Database dei fatti del grafo del codice, accanto all'indice di conoscenza."""
    return _graph_path(knowledge_database(state_dir, root))


def _update_graph(
    root: Path, policy, eligible: list[str], database: Path, report
) -> None:
    from monthasdevmind.intelligence.dependencies import collect_facts
    from monthasdevmind.intelligence.graph import GraphStore
    from monthasdevmind.intelligence.symbols import extract_symbols, extractor_for

    store = GraphStore(_graph_path(database))
    reader = ContentReader(policy)
    keep: list[str] = []
    updates = {}
    for name in eligible:
        if extractor_for(name) is None:
            continue
        try:
            text = reader.read(root / name)
        except (OSError, UnicodeDecodeError, AccessDeniedError) as error:
            report.graph_failed.append((name, type(error).__name__))
            continue
        keep.append(name)
        digest = sha256(text.encode("utf-8")).hexdigest()
        if not store.fresh(name, digest):
            updates[name] = (
                digest,
                extract_symbols(text, name).symbols,
                collect_facts(text, name),
            )
    store.apply(updates, keep)
    # Un file con errore di sintassi resta nel grafo (il modulo esiste) ma senza simboli né
    # archi: lo si dichiara a ogni giro, non solo quando cambia.
    report.graph_failed.extend((path, "syntax_error") for path in store.broken())
    # JS/TS senza simboli (graffe sbilanciate): dubbio dell'euristica, avviso e non file
    # fallito, così l'indice resta completo; ricavato dallo stato, quindi a ogni giro.
    from monthasdevmind.intelligence.javascript import js_language

    report.graph_warnings.extend(
        (path, "unbalanced_braces") for path in store.symbolless() if js_language(path)
    )
    report.graph_files = len(keep)
    report.graph_updated = len(updates)


def load_code_graph(root: Path, state_dir: Path):
    """Grafo del codice dell'ultimo `index`, verificato contro i file Python di adesso.

    FileNotFoundError se manca; StaleGraphError se un file è cambiato, comparso o sparito
    (un grafo vecchio darebbe un impatto sbagliato presentato come vero).
    """
    from monthasdevmind.intelligence.graph import GraphStore
    from monthasdevmind.intelligence.symbols import extractor_for

    root = root.resolve(strict=True)
    path = graph_database(state_dir.resolve(), root)
    if not path.exists():
        raise FileNotFoundError("grafo assente: eseguire prima l'indicizzazione")
    store = GraphStore(path, read_only=True)
    stored = store.file_hashes()
    policy = FileAccessPolicy(PolicyConfig(root=root))
    scanner = RepositoryScanner(repository_path=str(root), policy=policy)
    reader = ContentReader(policy)
    current: dict[str, str] = {}
    for item in scanner.scan_with_metadata():
        name = item.relative_path.as_posix()
        if extractor_for(name) is None:
            continue
        try:
            current[name] = sha256(reader.read(root / name).encode("utf-8")).hexdigest()
        except (OSError, UnicodeDecodeError, AccessDeniedError):
            continue
    if current != stored or store.outdated():
        raise StaleGraphError("grafo del codice non aggiornato")
    return store.load()


def _embed_all(provider: EmbeddingProvider, chunks) -> tuple:
    """Vettori di tutti i chunk, a blocchi entro i limiti del contratto F009 (256 testi, 2 MiB)."""
    block = max(1, min(256, 262_144 // provider.space.dimension))
    texts = [item.chunk.content for item in chunks]
    vectors: list = []
    for start in range(0, len(texts), block):
        vectors.extend(_embed_block(provider, tuple(texts[start : start + block])))
    return tuple(vectors)


def _embed_block(provider: EmbeddingProvider, texts: tuple[str, ...]) -> list:
    """Un blocco andato in timeout (tetto F009: 30 s a lotto) si divide a metà, fino a un testo."""
    try:
        return list(provider.embed_texts(texts))
    except EmbeddingTimeoutError:
        if len(texts) == 1:
            raise
        half = len(texts) // 2
        return _embed_block(provider, texts[:half]) + _embed_block(
            provider, texts[half:]
        )


def _forget(
    store: SQLiteKnowledgeStore, name: str, registry: dict, grant
) -> bool | None:
    """Toglie un percorso dall'indice e dal registro: True tolto, False non c'era, None errore."""
    relative = Path(name)
    try:
        removed = store.delete_document(
            relative, expected=store.observe(relative), authorization=grant
        )
    except Exception:  # noqa: BLE001 - il chiamante registra l'errore e lascia il percorso
        return None
    registry.pop(name, None)
    return bool(removed)


def _database_of(root: Path, state_dir: Path) -> Path:
    return knowledge_database(state_dir.resolve(), root.resolve(strict=True))


def _open_read(root: Path, state_dir: Path) -> tuple[SQLiteKnowledgeStore, Path]:
    root = root.resolve(strict=True)
    database = knowledge_database(state_dir.resolve(), root)
    if not database.exists():
        raise FileNotFoundError("indice assente: eseguire prima l'indicizzazione")
    policy = FileAccessPolicy(PolicyConfig(root=root))
    store = SQLiteKnowledgeStore.open(
        database,
        policy,
        mode=OpenMode.READ_ONLY,
        authorizer=_ProcessAuthorizer(database),
    )
    return store, root


def search_repository(
    root: Path,
    state_dir: Path,
    query: str,
    *,
    mode: SearchMode = "auto",
    provider: EmbeddingProvider | None = None,
    top_k: int = 10,
) -> tuple[str, list[SearchResult]]:
    """Cerca nell'indice. «auto» = ibrida se ogni chunk ha un vettore del provider, altrimenti lessicale."""
    store, _ = _open_read(root, state_dir)
    with closing(store):
        token = store.observe_store()
        claim = _load_paths(_database_of(root, state_dir))
        if not claim.get("complete", True):
            raise IncompleteIndexError("ultimo giro di indicizzazione interrotto")
        total = sum(counts[0] for counts in claim["paths"].values())
        same_space = provider is not None and claim.get("space") == list(
            provider.space.identity
        )
        embedded = (
            sum(counts[1] for counts in claim["paths"].values()) if same_space else 0
        )
        if mode == "auto":
            mode = "hybrid" if provider and total and embedded == total else "lexical"
        if mode in ("semantic", "hybrid") and (provider is None or embedded != total):
            raise LookupError(
                "indice senza vettori completi per questo modello: reindicizzare con il provider"
            )
        lexical = LexicalReadinessDescriptor(store_token=token, expected_chunks=total)
        if mode == "lexical":
            hits = LexicalSearch(store=store, readiness=lexical).search(
                query, top_k=top_k
            )
            return mode, [_result(hit, float(hit.lexical_score), mode) for hit in hits]
        registry = ProviderRegistry()
        registry.register(provider)
        semantic = ReadinessDescriptor(
            store_token=token, space=provider.space, expected_chunks=total
        )
        if mode == "semantic":
            index = _F008VectorIndex(store)
            hits = SemanticSearch(
                index=index, providers=registry, readiness=semantic
            ).search(query, space=provider.space, top_k=top_k)
            return mode, [_result(hit, hit.score, mode) for hit in hits]
        ready = HybridReadinessDescriptor(lexical=lexical, semantic=semantic)
        hits = HybridSearch(store=store, providers=registry, readiness=ready).search(
            query, space=provider.space, top_k=top_k
        )
        return mode, [
            _result(hit, hit.combined_numerator / hit.combined_denominator, mode)
            for hit in hits
        ]


def _result(hit, score: float, mode: str) -> SearchResult:
    meta = hit.metadata
    return SearchResult(
        path=Path(hit.source_file).as_posix(),
        start_line=getattr(meta, "start_line", None),
        end_line=getattr(meta, "end_line", None),
        excerpt=hit.excerpt,
        score=score,
        rank=hit.rank,
        mode=mode,
    )
