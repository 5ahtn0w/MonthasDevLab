"""Validated F012 diagnostics: a report is not publication evidence."""

import math
from collections import Counter
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from ._errors import _CATEGORIES, _failure, _redacted
from ._lifecycle import _InternalOnly, _valid_snapshot

_ItemOutcome = Literal["processed", "skipped", "deleted", "failed", "not_applied"]
_ReportOutcome = Literal[
    "applied", "no_op", "not_applied", "commit_unknown", "committed_unverified"
]
_REASONS = MappingProxyType(
    {
        "processed": frozenset({"added", "modified", "replaced"}),
        "skipped": frozenset({"unchanged", "excluded"}),
        "deleted": frozenset({"verified_absence"}),
        "failed": _CATEGORIES - {"commit_unknown"},
        "not_applied": frozenset(
            {"batch_not_applied", "outcome_unknown", "verification_pending"}
        ),
    }
)
_FAILURE_REASONS = MappingProxyType(
    {
        "not_applied": "batch_not_applied",
        "commit_unknown": "outcome_unknown",
        "committed_unverified": "verification_pending",
    }
)


@dataclass(frozen=True, slots=True, init=False, repr=False)
class IndexingItemResult(_InternalOnly):
    item_number: int
    outcome: _ItemOutcome
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "item_number": self.item_number,
            "outcome": self.outcome,
            "reason": self.reason,
        }


@_redacted
def _make_item_result(
    *, item_number: int, outcome: _ItemOutcome, reason: str
) -> IndexingItemResult:
    if (
        type(item_number) is not int
        or item_number < 1
        or type(outcome) is not str
        or type(reason) is not str
        or reason not in _REASONS.get(outcome, ())
    ):
        raise _failure("invalid_input")
    item = object.__new__(IndexingItemResult)
    object.__setattr__(item, "item_number", item_number)
    object.__setattr__(item, "outcome", outcome)
    object.__setattr__(item, "reason", reason)
    return item


@dataclass(frozen=True, slots=True, init=False, repr=False)
class IndexingReport(_InternalOnly):
    outcome: _ReportOutcome
    processed: int
    skipped: int
    deleted: int
    failed: int
    duration: float
    snapshot_id: str
    items: tuple[IndexingItemResult, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "outcome": self.outcome,
            "processed": self.processed,
            "skipped": self.skipped,
            "deleted": self.deleted,
            "failed": self.failed,
            "duration": self.duration,
            "items": [item.to_dict() for item in self.items],
        }


@_redacted
def _make_report(
    *,
    outcome: _ReportOutcome,
    processed: int,
    skipped: int,
    deleted: int,
    failed: int,
    duration: float,
    snapshot_id: str,
    items: tuple[IndexingItemResult, ...],
) -> IndexingReport:
    """Validate the report shape only; orchestration must prove its asserted outcome."""
    if (
        type(outcome) is not str
        or type(duration) is not float
        or not math.isfinite(duration)
        or duration < 0
        or not _valid_snapshot(snapshot_id)
        or type(items) is not tuple
    ):
        raise _failure("invalid_input")

    last_number = 0
    for item in items:
        if type(item) is not IndexingItemResult or item.item_number <= last_number:
            raise _failure("invalid_input")
        last_number = item.item_number
    counts = Counter(item.outcome for item in items)
    counters = {
        "processed": processed,
        "skipped": skipped,
        "deleted": deleted,
        "failed": failed,
    }
    if any(
        type(value) is not int or value < 0 or value != counts[key]
        for key, value in counters.items()
    ):
        raise _failure("invalid_input")

    if outcome == "applied":
        valid = processed + deleted > 0 and not failed and not counts["not_applied"]
    elif outcome == "no_op":
        valid = skipped == len(items)
    else:
        required_reason = _FAILURE_REASONS.get(outcome)
        valid = (
            required_reason is not None
            and not processed
            and not deleted
            and all(
                item.reason == required_reason
                for item in items
                if item.outcome == "not_applied"
            )
        )
    if not valid:
        raise _failure("invalid_input")

    report = object.__new__(IndexingReport)
    for name, value in (
        ("outcome", outcome),
        *counters.items(),
        ("duration", duration),
        ("snapshot_id", snapshot_id),
        ("items", items),
    ):
        object.__setattr__(report, name, value)
    return report
