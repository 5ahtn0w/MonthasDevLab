"""Public F008 errors with fixed, input-free diagnostics."""

from collections.abc import Callable
from functools import wraps
from typing import ClassVar


class _StoreError(Exception):
    category: ClassVar[str]

    def __init__(self) -> None:
        super().__init__(self.category)


def _without_implicit_context[**P, T](operation: Callable[P, T]) -> Callable[P, T]:
    @wraps(operation)
    def call(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return operation(*args, **kwargs)
        except _StoreError as error:
            # Python attaches the active exception on raise, even with "from None".
            error.__context__ = None
            raise

    return call


class InvalidPublicationError(_StoreError):
    category = "invalid_publication"


class StoreLimitError(_StoreError):
    category = "store_limit"


class SourceDeniedError(_StoreError):
    category = "source_denied"


class SourceChangedError(_StoreError):
    category = "source_changed"


class MutationDeniedError(_StoreError):
    category = "mutation_denied"


class PolicyMismatchError(_StoreError):
    category = "policy_mismatch"


class PathAliasConflictError(_StoreError):
    category = "path_alias_conflict"


class RevisionConflictError(_StoreError):
    category = "revision_conflict"


class StaleCursorError(_StoreError):
    category = "stale_cursor"


class UnsupportedStoreSchemaError(_StoreError):
    category = "unsupported_store_schema"


class StoreCorruptionError(_StoreError):
    category = "store_corruption"


class StoreIOError(_StoreError):
    category = "store_io"


class StoreBusyError(_StoreError):
    category = "store_busy"


class StoreCancelledError(_StoreError):
    category = "store_cancelled"


class CommitOutcomeUnknownError(_StoreError):
    category = "commit_outcome_unknown"
