"""Pure F012 lifecycle format and commitment contracts."""

import json
import struct
import subprocess
import sys
import traceback
from dataclasses import FrozenInstanceError, replace
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import pytest

from monthasdevmind.knowledge.changes import FileFingerprint
from monthasdevmind.knowledge.chunking.code import CodeAwareChunker
from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace, EmbeddingVector
from monthasdevmind.knowledge.indexing import IndexingError, IndexingJob
from monthasdevmind.knowledge.indexing._manifest_codec import (
    _decode_manifest,
    _encode_manifest,
)
from monthasdevmind.knowledge.indexing._manifest_commitments import _document_sha256
from monthasdevmind.knowledge.indexing._manifest_models import (
    _CAS,
    _ConfirmedInventory,
    _inventory_sha256,
    _InventoryEntry,
    _Manifest,
    _ManifestBinding,
    _PendingIntent,
    _PhysicalIdentity,
    _Target,
    _targets_sha256,
)
from monthasdevmind.knowledge.indexing._manifest_wire import (
    _MAX_BYTES,
    _canonical,
    _hash,
    _parse,
)
from monthasdevmind.knowledge.snapshot import RepositorySnapshot
from monthasdevmind.knowledge.store.models import (
    ChunkRecord,
    CodeChunkMetadata,
    CodeDocumentMetadata,
    DocumentRecord,
    StoreToken,
    SymbolRecord,
)

_JOB = "01234567-abcd-4567-89ab-0123456789ab"
_TIME = "2026-12-12T08:00:00.000000Z"
_UTC = datetime.fromisoformat(_TIME)
_EMPTY = sha256(b"").hexdigest()


def _json(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


def _redigest(envelope):
    envelope["body_sha256"] = sha256(_json(envelope["body"])).hexdigest()
    return _json(envelope)


@pytest.fixture
def binding():
    return _ManifestBinding(
        UUID(int=1),
        "C:\\Private_fixture",
        _PhysicalIdentity("ntfs_file_id_v1", "1" * 16, "2" * 32),
        "v1:" + sha256(b"c:\\private_fixture").hexdigest(),
        "p1:" + "3" * 64,
        "full_repository",
        EmbeddingSpace(provider="test", model="fixture", version="v1", dimension=2),
        "4" * 64,
        _PhysicalIdentity("ntfs_file_id_v1", "1" * 16, "5" * 32),
        _PhysicalIdentity("ntfs_file_id_v1", "1" * 16, "6" * 32),
        UUID(int=2),
    )


def _token(binding, revision):
    return StoreToken(
        binding.store_epoch, binding.repository_id, binding.policy_fingerprint, revision
    )


def _observed(token, entries):
    snapshots = RepositorySnapshot.build(
        files=tuple(entry.fingerprint for entry in entries),
        policy_fingerprint=token.policy_fingerprint,
        collected_at=_UTC,
    )
    return _ConfirmedInventory(token, snapshots.snapshot_id, _TIME, entries)


def _empty_entry(binding, name="empty.py", generation=1):
    document = _document(binding, name=name, generation=generation)
    return _InventoryEntry(
        FileFingerprint(name, _EMPTY, 0, 5),
        generation,
        0,
        0,
        _document_sha256(document, (), ()),
    )


def _document(
    binding, *, name="empty.py", text="", generation=1, chunks=0, symbols=0, code=None
):
    raw = text.encode("utf-8")
    return DocumentRecord(
        1,
        binding.repository_id,
        Path(name),
        sha256(raw).hexdigest(),
        len(raw),
        binding.policy_fingerprint,
        binding.pipeline_fingerprint,
        generation,
        _UTC,
        _UTC,
        chunks,
        symbols,
        code,
        binding.space,
        {},
    )


@pytest.fixture
def known_empty(binding):
    return _Manifest(
        binding,
        1,
        "known_empty",
        _ConfirmedInventory(_token(binding, 0), None, None, ()),
        None,
        None,
    )


@pytest.fixture
def intent(known_empty):
    binding, pre = known_empty.binding, known_empty.confirmed
    entry = _empty_entry(binding)
    post = _observed(_token(binding, 1), (entry,))
    targets = (
        _Target(
            entry.fingerprint.relative_path,
            "upsert",
            _CAS(None, 0),
            entry.document_sha256,
        ),
    )
    pending = _PendingIntent(
        _JOB,
        _TIME,
        pre.token,
        _inventory_sha256(pre),
        post,
        targets,
        _targets_sha256(pre.token, post.token, targets),
        0,
    )
    return _Manifest(binding, 2, "recovery_required", pre, pending, None)


def test_round_trip_known_empty_observed_empty_and_zero_chunk(intent, known_empty):
    binding = known_empty.binding
    observed_empty = replace(
        known_empty,
        state="confirmed",
        confirmed=_observed(_token(binding, 0), ()),
    )
    confirmed = _Manifest(binding, 3, "confirmed", intent.pending.expected, None, None)
    quarantined = replace(intent, state="quarantined", quarantine_code="restore")
    for record in (known_empty, observed_empty, confirmed, intent, quarantined):
        encoded = _encode_manifest(record)
        document = json.loads(encoded)
        assert encoded == _json(document)
        assert document["body_sha256"] == sha256(_json(document["body"])).hexdigest()
        assert _decode_manifest(encoded) == record
        assert _encode_manifest(_decode_manifest(encoded)) == encoded
    assert confirmed.confirmed.inventory[0].chunk_count == 0
    assert observed_empty.confirmed.snapshot_id is not None
    assert known_empty.confirmed.snapshot_id is None
    assert not hasattr(IndexingJob, "job_id")
    with pytest.raises(FrozenInstanceError):
        intent.sequence = 4
    with pytest.raises(FrozenInstanceError):
        intent.pending.expected.inventory[0].generation = 2


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("repository_id", "v1:" + "0" * 64),
        ("policy_fingerprint", "p1:bad"),
        ("canonical_root", "C:\\Private_fixture\\..\\fixture"),
        ("scope", "filtered"),
        ("space", {}),
    ],
)
def test_binding_rejects_bad_fields(binding, field, value):
    with pytest.raises(IndexingError, match="invalid_plan"):
        replace(binding, **{field: value})


