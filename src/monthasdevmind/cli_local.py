"""Comandi `index` (indicizzazione vera, F012 Linux V1) e `search` (F010/F011) della CLI.

Separati da cli.py per tenere quel modulo leggibile; usano gli stessi codici di uscita
e la stessa directory di stato. Il provider semantico è opzionale: senza Ollama locale
l'indice e la ricerca sono lessicali, e la CLI lo dichiara nell'esito.
"""

from __future__ import annotations

import argparse
import os
import stat
from dataclasses import asdict
from pathlib import Path
from typing import Any

from monthasdevmind.knowledge.embeddings import EmbeddingError
from monthasdevmind.knowledge.embeddings_ollama import (
    DEFAULT_MODEL,
    DEFAULT_URL,
    OllamaEmbeddingProvider,
)
from monthasdevmind.knowledge.local_index import (
    EmbeddingsRequiredError,
    IncompleteIndexError,
    IndexReport,
    index_repository,
    search_repository,
)
from monthasdevmind.knowledge.search.errors import (
    IndexNotReadyError,
    SearchSourceChangedError,
    SemanticSearchError,
)
from monthasdevmind.knowledge.search.hybrid_errors import (
    HybridNotReadyError,
    HybridSearchError,
    HybridSourceChangedError,
)
from monthasdevmind.knowledge.store import SourceChangedError, StoreIOError

_STALE = (
    SourceChangedError,
    SearchSourceChangedError,
    HybridSourceChangedError,
    IndexNotReadyError,
    HybridNotReadyError,
)


def add_index_options(index: argparse.ArgumentParser) -> None:
    index.add_argument(
        "--state-dir", default=None, metavar="DIR", help="directory di stato"
    )
    index.add_argument(
        "--model",
        default=None,
        help=f"modello Ollama locale (predefinito {DEFAULT_MODEL}, o da configurazione)",
    )
    index.add_argument(
        "--ollama-url",
        default=None,
        help=f"indirizzo locale di Ollama (predefinito {DEFAULT_URL})",
    )
    index.add_argument(
        "--no-embeddings",
        action="store_true",
        help="indice solo lessicale, senza Ollama",
    )


def add_mcp_parser(subparsers: Any) -> None:
    from .integrations.mcp import add_parser

    add_parser(subparsers)


def add_search_parser(subparsers: Any) -> None:
    search = subparsers.add_parser(
        "search",
        help="cerca nell'indice del repository",
        description="Ricerca lessicale, semantica o ibrida sull'indice creato da `index`.",
        epilog='Esempio: monthasdevmind search "dove si validano i percorsi" --repository . --json',
    )
    search.add_argument("query", metavar="QUERY")
    search.add_argument("--repository", default=None, metavar="ROOT")
    search.add_argument(
        "--state-dir", default=None, metavar="DIR", help="directory di stato"
    )
    search.add_argument(
        "--mode", choices=("auto", "lexical", "semantic", "hybrid"), default="auto"
    )
    search.add_argument(
        "--top-k", type=int, default=None, help="risultati (predefinito 10)"
    )
    search.add_argument(
        "--model",
        default=None,
        help=f"modello Ollama usato per l'indice (predefinito {DEFAULT_MODEL})",
    )
    search.add_argument(
        "--ollama-url",
        default=None,
        help=f"indirizzo locale di Ollama (predefinito {DEFAULT_URL})",
    )
    search.add_argument("--json", action="store_true", help="output JSON")


def _provider(args: argparse.Namespace, *, required: bool):
    try:
        return OllamaEmbeddingProvider(
            model=args.model or DEFAULT_MODEL,
            url=args.ollama_url or DEFAULT_URL,
            threads=getattr(args, "ollama_threads", 0),
        )
    except EmbeddingError:
        if required:
            raise
        return None


def state_dir_exposed(state_dir: Path) -> bool:
    """Vero se la directory di stato o una cartella che la contiene è scrivibile da altri.

    Stessa regola dello store (gruppo o altri in scrittura senza sticky bit, oppure un
    proprietario che non è l'utente né root); qui serve solo a spiegare il rifiuto.
    """
    if os.name == "nt":
        return False
    for folder in (state_dir, *state_dir.parents):
        try:
            info = folder.stat()
        except OSError:
            return False
        if info.st_uid not in (0, os.geteuid()) or (
            info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX
        ):
            return True
    return False


