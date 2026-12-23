"""F009: provider di embedding semantici locali tramite un server Ollama in loopback.

Solo libreria standard. Il server deve essere locale (127.0.0.1, ::1 o localhost): un
indirizzo remoto è rifiutato, perché il testo dei file del repository uscirebbe dalla
macchina (principio «funzionamento locale per default»). L'identità dello spazio include
il digest del modello: se il modello cambia, lo spazio cambia e l'indice va ricostruito,
invece di mescolare vettori di modelli diversi.
"""

import json
import math
import re
import urllib.error
import urllib.request
from typing import Any, final
from urllib.parse import urlsplit

from monthasdevmind.knowledge.embedding_contract import (
    EmbeddingConfigurationError,
    EmbeddingSpace,
    _raise_embedding_error,
)
from monthasdevmind.knowledge.embeddings import (
    EmbeddingProvider,
    EmbeddingProviderError,
    EmbeddingTimeoutError,
    EmbeddingUnavailableError,
    _BatchResult,
)

__all__ = ["DEFAULT_MODEL", "DEFAULT_URL", "OllamaEmbeddingProvider"]

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "nomic-embed-text"
_LOCAL_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
_MAX_RESPONSE_BYTES = 64 * 1024**2
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")


def _identifier(value: str) -> str:
    text = re.sub(r"[^a-z0-9._-]", "-", value.lower()).strip("-.")
    return (text or "model")[:64]


def _local_url(url: str) -> str:
    if type(url) is not str:
        _raise_embedding_error(EmbeddingConfigurationError("invalid ollama url"))
    parts = urlsplit(url)
    if (
        parts.scheme != "http"
        or parts.hostname not in _LOCAL_HOSTS
        or parts.path not in ("", "/")
    ):
        _raise_embedding_error(
            EmbeddingConfigurationError("ollama url must be a local http endpoint")
        )
    return url.rstrip("/")


def _post(url: str, payload: dict[str, Any], timeout: float) -> Any:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(_MAX_RESPONSE_BYTES + 1)
    except TimeoutError:
        _raise_embedding_error(EmbeddingTimeoutError("ollama request timed out"))
    except urllib.error.HTTPError:
        _raise_embedding_error(EmbeddingProviderError("ollama rejected the request"))
    except (urllib.error.URLError, OSError):
        _raise_embedding_error(EmbeddingUnavailableError("ollama is not reachable"))
    if len(body) > _MAX_RESPONSE_BYTES:
        _raise_embedding_error(EmbeddingProviderError("ollama response too large"))
    try:
        return json.loads(body)
    except ValueError:
        _raise_embedding_error(EmbeddingProviderError("ollama response is not json"))


def _unit(values: list[Any], dimension: int) -> tuple[float, ...]:
    if type(values) is not list or len(values) != dimension:
        _raise_embedding_error(EmbeddingProviderError("unexpected embedding size"))
    floats = []
    for value in values:
        if type(value) not in (int, float) or not math.isfinite(value):
            _raise_embedding_error(EmbeddingProviderError("invalid embedding value"))
        floats.append(float(value))
    norm = math.sqrt(math.fsum(value * value for value in floats))
    if not norm:
        _raise_embedding_error(EmbeddingProviderError("zero embedding vector"))
    unit = [value / norm for value in floats]
    # Il contratto chiede |v| = 1 entro 1e-12: una seconda passata corregge l'errore residuo.
    second = math.sqrt(math.fsum(value * value for value in unit))
    return tuple(value / second for value in unit)


@final
class OllamaEmbeddingProvider(EmbeddingProvider):
    """Embedding semantici da un modello Ollama locale (es. nomic-embed-text)."""

    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        url: str = DEFAULT_URL,
        batch_size: int = 16,
        timeout_seconds: float = 30.0,
        threads: int = 0,
    ) -> None:
        if type(model) is not str or not _NAME.fullmatch(model):
            _raise_embedding_error(EmbeddingConfigurationError("invalid ollama model"))
        if type(threads) is not int or not 0 <= threads <= 64:
            _raise_embedding_error(
                EmbeddingConfigurationError("invalid ollama thread count")
            )
        # 0 = non si chiede nulla a Ollama; i vettori non dipendono dal numero di thread
        self._options = {"options": {"num_thread": threads}} if threads else {}
        base = _local_url(url)
        digest = ""
        tags = _post_tags(base, timeout_seconds)
        for entry in tags:
            if entry.get("name") in (model, model + ":latest") or entry.get(
                "model"
            ) in (model, model + ":latest"):
                digest = str(entry.get("digest", ""))
                break
        probe = _post(
            base + "/api/embed",
            {"model": model, "input": ["dimension probe"], **self._options},
            timeout_seconds,
        )
        try:
            dimension = len(probe["embeddings"][0])
        except (KeyError, IndexError, TypeError):
            _raise_embedding_error(
                EmbeddingProviderError("model does not produce embeddings")
            )
        super().__init__(
            space=EmbeddingSpace(
                provider="ollama",
                model=_identifier(model),
                version=_identifier(digest[:12] or "unknown"),
                dimension=dimension,
            ),
            batch_size=batch_size,
            batch_timeout_seconds=timeout_seconds,
        )
        self._model = model
        self._endpoint = base + "/api/embed"
        self._timeout = timeout_seconds

    def _embed_batch(
        self,
        texts: tuple[str, ...],
        /,
        *,
        content_hashes: tuple[str, ...],
        timeout_seconds: float | None,
    ) -> _BatchResult:
        del content_hashes
        response = _post(
            self._endpoint,
            {
                "model": self._model,
                "input": list(texts),
                "truncate": True,
                **self._options,
            },
            timeout_seconds or self._timeout,
        )
        vectors = response.get("embeddings") if isinstance(response, dict) else None
        if type(vectors) is not list or len(vectors) != len(texts):
            _raise_embedding_error(EmbeddingProviderError("unexpected embedding count"))
        dimension = self.space.dimension
        return tuple(
            (index, _unit(values, dimension)) for index, values in enumerate(vectors)
        )


def _post_tags(base: str, timeout: float) -> list[dict[str, Any]]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(base + "/api/tags", timeout=timeout) as response:
            data = json.loads(response.read(_MAX_RESPONSE_BYTES))
    except (urllib.error.URLError, OSError, ValueError):
        _raise_embedding_error(EmbeddingUnavailableError("ollama is not reachable"))
    models = data.get("models") if isinstance(data, dict) else None
    return [entry for entry in models or [] if isinstance(entry, dict)]
