"""Pure structural equality of repository identity claims (P4-D2).

_identity_claim_matches performs structural validation and exact equality only.
It never assigns failure categories and never raises for invalid input.

It does not establish trust: the expected identity is caller-supplied and its
origin is not verified here. A True result means only that both values have
the F005 identity shape and are exactly equal. It is not trusted enrollment,
repository ownership, physical root continuity, trusted provenance, published
inventory identity, publication completeness, live policy authority, mutation
authorization or readiness.

A False result must never be treated as permission to continue. Callers must
require ``result is True``. The caller, which holds independently verified
trust context, owns contextual failure classification. A missing expected
identity here is not the OPEN missing-trusted-inventory mapping.
"""

import re
from typing import Final

from ..state_store import IDENTITY_PREFIX

_IDENTITY: Final = re.compile(rf"{re.escape(IDENTITY_PREFIX)}[0-9a-f]{{64}}")


def _identity_claim_matches(claim: object, expected: object) -> bool:
    if type(claim) is not str or type(expected) is not str:
        return False
    if _IDENTITY.fullmatch(claim) is None or _IDENTITY.fullmatch(expected) is None:
        return False
    return claim == expected
