"""Pure structural model of Windows broker lifecycle safety transitions.

Experimental. This is not a Windows service, not a broker and grants no
authority. It models only the W6/W7 safety constraints of F012 v1.36. Every
claim recorded here is a synthetic, unverified marker that crash and restart
invalidate. No native verification, filesystem, SQLite, pipe or service API is
used, and no removal is ever permitted by this model.

RUNNING_VERIFIED and INSTALLED_VERIFIED are deliberately omitted: this model
cannot perform the native verification they would imply.
"""

import re
from dataclasses import dataclass, replace
from types import MappingProxyType

NOT_INSTALLED = "NOT_INSTALLED"
INSTALLED_INCOMPLETE = "INSTALLED_INCOMPLETE"
INSTALLED_UNVERIFIED = "INSTALLED_UNVERIFIED"
RUNNING_UNVERIFIED = "RUNNING_UNVERIFIED"
STOPPING = "STOPPING"
STOPPED = "STOPPED"
CRASHED = "CRASHED"
UPGRADING = "UPGRADING"
UNINSTALLING = "UNINSTALLING"
QUARANTINED = "QUARANTINED"
_STATES = frozenset(
    {
        NOT_INSTALLED,
        INSTALLED_INCOMPLETE,
        INSTALLED_UNVERIFIED,
        RUNNING_UNVERIFIED,
        STOPPING,
        STOPPED,
        CRASHED,
        UPGRADING,
        UNINSTALLING,
        QUARANTINED,
    }
)

NO_GATE = "none"
GATE_HELD = "held"
GATE_RELEASE_UNCONFIRMED = "release_unconfirmed"
_GATES = frozenset({NO_GATE, GATE_HELD, GATE_RELEASE_UNCONFIRMED})

_TRANSITIONS = MappingProxyType(
    {
        (NOT_INSTALLED, "install_begin"): INSTALLED_INCOMPLETE,
        (INSTALLED_INCOMPLETE, "install_complete"): INSTALLED_UNVERIFIED,
        (INSTALLED_INCOMPLETE, "install_interrupt"): QUARANTINED,
        (INSTALLED_UNVERIFIED, "start"): RUNNING_UNVERIFIED,
        (STOPPED, "start"): RUNNING_UNVERIFIED,
        (RUNNING_UNVERIFIED, "acquire_gate"): RUNNING_UNVERIFIED,
        (RUNNING_UNVERIFIED, "release_gate"): RUNNING_UNVERIFIED,
        (RUNNING_UNVERIFIED, "stop_request"): STOPPING,
        (STOPPING, "stopped"): STOPPED,
        (RUNNING_UNVERIFIED, "crash"): CRASHED,
        (STOPPING, "crash"): CRASHED,
        (CRASHED, "restart"): QUARANTINED,
        (STOPPED, "upgrade_begin"): UPGRADING,
        (UPGRADING, "upgrade_complete"): INSTALLED_UNVERIFIED,
        (UPGRADING, "upgrade_failed"): QUARANTINED,
        (STOPPED, "uninstall_begin"): UNINSTALLING,
        (INSTALLED_UNVERIFIED, "uninstall_begin"): UNINSTALLING,
        (INSTALLED_INCOMPLETE, "uninstall_begin"): UNINSTALLING,
        (UNINSTALLING, "uninstall_complete"): NOT_INSTALLED,
    }
)
_EVENTS = frozenset(event for _, event in _TRANSITIONS)
_NEEDS_NO_GATE = frozenset(
    {"start", "stop_request", "upgrade_begin", "uninstall_begin"}
)
_CLEARING_EVENTS = frozenset({"start", "stop_request", "crash", "restart"})

PRESERVE = "PRESERVE"
REMOVE_ONLY_AFTER_VERIFICATION = "REMOVE_ONLY_AFTER_VERIFICATION"
REQUIRES_EXPLICIT_DECISION = "REQUIRES_EXPLICIT_DECISION"
NEVER_DELETE_AUTOMATICALLY = "NEVER_DELETE_AUTOMATICALLY"
OPEN = "OPEN"

REPOSITORY_STATE = "repository_state"
DURABLE_REGISTRY = "durable_registry"
MANIFESTS = "manifests"
RECOVERY_EVIDENCE = "recovery_evidence"
_PROTECTED = frozenset(
    {REPOSITORY_STATE, DURABLE_REGISTRY, MANIFESTS, RECOVERY_EVIDENCE}
)
_DECISIONS = MappingProxyType(
    {
        "service_registration": REMOVE_ONLY_AFTER_VERIFICATION,
        "service_binaries": REMOVE_ONLY_AFTER_VERIFICATION,
        "broker_identity": REQUIRES_EXPLICIT_DECISION,
        "client_authorization": REQUIRES_EXPLICIT_DECISION,
        "pipe_configuration": OPEN,
        REPOSITORY_STATE: PRESERVE,
        DURABLE_REGISTRY: PRESERVE,
        MANIFESTS: PRESERVE,
        RECOVERY_EVIDENCE: PRESERVE,
        "audit_evidence": OPEN,
        "unknown_resource": NEVER_DELETE_AUTOMATICALLY,
    }
)