def test_inventory_rejects_alias_order_generation_and_token(intent, binding):
    post = intent.pending.expected
    entry = post.inventory[0]
    with pytest.raises(IndexingError):
        replace(entry, generation=0)
    for entries in (
        (entry, entry),
        (_empty_entry(binding, "EMPTY.py"), entry),
        (_empty_entry(binding, "e\u0301.py"), _empty_entry(binding, "\u00e9.py")),
        (_empty_entry(binding, "z.py"), entry),
        (replace(entry, generation=2),),
    ):
        with pytest.raises(IndexingError):
            replace(post, inventory=entries)
    with pytest.raises(IndexingError):
        replace(post, token={})
    wrong_epoch = replace(post, token=replace(post.token, store_id=UUID(int=7)))
    with pytest.raises(IndexingError):
        _Manifest(binding, 3, "confirmed", wrong_epoch, None, None)


def test_state_and_pre_post_consistency(intent, known_empty):
    for fields in (
        {"state": "known_empty"},
        {"state": "confirmed"},
        {"pending": None},
        {"state": "quarantined"},
        {"quarantine_code": "restore"},
    ):
        with pytest.raises(IndexingError):
            replace(intent, **fields)
    with pytest.raises(IndexingError):
        replace(known_empty, state="confirmed")
    with pytest.raises(IndexingError):
        replace(intent, pending=replace(intent.pending, pre_inventory_sha256="0" * 64))
    with pytest.raises(IndexingError):
        replace(
            intent, pending=replace(intent.pending, publication_targets_sha256="0" * 64)
        )
    pre, pending = intent.confirmed, intent.pending
    bad_target = replace(pending.targets[0], cas=_CAS(None, 1))
    targets = (bad_target,)
    with pytest.raises(IndexingError):
        replace(
            intent,
            pending=replace(
                pending,
                targets=targets,
                publication_targets_sha256=_targets_sha256(
                    pre.token, pending.expected.token, targets
                ),
            ),
        )


@pytest.mark.parametrize("job_id", [_JOB, "01234567-abcd-7567-89ab-0123456789ab"])
def test_pending_uuid_accepts_multiple_versions(intent, job_id):
    manifest = replace(intent, pending=replace(intent.pending, job_id=job_id))
    assert _decode_manifest(_encode_manifest(manifest)).pending.job_id == job_id


