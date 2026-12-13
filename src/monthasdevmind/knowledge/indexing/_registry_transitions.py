"""Pure structural validation of consecutive manifest registry states.

A True result means only that the candidate has a structurally permitted shape
relative to the previous state. It does not confirm an F008 commit, recovery,
publication completeness, trusted enrollment, durability or rollback protection.
Intra-state invariants (token binding, intent pre-token and digests) are enforced
by the _Manifest constructor and are not repeated here.
"""

from ._enrollment_comparison import _enrollment_claims_match
from ._manifest_models import _Manifest, _PendingIntent


def _has_pending(manifest: _Manifest) -> bool:
    return type(manifest.pending) is _PendingIntent


def _registry_transition_matches(previous: object, candidate: object) -> bool:
    if type(previous) is not _Manifest or type(candidate) is not _Manifest:
        return False
    if type(previous.sequence) is not int or type(candidate.sequence) is not int:
        return False
    if candidate.sequence != previous.sequence + 1:
        return False
    if not _enrollment_claims_match(previous.binding, candidate.binding):
        return False
    if (
        candidate.confirmed.token.store_revision
        < previous.confirmed.token.store_revision
    ):
        return False

    if previous.state == "quarantined":
        return False

    if previous.state in ("known_empty", "confirmed"):
        if candidate.state == "recovery_required":
            return (
                _has_pending(candidate)
                and candidate.confirmed == previous.confirmed
                and candidate.pending.pre_token == previous.confirmed.token
            )
        if candidate.state == "quarantined":
            return (
                candidate.confirmed == previous.confirmed and candidate.pending is None
            )
        return False

    if previous.state == "recovery_required" and _has_pending(previous):
        if candidate.state == "confirmed":
            return (
                candidate.pending is None
                and candidate.confirmed == previous.pending.expected
            )
        if candidate.state == "quarantined":
            return (
                candidate.confirmed == previous.confirmed
                and candidate.pending == previous.pending
            )
        return False

    return False
