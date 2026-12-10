"""Public F010 errors with fixed, input-free diagnostics."""

from typing import ClassVar, Never


class SemanticSearchError(Exception):
    """Base error for semantic search."""

    category: ClassVar[str] = "semantic_search"

    def __init__(self) -> None:
        super().__init__(self.category)


class InvalidQueryError(SemanticSearchError, ValueError):
    category = "invalid_query"


class InvalidSearchArgumentError(SemanticSearchError, ValueError):
    category = "invalid_search_argument"


class SearchLimitError(SemanticSearchError):
    category = "search_limit"


class IndexNotReadyError(SemanticSearchError):
    category = "index_not_ready"

    def __init__(self) -> None:
        Exception.__init__(
            self, f"{self.category}: obtain an authorized, prepared index"
        )


class StaleReadinessError(IndexNotReadyError):
    category = "stale_readiness"


class IncompleteCoverageError(IndexNotReadyError):
    category = "incomplete_coverage"


class IncompatibleEmbeddingSpaceError(SemanticSearchError):
    category = "incompatible_embedding_space"


class InvalidQueryVectorError(SemanticSearchError):
    category = "invalid_query_vector"


class IndexCorruptionError(SemanticSearchError):
    category = "index_corruption"


class SearchAccessDeniedError(SemanticSearchError):
    category = "search_access_denied"


class SearchPolicyChangedError(SemanticSearchError):
    category = "search_policy_changed"


class SearchSourceChangedError(SemanticSearchError):
    category = "search_source_changed"


class StaleSearchError(SemanticSearchError):
    category = "stale_search"


class SearchDependencyError(SemanticSearchError):
    category = "search_dependency"


class SearchConfigurationError(SearchDependencyError):
    category = "search_configuration"


class SearchTimeoutError(SearchDependencyError):
    category = "search_timeout"


class SearchCancelledError(SearchDependencyError):
    category = "search_cancelled"


class SearchUnavailableError(SearchDependencyError):
    category = "search_unavailable"


def _raise_search_error(
    error: type[SemanticSearchError],
    *,
    safe_cause: type[SemanticSearchError] | None = None,
) -> Never:
    """Raise fresh domain errors, never chaining a caught exception instance."""
    try:
        raise error() from (safe_cause() if safe_cause is not None else None)
    except SemanticSearchError as exc:
        # "from None" hides implicit context in formatting but still retains it.
        exc.__context__ = None
        raise
