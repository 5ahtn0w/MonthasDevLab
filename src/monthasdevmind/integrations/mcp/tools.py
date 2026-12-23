"""Contratto di sola lettura, versione 1. La radice è decisa dal processo padre."""

from dataclasses import asdict
from pathlib import Path
from typing import Any

from ...cli_local import _STALE
from ...intelligence.impact import ImpactAnalyzer, ImpactError
from ...intelligence.symbols import extract_symbols
from ...knowledge.changes import normalize_relative_path
from ...knowledge.embeddings import EmbeddingError
from ...knowledge.embeddings_ollama import OllamaEmbeddingProvider
from ...knowledge.local_index import (
    StaleGraphError,
    _load_paths,
    _paths_file,
    graph_database,
    knowledge_database,
    load_code_graph,
    search_repository,
)
from ...knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    FileAccessPolicy,
    PolicyConfig,
)
from ...knowledge.reader import ContentReader
from ...knowledge.search.errors import SemanticSearchError
from ...knowledge.search.hybrid_errors import HybridSearchError

MODES = ("auto", "lexical", "semantic", "hybrid")
NAMES = (
    "search",
    "index_status",
    "repository_status",
    "symbols",
    "impact",
    "list_recommendations",
)
Json = dict[str, Any]


def schema(properties: Json, required: list[str]) -> Json:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


OUTPUT = schema(
    {
        "schema_version": {"type": "integer", "const": 1},
        "content": {"type": "object"},
        "evidence": {"type": "array", "items": {"type": "object"}},
        "diagnostics": {"type": "array", "items": {"type": "string"}},
        "correlation_id": {"type": "string"},
    },
    ["schema_version", "content", "evidence", "diagnostics", "correlation_id"],
)


def describe(name: str) -> Json:
    """Specifica serializzabile per tools/list."""
    text = {"type": "string", "minLength": 1, "maxLength": 4096}
    description = "Presenza dell'indice e copertura dei vettori"
    fields: Json = {}
    required = []
    if name == "search":
        description = "Cerca nell'indice locale"
        fields = {
            "query": text,
            "mode": {"type": "string", "enum": list(MODES), "default": "auto"},
            "top_k": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
        }
        required = ["query"]
    elif name == "symbols":
        description = "Estrae i simboli di un file relativo alla repository"
        fields = {"file": text}
        required = ["file"]
    elif name == "impact":
        description = "Analizza l'impatto di un simbolo o file indicizzato"
        fields = {
            "target": text,
            "max_depth": {"type": "integer", "minimum": 1, "maximum": 32, "default": 3},
            "max_nodes": {
                "type": "integer",
                "minimum": 1,
                "maximum": 10000,
                "default": 500,
            },
        }
        required = ["target"]
    elif name == "list_recommendations":
        description = "Raccomandazioni ordinate con punteggio e prove"
        fields = {
            "top_k": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10}
        }
    return {
        "name": name,
        "description": description,
        "inputSchema": schema(fields, required),
        "outputSchema": OUTPUT,
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
        },
    }


def valid(name: str, args: Json) -> bool:
    spec = describe(name)["inputSchema"]
    fields = spec["properties"]
    if args.keys() - fields.keys() or not args.keys() >= set(spec["required"]):
        return False
    for key, value in args.items():
        rule = fields[key]
        if rule["type"] == "integer":
            if (
                type(value) is not int
                or not rule["minimum"] <= value <= rule["maximum"]
            ):
                return False
        elif (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > rule.get("maxLength", 4096)
            or ("enum" in rule and value not in rule["enum"])
        ):
            return False
    return True


def _symbols(root: Path, file: str) -> Json:
    try:
        rel = normalize_relative_path(file)
    except ValueError:
        return {"error": "path_outside_root"}
    try:
        text = ContentReader(FileAccessPolicy(PolicyConfig(root=root))).read(root / rel)
    except AccessDeniedError:
        return {"error": "access_denied"}
    except ConfigurationError:
        return {"error": "configuration_error"}
    except (OSError, UnicodeDecodeError):
        return {"error": "file_unreadable"}
    result = extract_symbols(text, rel)
    data: Json = {
        "content": {
            "file": rel,
            "language": result.language,
            "status": str(result.status),
            "symbols": [x.to_json() for x in result.symbols],
        }
    }
    if not result.complete:
        data["error"] = (
            result.diagnostic.code if result.diagnostic else str(result.status)
        )
    return data


def _impact(root: Path, state: Path, args: Json) -> Json:
    if graph_database(state, root).is_symlink():
        return {"error": "index_invalid"}

    def search(name: str):
        return search_repository(root, state, name, mode="lexical", top_k=20)[1]

    try:
        graph = load_code_graph(root, state)
        report = (
            ImpactAnalyzer(graph, search=search)
            .analyze(
                [args["target"]],
                max_depth=args.get("max_depth", 3),
                max_nodes=args.get("max_nodes", 500),
            )
            .to_json()
        )
    except FileNotFoundError:
        return {"error": "index_missing"}
    except StaleGraphError:
        return {"error": "graph_stale"}
    except ImpactError as exc:
        return {"error": exc.code, "content": {"candidates": list(exc.candidates)}}
    return {
        "content": report,
        "diagnostics": report["unavailable"]
        + (["truncated"] if report["truncated"] else []),
    }


def execute(root: Path, state: Path, name: str, args: Json) -> Json:
    """Usa il motore esistente senza consentire al client di scegliere radice o URL."""
    if name == "symbols":
        return _symbols(root, args["file"])
    db = knowledge_database(state, root)
    if db.is_symlink() or _paths_file(db).is_symlink():
        return {"error": "index_invalid"}
    if name == "impact":
        return _impact(root, state, args)
    if not db.is_file():
        return (
            {"error": "index_missing"}
            if name in ("search", "list_recommendations")
            else {"content": {"indexed": False}, "diagnostics": ["index_missing"]}
        )
    if not _paths_file(db).is_file():
        return {"error": "index_stale"}
    try:
        if name == "list_recommendations":
            from .recommendations import ranked_recommendations

            return ranked_recommendations(root, state, args.get("top_k", 10))
        paths = _load_paths(db)["paths"]
        chunks = sum(v[0] for v in paths.values())
        vectors = sum(v[1] for v in paths.values())
        if name != "search":
            return {
                "content": {
                    "indexed": True,
                    "files": len(paths),
                    "chunks": chunks,
                    "vectors": vectors,
                },
                "diagnostics": ["freshness_unchecked"],
            }
        mode = args.get("mode", "auto")
        provider = None
        notes = []
        if mode != "lexical" and vectors == chunks and chunks:
            try:
                provider = OllamaEmbeddingProvider()
            except EmbeddingError:
                if mode != "auto":
                    return {"error": "ollama_unavailable"}
                notes.append("ollama_unavailable")
        used, hits = search_repository(
            root,
            state,
            args["query"],
            mode=mode,
            top_k=args.get("top_k", 10),
            provider=provider,
        )
        if mode == "auto" and used == "lexical":
            notes.append("auto_lexical")
        return {
            "content": {"mode": used, "count": len(hits)},
            "evidence": [asdict(h) for h in hits],
            "diagnostics": notes,
        }
    except FileNotFoundError:
        return {"error": "index_missing"}
    except _STALE:
        return {"error": "index_stale"}
    except LookupError:
        return {"error": "index_not_semantic"}
    except (HybridSearchError, SemanticSearchError, EmbeddingError) as exc:
        return {"error": type(exc).__name__}
