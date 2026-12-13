"""Pure structural comparison of two manifest enrollment claims.

A True result means only that both inputs are exact structural _ManifestBinding
claims with equal fields. It does not verify either claim and establishes no
trusted enrollment, physical root continuity, publication provenance, mutation
authority or readiness.
"""

from ._manifest_models import _ManifestBinding


def _enrollment_claims_match(manifest_claim: object, enrollment_claim: object) -> bool:
    if type(manifest_claim) is not _ManifestBinding:
        return False
    if type(enrollment_claim) is not _ManifestBinding:
        return False
    return manifest_claim == enrollment_claim