@pytest.mark.parametrize(
    "bad",
    [
        "",
        None,
        12,
        True,
        "00000000-0000-0000-0000-000000000000",
        _JOB.upper(),
        _JOB.replace("-", ""),
        "{" + _JOB + "}",
        " " + _JOB,
        _JOB + "\t",
        "-" + _JOB.replace("-", "", 1),
        _JOB[:-1] + "\u00e9",
        _JOB[:-1] + "g",
    ],
)
def test_pending_uuid_rejects_invalid_values(intent, bad):
    with pytest.raises(IndexingError, match="invalid_plan"):
        replace(intent.pending, job_id=bad)
    envelope = json.loads(_encode_manifest(intent))
    envelope["body"]["pending"]["job_id"] = bad
    with pytest.raises(IndexingError, match="corrupt"):
        _decode_manifest(_redigest(envelope))


def test_pending_uuid_rejects_missing_coerced_and_escaped_values(intent):
    with pytest.raises(IndexingError):
        replace(intent.pending, job_id=UUID(_JOB))
    encoded = _encode_manifest(intent)
    envelope = json.loads(encoded)
    del envelope["body"]["pending"]["job_id"]
    with pytest.raises(IndexingError):
        _decode_manifest(_redigest(envelope))
    with pytest.raises(IndexingError):
        _decode_manifest(encoded.replace(_JOB.encode(), b"\\u0030" + _JOB[1:].encode()))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'"sequence":1', b'"sequence":true'),
        (b'"sequence":1', b'"sequence":-0'),
        (b'"sequence":1', b'"sequence":01'),
        (b'"sequence":1', b'"sequence":1e0'),
        (b'"sequence":1', b'"sequence":1.0'),
        (b'"sequence":1', b'"sequence":NaN'),
        (b'"sequence":1', b'"sequence":Infinity'),
        (b'"sequence":1', b'"sequence":9223372036854775808'),
        (b'"sequence":1', b'"sequence":1,"sequence":1'),
        (b'"schema_version":1', b'"schema_version":2'),
        (b'"body":', b'"body" :'),
        (b"Private_fixture", b"Private_\xfffixture"),
        (b"Private_fixture", b"Private_\\ud800fixture"),
        (b"Private_fixture", b"Private_\\ud83d\\ude00fixture"),
    ],
)
def test_strict_wire_rejects_invalid_and_noncanonical_bytes(known_empty, old, new):
    encoded = _encode_manifest(known_empty)
    assert old in encoded
    with pytest.raises(IndexingError, match="corrupt"):
        _decode_manifest(encoded.replace(old, new))


def test_integrity_closed_schema_and_noncanonical_order(known_empty, intent):
    raw = _encode_manifest(known_empty)
    for bad in (
        b"\xef\xbb\xbf" + raw,
        raw[:-1],
        raw + b"\n",
        raw.replace(b"empty", b"Empty"),
    ):
        with pytest.raises(IndexingError, match="corrupt"):
            _decode_manifest(bad)
    for value in ("0" * 64, "F" * 64, "f" * 63, None):
        envelope = json.loads(raw)
        envelope["body_sha256"] = value
        with pytest.raises(IndexingError, match="corrupt"):
            _decode_manifest(_json(envelope))
    # A valid body with changed bytes still fails when the digest is unchanged.
    with pytest.raises(IndexingError, match="corrupt"):
        _decode_manifest(raw.replace(b'"sequence":1', b'"sequence":2'))
    for change in (
        lambda body: body.update({"unknown": None}),
        lambda body: body.pop("quarantine_code"),
        lambda body: body.update({"sequence": True}),
        lambda body: body["binding"]["space"].update({"dimension": True}),
    ):
        envelope = json.loads(raw)
        change(envelope["body"])
        with pytest.raises(IndexingError, match="corrupt"):
            _decode_manifest(_redigest(envelope))
    entries = (
        _empty_entry(intent.binding, "a.py"),
        _empty_entry(intent.binding, "z.py"),
    )
    confirmed = _observed(intent.pending.expected.token, entries)
    manifest = _Manifest(intent.binding, 3, "confirmed", confirmed, None, None)
    envelope = json.loads(_encode_manifest(manifest))
    envelope["body"]["confirmed"]["inventory"].reverse()
    with pytest.raises(IndexingError, match="corrupt"):
        _decode_manifest(_redigest(envelope))


