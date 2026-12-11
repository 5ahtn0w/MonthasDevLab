"""Public F011 errors with fixed, input-free diagnostics."""

from typing import ClassVar, Never


class HybridSearchError(Exception):
    """Base error for lexical and hybrid search."""

    category: ClassVar[str] = "hybrid_search"

    def __init__(self) -> None:
        super().__init__(self.category)


class InvalidHybridQueryError(HybridSearchError, ValueError):
    category = "invalid_hybrid_query"


class InvalidHybridArgumentError(HybridSearchError, ValueError):
    category = "invalid_hybrid_argument"


class HybridLimitError(HybridSearchError):
    category = "hybrid_limit"


class HybridNotReadyError(HybridSearchError):
    category = "hybrid_not_ready"


class StaleHybridReadinessError(HybridNotReadyError):
    category = "stale_hybrid_readiness"


class IncompleteHybridCoverageError(HybridNotReadyError):
    category = "incomplete_hybrid_coverage"


class IncompatibleHybridSpaceError(HybridSearchError):
    category = "incompatible_hybrid_space"


class InvalidHybridQueryVectorError(HybridSearchError):
    category = "invalid_hybrid_query_vector"


class HybridIndexCorruptionError(HybridSearchError):
    category = "hybrid_index_corruption"


class HybridAccessDeniedError(HybridSearchError):
    category = "hybrid_access_denied"


class HybridPolicyChangedError(HybridSearchError):
    category = "hybrid_policy_changed"


class HybridSourceChangedError(HybridSearchError):
    category = "hybrid_source_changed"


class StaleHybridSearchError(HybridSearchError):
    category = "stale_hybrid_search"


class HybridDependencyError(HybridSearchError):
    category = "hybrid_dependency"


class HybridConfigurationError(HybridDependencyError):
    category = "hybrid_configuration"


class HybridTimeoutError(HybridDependencyError):
    category = "hybrid_timeout"


class HybridCancelledError(HybridDependencyError):
    category = "hybrid_cancelled"


class HybridUnavailableError(HybridDependencyError):
    category = "hybrid_unavailable"


def _raise_redacted(error: HybridSearchError | NotImplementedError) -> Never:
    try:
        raise error from None
    except (HybridSearchError, NotImplementedError) as exc:
        # Suppression alone leaves the caller's active exception reachable.
        exc.__context__ = None
        raise