def run_index(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    provider = None
    warning = None
    if not args.no_embeddings:
        provider = _provider(args, required=False)
        if provider is None:
            warning = "ollama_unavailable"
    try:
        report = index_repository(
            root,
            state_dir,
            provider=provider,
            lexical_only=args.no_embeddings,
            chunk_size=getattr(args, "chunk_size", 1000),
            overlap=getattr(args, "overlap", 150),
        )
    except EmbeddingsRequiredError:
        # L'indice ha vettori: senza Ollama non si degrada in silenzio (--no-embeddings per farlo).
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", "ollama_unavailable"
        ) from None
    except (OSError, ValueError) as error:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", type(error).__name__.lower()
        ) from None
    except StoreIOError:
        # lo store rifiuta per sicurezza una directory di stato raggiungibile da altri:
        # è una configurazione da correggere, non un errore interno
        if state_dir_exposed(state_dir):
            raise cli.CliError(
                cli.ExitCode.CONFIGURATION, "configuration", "state_dir_exposed"
            ) from None
        raise
    document = _index_document(root, report, warning)
    if args.json:
        cli._write_json(document)
    else:
        cli._write_text(_index_text(document))
    return cli.ExitCode.OK if report.complete else cli.ExitCode.PARTIAL


def _index_document(
    root: Path, report: IndexReport, warning: str | None
) -> dict[str, Any]:
    return {
        "command": "index",
        "schema_version": 1,
        "repository": root.name,
        "complete": report.complete,
        "indexed": report.indexed,
        "unchanged": report.unchanged,
        "removed": report.removed,
        "chunks": report.chunks,
        "embedded_chunks": report.embedded_chunks,
        "semantic": report.space is not None,
        "space": list(report.space) if report.space else None,
        "failed": [{"path": path, "kind": kind} for path, kind in report.failed],
        "graph_files": report.graph_files,
        "graph_updated": report.graph_updated,
        "graph_failed": [
            {"path": path, "kind": kind} for path, kind in report.graph_failed
        ],
        "graph_warnings": [
            {"path": path, "kind": kind} for path, kind in report.graph_warnings
        ],
        "warning": warning,
    }


def _index_text(document: dict[str, Any]) -> str:
    lines = [
        f"Repository: {document['repository']}",
        f"Indicizzati: {document['indexed']}  Invariati: {document['unchanged']}  Rimossi: {document['removed']}",
        f"Chunk: {document['chunks']}  Con vettore: {document['embedded_chunks']}",
        f"Grafo del codice: {document['graph_files']} file, {document['graph_updated']} aggiornati",
        "Ricerca: "
        + (
            "lessicale, semantica e ibrida"
            if document["semantic"]
            else "solo lessicale"
        ),
    ]
    if document["warning"] == "ollama_unavailable":
        lines.append("Avviso: Ollama locale non raggiungibile, indice solo lessicale.")
    for item in document["failed"]:
        lines.append(f"  non indicizzato: {item['path']} ({item['kind']})")
    for item in document["graph_failed"]:
        lines.append(f"  grafo senza simboli: {item['path']} ({item['kind']})")
    for item in document["graph_warnings"]:
        lines.append(f"  avviso JS/TS (euristica): {item['path']} ({item['kind']})")
    lines.append("Completo: " + ("si" if document["complete"] else "no"))
    return "\n".join(lines) + "\n"


def run_search(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    if args.top_k is None:  # chiamata diretta senza config (es. MCP): default storico
        args.top_k = 10
    if not 1 <= args.top_k <= 50:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "invalid_argument")
    provider = None
    if args.mode != "lexical":
        try:
            provider = _provider(args, required=args.mode in ("semantic", "hybrid"))
        except EmbeddingError:
            raise cli.CliError(
                cli.ExitCode.CONFIGURATION, "configuration", "ollama_unavailable"
            ) from None
    try:
        mode, hits = search_repository(
            root,
            state_dir,
            args.query,
            mode=args.mode,
            provider=provider,
            top_k=args.top_k,
        )
    except FileNotFoundError:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", "index_missing"
        ) from None
    except IncompleteIndexError:
        raise cli.CliError(
            cli.ExitCode.SOURCE_CHANGED, "source_changed", "index_incomplete"
        ) from None
    except LookupError:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", "index_not_semantic"
        ) from None
    except _STALE:
        # F008 rilegge le sorgenti: un file cambiato dopo l'ultimo `index` rende l'indice vecchio.
        raise cli.CliError(
            cli.ExitCode.SOURCE_CHANGED, "source_changed", "index_stale"
        ) from None
    except (HybridSearchError, SemanticSearchError) as error:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "search", type(error).__name__
        ) from None
    document = {
        "command": "search",
        "schema_version": 1,
        "mode": mode,
        "hits": [asdict(hit) for hit in hits],
    }
    if args.json:
        cli._write_json(document)
    else:
        out = [f"Modalità: {mode}  Risultati: {len(hits)}"]
        for hit in hits:
            where = f":{hit.start_line}-{hit.end_line}" if hit.start_line else ""
            out.append(f"{hit.rank}. {hit.path}{where}  ({hit.score:.4f})")
            snippet = " ".join(hit.excerpt.split())[:160]
            if snippet:
                out.append(f"   {snippet}")
        cli._write_text("\n".join(out) + "\n")
    return cli.ExitCode.OK


def run_mcp(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    """Server MCP stdio di F039: stdout riservato al protocollo, log su stderr."""
    from .integrations.mcp import MCPServer

    return MCPServer(root, state_dir, args.tools, args.timeout).run()