def test_canonical_unicode_and_control_spelling():
    value = {"\u00e9": 'e\u0301/\b\t\n\f\r\x12"\\', "a": None}
    expected = '{"a":null,"\u00e9":"e\u0301/\\b\\t\\n\\f\\r\\u0012\\"\\\\"}'.encode()
    assert _canonical(value) == expected


def test_size_and_depth_limits_are_inclusive(known_empty):
    assert _parse(b"[" * 16 + b"]" * 16) is not None
    with pytest.raises(IndexingError, match="limit"):
        _decode_manifest(b"[" * 17 + b"]" * 17)
    assert _parse(b"0" + b" " * (_MAX_BYTES - 1)) == 0
    with pytest.raises(IndexingError, match="limit"):
        _decode_manifest(b"0" + b" " * _MAX_BYTES)
    assert len(_canonical("a" * (_MAX_BYTES - 2))) == _MAX_BYTES
    with pytest.raises(IndexingError, match="limit"):
        _canonical("a" * (_MAX_BYTES - 1))
    with pytest.raises(IndexingError, match="corrupt"):
        _decode_manifest(_encode_manifest(known_empty) + b" ")


def test_source_inventory_limit_is_inclusive(binding):
    entries = tuple(_empty_entry(binding, f"{i:04d}.py") for i in range(1025))
    token = _token(binding, 1)
    assert len(_observed(token, entries[:-1]).inventory) == 1024
    with pytest.raises(IndexingError, match="limit"):
        _observed(token, entries)


def test_chunk_limit_applies_to_pending_publication_not_retained_inventory(binding):
    pre_token = _token(binding, 1)
    retained = _InventoryEntry(
        FileFingerprint("retained.py", "7" * 64, 4096, 9), 1, 4096, 0, "8" * 64
    )
    pre = _observed(pre_token, (retained,))

    def candidate(count):
        publication = _InventoryEntry(
            FileFingerprint("new.py", "9" * 64, count, 10), 2, count, 0, "a" * 64
        )
        post = _observed(_token(binding, 2), (publication, retained))
        targets = (
            _Target("new.py", "upsert", _CAS(None, 1), publication.document_sha256),
        )
        pending = _PendingIntent(
            _JOB,
            _TIME,
            pre_token,
            _inventory_sha256(pre),
            post,
            targets,
            _targets_sha256(pre_token, post.token, targets),
            0,
        )
        return _Manifest(binding, 2, "recovery_required", pre, pending, None)

    in_budget = candidate(4096)
    assert _decode_manifest(_encode_manifest(in_budget)) == in_budget
    with pytest.raises(IndexingError, match="limit"):
        candidate(4097)


def test_empty_domain_golden_and_document_membership(binding):
    assert (
        _hash([], domain=b"chunk")
        == "70f28cc490718748b1c587953cd7c99e536b7d8f2d37bc5833a051b494a02fc5"
    )
    assert (
        _hash([], domain=b"symbol")
        == "100498d8e952efd18365bd8f6f661330c6db632525d637326d206a37348bf4ff"
    )
    assert (
        _hash([], domain=b"vector")
        == "23a1edede2e4ce8e58fa42babf74b8f6ebc19d2225273bdf1819562569a5d416"
    )
    empty = _empty_entry(binding)
    assert (
        empty.document_sha256 != _empty_entry(binding, "different.py").document_sha256
    )
    assert empty.document_sha256 != _empty_entry(binding, generation=2).document_sha256
    assert (
        empty.document_sha256
        != _empty_entry(
            replace(binding, space=replace(binding.space, model="different"))
        ).document_sha256
    )
    token = _token(binding, 1)
    assert _inventory_sha256(_observed(token, (empty,))) != _inventory_sha256(
        _observed(token, ())
    )


