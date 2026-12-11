"""Fixed, input-free F012 errors and private boundary classification."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from types import MappingProxyType
from typing import TYPE_CHECKING, Never

if TYPE_CHECKING:
    from ._report import IndexingReport

# Scenarios are classified from evidence by the caller, not from exception text.
_FAILURES = MappingProxyType(
    {
        "invalid_input": "configuration",
        "invalid_plan": "invalid_plan",
        "resource_limit": "limit",
        "source_denied": "source_denied",
        "source_changed": "source_changed",
        "uncertain_absence": "incomplete",
        "mutation_denied": "mutation_denied",
        "policy_changed": "policy_changed",
        "cas_conflict": "conflict",
        "path_alias": "conflict",
        "provider_failure": "provider_failure",
        "store_unavailable": "store_unavailable",
        "timeout": "timeout",
        "cancelled": "cancelled",
        "ambiguous_commit": "commit_unknown",
        "recovery_required": "not_ready",
        "gate_contended": "not_ready",
        "ownership_unproven": "not_ready",
        "ownership_mismatch": "corrupt",
        "corruption": "corrupt",
        "coverage_missing": "incomplete",
        "observation_stale": "stale",
        "pipeline_or_space_mismatch": "incompatible",
    }
)
_CATEGORIES = frozenset(_FAILURES.values())


class IndexingError(Exception):
    """Sanitized failure; an attached report is descriptive, not evidence."""

    category: str
    report: IndexingReport | None

    def __new__(cls) -> Never:
        raise TypeError("Indexing errors are produced by F012.")


def _failure(scenario: str, *, report: IndexingReport | None = None) -> IndexingError:
    category = _FAILURES[scenario]
    if report is not None:
        from ._report import IndexingReport

        if (
            type(report) is not IndexingReport
            or report.outcome in ("applied", "no_op")
            or scenario == "recovery_required"
            or (category == "commit_unknown" and report.outcome != "commit_unknown")
        ):
            raise ValueError("Invalid F012 failure report.")
        if report.outcome == "commit_unknown":
            category = "commit_unknown"
    error = Exception.__new__(IndexingError)
    Exception.__init__(error, f"F012 indexing failed: {category}.")
    error.category = category
    error.report = report
    return error


def _redacted[**P, T](operation: Callable[P, T]) -> Callable[P, T]:
    @wraps(operation)
    def call(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return operation(*args, **kwargs)
        except IndexingError as error:
            # A raise inside the caller's except can attach context even with from None.
            error.__cause__ = error.__context__ = None
            raise

    return call