_MARKER = re.compile(r"[a-z][a-z0-9-]{0,31}")


class _LifecycleReject(Exception):
    """Rifiuto fisso e privo di input: nessun valore, percorso o identità."""


def _require(condition: bool) -> None:
    if not condition:
        raise _LifecycleReject


def _is_marker(value: object) -> bool:
    return type(value) is str and _MARKER.fullmatch(value) is not None


@dataclass(frozen=True, slots=True, repr=False)
class _LifecycleSnapshot:
    state: str
    gate: str
    session_claims: frozenset[str]
    receipt_claims: frozenset[str]
    handoff_claims: frozenset[str]
    preserved: frozenset[str]

    def __post_init__(self) -> None:
        _require(type(self.state) is str and self.state in _STATES)
        _require(type(self.gate) is str and self.gate in _GATES)
        for claims in (self.session_claims, self.receipt_claims, self.handoff_claims):
            _require(type(claims) is frozenset and all(map(_is_marker, claims)))
        _require(type(self.preserved) is frozenset and self.preserved == _PROTECTED)
        has_claims = bool(
            self.session_claims or self.receipt_claims or self.handoff_claims
        )
        _require(not has_claims or self.state == RUNNING_UNVERIFIED)
        _require(self.gate != GATE_HELD or self.state == RUNNING_UNVERIFIED)
        _require(
            self.gate != GATE_RELEASE_UNCONFIRMED
            or self.state in (CRASHED, QUARANTINED)
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "state": self.state,
            "gate": self.gate,
            "session_claims": sorted(self.session_claims),
            "receipt_claims": sorted(self.receipt_claims),
            "handoff_claims": sorted(self.handoff_claims),
            "preserved": sorted(self.preserved),
        }


def initial_snapshot() -> _LifecycleSnapshot:
    return _LifecycleSnapshot(
        state=NOT_INSTALLED,
        gate=NO_GATE,
        session_claims=frozenset(),
        receipt_claims=frozenset(),
        handoff_claims=frozenset(),
        preserved=_PROTECTED,
    )


def _guard_holds(snapshot: _LifecycleSnapshot, event: str, decision: bool) -> bool:
    if event in _NEEDS_NO_GATE and snapshot.gate != NO_GATE:
        return False
    if event == "acquire_gate":
        return snapshot.gate == NO_GATE
    if event == "release_gate":
        return snapshot.gate == GATE_HELD
    if event == "uninstall_begin":
        return decision
    return True


def _gate_after(snapshot: _LifecycleSnapshot, event: str) -> str:
    if event == "acquire_gate":
        return GATE_HELD
    if event == "release_gate":
        return NO_GATE
    if event == "crash" and snapshot.gate == GATE_HELD:
        return GATE_RELEASE_UNCONFIRMED
    return snapshot.gate


def transition(
    snapshot: _LifecycleSnapshot, event: str, *, decision: bool = False
) -> _LifecycleSnapshot:
    _require(type(snapshot) is _LifecycleSnapshot)
    _require(type(event) is str and event in _EVENTS)
    _require(type(decision) is bool)
    target = _TRANSITIONS.get((snapshot.state, event))
    _require(target is not None and _guard_holds(snapshot, event, decision))
    gate = _gate_after(snapshot, event)
    if event in _CLEARING_EVENTS:
        return replace(
            snapshot,
            state=target,
            gate=gate,
            session_claims=frozenset(),
            receipt_claims=frozenset(),
            handoff_claims=frozenset(),
        )
    return replace(snapshot, state=target, gate=gate)


def attach_claims(
    snapshot: _LifecycleSnapshot,
    *,
    session: str | None = None,
    receipt: str | None = None,
    handoff: str | None = None,
) -> _LifecycleSnapshot:
    _require(type(snapshot) is _LifecycleSnapshot)
    _require(snapshot.state == RUNNING_UNVERIFIED)
    for value in (session, receipt, handoff):
        _require(value is None or _is_marker(value))
    return replace(
        snapshot,
        session_claims=snapshot.session_claims
        | (frozenset() if session is None else frozenset({session})),
        receipt_claims=snapshot.receipt_claims
        | (frozenset() if receipt is None else frozenset({receipt})),
        handoff_claims=snapshot.handoff_claims
        | (frozenset() if handoff is None else frozenset({handoff})),
    )


def uninstall_decision(resource: str) -> str:
    _require(type(resource) is str and resource in _DECISIONS)
    return _DECISIONS[resource]


def removal_permitted(resource: str) -> bool:
    _require(type(resource) is str and resource in _DECISIONS)
    return False