def test_ordered_exact_vector_and_symbol_projection(binding):
    path = "filled.py"
    text = "def one():\n    return 'fixture'\n\ndef two():\n    return 2\n"
    result = CodeAwareChunker().chunk_text(text, path)
    document = _document(
        binding,
        name=path,
        text=text,
        chunks=len(result.chunks),
        symbols=len(result.symbols),
        code=CodeDocumentMetadata(
            result.language, result.strategy, result.fallback_reason
        ),
    )
    chunks = tuple(
        ChunkRecord(
            1,
            binding.repository_id,
            Path(path),
            1,
            item.chunk,
            _UTC,
            CodeChunkMetadata(item.start_line, item.end_line, item.symbol_index),
            EmbeddingVector(
                space=binding.space,
                content_hash=item.chunk.content_hash,
                values=(1.0, 0.0),
            ),
        )
        for item in result.chunks
    )
    symbols = tuple(
        SymbolRecord(1, binding.repository_id, Path(path), 1, index, item)
        for index, item in enumerate(result.symbols)
    )
    assert len(chunks) >= 2 and len(symbols) == 2
    digest = _document_sha256(document, chunks, symbols)
    assert digest == _document_sha256(document, chunks[::-1], symbols[::-1])
    different = replace(
        chunks[0],
        embedding=EmbeddingVector.from_blob(
            space=binding.space,
            content_hash=chunks[0].chunk.content_hash,
            blob=struct.pack("<dd", 0.0, 1.0),
        ),
    )
    assert digest != _document_sha256(document, (different, *chunks[1:]), symbols)
    changed_symbol = replace(
        symbols[0], symbol=replace(symbols[0].symbol, symbol_name="other")
    )
    assert digest != _document_sha256(document, chunks, (changed_symbol, symbols[1]))
    for bad_chunks, bad_symbols in (
        (chunks[:-1], symbols),
        ((chunks[0], *chunks[:-1]), symbols),
        ((replace(chunks[0], embedding=None), *chunks[1:]), symbols),
        (chunks, symbols[:1]),
        (chunks, (symbols[0], symbols[0])),
    ):
        with pytest.raises(IndexingError):
            _document_sha256(document, bad_chunks, bad_symbols)


def test_rehashed_and_earlier_envelopes_do_not_prove_authenticity_or_freshness(
    intent, known_empty
):
    envelope = json.loads(_encode_manifest(intent))
    envelope["body"]["sequence"] += 1
    decoded = _decode_manifest(_redigest(envelope))
    assert decoded.sequence == intent.sequence + 1
    assert _decode_manifest(_encode_manifest(known_empty)) == known_empty
    for field in ("receipt", "readiness", "authorization", "owner"):
        assert not hasattr(decoded, field)


def test_safe_reprs_and_redacted_diagnostics_under_active_exception(intent):
    secret = "SYNTHETIC_CALLER_SECRET"
    marker = "SYNTHETIC_WIRE_SECRET"
    for obj in (
        intent,
        intent.binding,
        intent.pending,
        intent.pending.expected.inventory,
    ):
        assert "Private_fixture" not in repr(obj) and _JOB not in repr(obj)
    try:
        raise RuntimeError(secret)
    except RuntimeError:
        with pytest.raises(IndexingError) as caught:
            _decode_manifest(b'{"body":' + marker.encode())
        with pytest.raises(IndexingError) as invalid_model:
            replace(intent.pending, job_id=marker)
    for error in (caught.value, invalid_model.value):
        assert error.__cause__ is error.__context__ is None
        diagnostic = "".join(traceback.format_exception(error))
        for private in (secret, marker, "Private_fixture", _JOB, _EMPTY):
            assert private not in diagnostic


def test_new_modules_do_not_open_resources_on_import_or_round_trip(intent):
    script = """
import sys
payload = bytes.fromhex(sys.argv[1])
def audit(event, args):
    if event == 'open':
        path, mode, flags = args
        if not (isinstance(path, str) and path.endswith(('.py', '.pyc')) and flags & 3 == 0):
            raise AssertionError(event)
    if event.startswith(('socket.', 'sqlite3.connect', 'os.mkdir', 'os.remove', 'subprocess.')):
        raise AssertionError(event)
sys.addaudithook(audit)
from monthasdevmind.knowledge.indexing import _manifest_codec, _manifest_commitments
assert _manifest_codec._encode_manifest(_manifest_codec._decode_manifest(payload)) == payload
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", script, _encode_manifest(intent).hex()],
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
