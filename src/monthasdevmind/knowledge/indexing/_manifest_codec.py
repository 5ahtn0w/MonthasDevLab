"""Canonical V1 lifecycle envelope; decoding conveys structural validity only."""

from dataclasses import fields

from ..changes import FileFingerprint
from ..embedding_contract import EmbeddingSpace
from ..store.models import StoreToken
from ._errors import IndexingError, _failure
from ._job import _MAXIMA
from ._manifest_models import (
    _CAS,
    _ConfirmedInventory,
    _digest,
    _int,
    _InventoryEntry,
    _limit,
    _Manifest,
    _ManifestBinding,
    _PendingIntent,
    _PhysicalIdentity,
    _require,
    _Target,
    _uuid,
    _wire,
)
from ._manifest_wire import _boundary, _canonical, _hash, _parse


def _build(kind, raw, **converters):
    _require(type(raw) is dict and raw.keys() == {field.name for field in fields(kind)})
    return kind(
        **{
            key: converters[key](value) if key in converters else value
            for key, value in raw.items()
        }
    )


def _array(raw, convert, maximum):
    _require(type(raw) is list)
    _limit(len(raw), maximum)
    return tuple(map(convert, raw))


def _fingerprint(raw):
    _require(
        type(raw) is dict and raw.keys() == {"path", "sha256", "size_bytes", "mtime_ns"}
    )
    return FileFingerprint(
        raw["path"], raw["sha256"], _int(raw["size_bytes"]), _int(raw["mtime_ns"])
    )


def _token(raw):
    _require(
        type(raw) is dict
        and raw.keys()
        == {"store_id", "repository_id", "policy_fingerprint", "store_revision"}
    )
    return StoreToken(
        _uuid(raw["store_id"]),
        raw["repository_id"],
        raw["policy_fingerprint"],
        _int(raw["store_revision"]),
    )


def _space(raw):
    _require(
        type(raw) is dict
        and raw.keys() == {"provider", "model", "version", "dimension", "normalization"}
    )
    return EmbeddingSpace(**raw)


def _confirmed(raw):
    return _build(
        _ConfirmedInventory,
        raw,
        token=_token,
        inventory=lambda value: _array(
            value,
            lambda entry: _build(_InventoryEntry, entry, fingerprint=_fingerprint),
            _MAXIMA["max_eligible_files"],
        ),
    )


def _pending(raw):
    if raw is None:
        return None
    return _build(
        _PendingIntent,
        raw,
        pre_token=_token,
        expected=_confirmed,
        targets=lambda value: _array(
            value,
            lambda target: _build(_Target, target, cas=lambda v: _build(_CAS, v)),
            _MAXIMA["max_mutation_targets"],
        ),
    )


def _physical(raw):
    return _build(_PhysicalIdentity, raw)


def _binding(raw):
    return _build(
        _ManifestBinding,
        raw,
        enrollment_id=_uuid,
        store_epoch=_uuid,
        root_identity=_physical,
        store_identity=_physical,
        gate_identity=_physical,
        space=_space,
    )


@_boundary("invalid_plan")
def _encode_manifest(manifest: _Manifest) -> bytes:
    _require(type(manifest) is _Manifest)
    body = _wire(manifest)
    return _canonical({"schema_version": 1, "body": body, "body_sha256": _hash(body)})


@_boundary("corruption")
def _decode_manifest(raw: bytes) -> _Manifest:
    envelope = _parse(raw)
    _require(
        type(envelope) is dict
        and envelope.keys() == {"body", "body_sha256", "schema_version"}
        and _int(envelope["schema_version"]) == 1
    )
    digest = _digest(envelope["body_sha256"])
    try:
        manifest = _build(
            _Manifest,
            envelope["body"],
            binding=_binding,
            confirmed=_confirmed,
            pending=_pending,
        )
    except IndexingError as error:
        if error.category == "limit":
            raise
        raise _failure("corruption") from None
    body = _wire(manifest)
    _require(digest == _hash(body))
    _require(
        _canonical({"body": body, "body_sha256": digest, "schema_version": 1}) == raw
    )
    return manifest
