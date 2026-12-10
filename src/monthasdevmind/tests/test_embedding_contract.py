import base64
import json
import math
import struct
import subprocess
import sys
import traceback
from dataclasses import FrozenInstanceError, replace

import pytest

from monthasdevmind.knowledge.embedding_contract import (
    EmbeddingConfigurationError,
    EmbeddingSpace,
    EmbeddingValidationError,
    EmbeddingVector,
)

SPACE = EmbeddingSpace(
    provider="local", model="sha256-expand", version="v1", dimension=2
)
CONTENT_HASH = "a" * 64
VECTOR = EmbeddingVector(space=SPACE, content_hash=CONTENT_HASH, values=(1.0, 0.0))
GOLDEN_BLOB = bytes.fromhex("000000000000f03f 0000000000000000")
GOLDEN_BASE64 = "AAAAAAAA8D8AAAAAAAAAAA=="


def test_embedding_space_identity_and_vector_cache_key_include_all_fields():
    assert SPACE.identity == ("local", "sha256-expand", "v1", 2, "l2-unit-v1")
    assert VECTOR.cache_key == (SPACE, CONTENT_HASH)
    for field, value in (
        ("provider", "other"),
        ("model", "other"),
        ("version", "v2"),
    ):
        assert replace(VECTOR, space=replace(SPACE, **{field: value})).cache_key != (
            VECTOR.cache_key
        )
    assert replace(SPACE, dimension=3).identity != SPACE.identity
    assert replace(VECTOR, content_hash="b" * 64).cache_key != VECTOR.cache_key


def test_embedding_records_are_keyword_only_frozen_and_slotted():
    with pytest.raises(TypeError):
        EmbeddingSpace("local", "sha256-expand", "v1", 2)
    with pytest.raises(TypeError):
        EmbeddingVector(SPACE, CONTENT_HASH, (1.0, 0.0))
    for record, field in ((SPACE, "provider"), (VECTOR, "content_hash")):
        assert not hasattr(record, "__dict__")
        with pytest.raises(FrozenInstanceError):
            setattr(record, field, "modified")


@pytest.mark.parametrize("field", ["provider", "model", "version"])
@pytest.mark.parametrize(
    "value",
    ["", "Upper", " leading", "trailing\n", "-start", "a/b", "a\u00e9", "x" * 65, 1],
)
def test_embedding_space_invalid_identifiers_are_rejected(field, value):
    with pytest.raises(
        EmbeddingConfigurationError, match=f"invalid {field} identifier"
    ):
        replace(SPACE, **{field: value})


@pytest.mark.parametrize("dimension", [1, 2048])
def test_embedding_space_inclusive_dimension_limits_round_trip(dimension):
    space = replace(SPACE, dimension=dimension, model="a" + "._-0" + "z" * 59)
    vector = EmbeddingVector(
        space=space,
        content_hash=CONTENT_HASH,
        values=(-1.0,) + (0.0,) * (dimension - 1),
    )
    assert len(vector.to_blob()) == 8 * dimension
    assert EmbeddingVector.from_dict(vector.to_dict()) == vector


@pytest.mark.parametrize("dimension", [0, -1, 2049, True, 1.0, "2"])
def test_embedding_space_invalid_dimensions_are_rejected(dimension):
    with pytest.raises(
        EmbeddingConfigurationError, match="invalid embedding dimension"
    ):
        replace(SPACE, dimension=dimension)


@pytest.mark.parametrize("normalization", ["", "L2-unit-v1", "l2-unit-v2", None])
def test_embedding_space_unsupported_normalization_is_rejected(normalization):
    with pytest.raises(EmbeddingConfigurationError, match="unsupported.*normalization"):
        replace(SPACE, normalization=normalization)


@pytest.mark.parametrize(
    "content_hash", ["a" * 63, "A" * 64, "g" * 64, "a" * 64 + "\n", 1]
)
def test_embedding_vector_invalid_content_hash_is_rejected(content_hash):
    with pytest.raises(EmbeddingValidationError, match="invalid content hash"):
        replace(VECTOR, content_hash=content_hash)


def test_embedding_vector_requires_a_validated_space():
    with pytest.raises(EmbeddingValidationError, match="invalid embedding space"):
        replace(VECTOR, space=SPACE.to_dict())


@pytest.mark.parametrize("values", [(), (1.0,), (1.0, 0.0, 0.0), [1.0, 0.0]])
def test_embedding_vector_wrong_shape_is_rejected(values):
    with pytest.raises(EmbeddingValidationError, match="invalid vector dimension"):
        replace(VECTOR, values=values)


@pytest.mark.parametrize(
    "value", [float("nan"), float("inf"), -float("inf"), 1.0000000000001, 1, True, "1"]
)
def test_embedding_vector_bad_coordinates_are_rejected(value):
    with pytest.raises(EmbeddingValidationError, match="invalid binary64 coordinate"):
        replace(VECTOR, values=(value, 0.0))


@pytest.mark.parametrize("values", [(0.0, 0.0), (0.5, 0.5), (1.0, 1.0)])
def test_embedding_vector_zero_and_nonunit_vectors_are_rejected(values):
    with pytest.raises(EmbeddingValidationError, match="not unit length"):
        replace(VECTOR, values=values)


def test_embedding_vector_unit_tolerance_uses_sum_of_squares_without_repair():
    values = (1.0 - 4e-13, 0.0)
    assert replace(VECTOR, values=values).values == values
    with pytest.raises(EmbeddingValidationError, match="not unit length"):
        replace(VECTOR, values=(1.0 - 6e-13, 0.0))


def test_embedding_vector_blob_round_trip_matches_signed_binary64_golden_bytes():
    space = replace(SPACE, dimension=4)
    blob = bytes.fromhex(
        "000000000000e03f 000000000000e0bf 000000000000e03f 000000000000e0bf"
    )
    vector = EmbeddingVector.from_blob(
        space=space, content_hash=CONTENT_HASH, blob=blob
    )
    assert vector.values == (0.5, -0.5, 0.5, -0.5)
    assert vector.to_blob() == blob


def test_embedding_vector_binary64_preserves_subnormal_coordinate_exactly():
    blob = bytes.fromhex("000000000000f03f 0100000000000000")
    vector = EmbeddingVector.from_blob(
        space=SPACE, content_hash=CONTENT_HASH, blob=blob
    )
    assert vector.values[1].hex() == "0x0.0000000000001p-1022"
    assert EmbeddingVector.from_dict(vector.to_dict()).to_blob() == blob


def test_embedding_vector_does_not_autodetect_big_endian_or_float32():
    for blob, reason in (
        (struct.pack(">dd", 1.0, 0.0), "not unit length"),
        (struct.pack("<ff", 1.0, 0.0), "invalid binary64 payload"),
    ):
        with pytest.raises(EmbeddingValidationError, match=reason):
            EmbeddingVector.from_blob(space=SPACE, content_hash=CONTENT_HASH, blob=blob)
        with pytest.raises(EmbeddingValidationError):
            EmbeddingVector.from_dict(
                VECTOR.to_dict()
                | {"values_b64": base64.b64encode(blob).decode("ascii")}
            )


def test_embedding_vector_signed_zero_is_canonical_in_memory_but_rejected_on_wire():
    vector = replace(VECTOR, values=(1.0, -0.0))
    assert math.copysign(1.0, vector.values[1]) == 1.0
    assert vector.to_blob() == GOLDEN_BLOB
    negative_zero_blob = bytes.fromhex("000000000000f03f 0000000000000080")
    with pytest.raises(EmbeddingValidationError, match="noncanonical signed zero"):
        EmbeddingVector.from_blob(
            space=SPACE, content_hash=CONTENT_HASH, blob=negative_zero_blob
        )
    with pytest.raises(EmbeddingValidationError, match="noncanonical signed zero"):
        EmbeddingVector.from_dict(
            VECTOR.to_dict()
            | {"values_b64": base64.b64encode(negative_zero_blob).decode("ascii")}
        )


@pytest.mark.parametrize(
    "blob", [b"", GOLDEN_BLOB[:-1], GOLDEN_BLOB + b"\x00", bytearray(GOLDEN_BLOB)]
)
def test_embedding_vector_blob_rejects_wrong_length_or_type(blob):
    with pytest.raises(EmbeddingValidationError, match="invalid binary64 payload"):
        EmbeddingVector.from_blob(space=SPACE, content_hash=CONTENT_HASH, blob=blob)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 0.0, 0.5])
def test_embedding_vector_blob_decoding_checks_coordinate_and_norm(value):
    with pytest.raises(EmbeddingValidationError):
        EmbeddingVector.from_blob(
            space=SPACE, content_hash=CONTENT_HASH, blob=struct.pack("<dd", value, 0.0)
        )


def test_embedding_vector_base64_round_trip_matches_exact_v1_record():
    expected = {
        "schema_version": 1,
        "space": {
            "schema_version": 1,
            "provider": "local",
            "model": "sha256-expand",
            "version": "v1",
            "dimension": 2,
            "normalization": "l2-unit-v1",
        },
        "content_hash": CONTENT_HASH,
        "values_b64": GOLDEN_BASE64,
    }
    assert VECTOR.to_blob() == GOLDEN_BLOB
    assert VECTOR.to_dict() == expected
    assert SPACE.to_dict() == expected["space"]
    serialized = json.dumps(expected, separators=(",", ":"))
    decoded = EmbeddingVector.from_dict(json.loads(serialized))
    assert decoded == VECTOR
    assert json.dumps(decoded.to_dict(), separators=(",", ":")) == serialized


@pytest.mark.parametrize(
    "encoded",
    [
        GOLDEN_BASE64.rstrip("="),
        GOLDEN_BASE64 + "=",
        GOLDEN_BASE64[:-3] + "B==",
        " " + GOLDEN_BASE64[1:],
        "_" + GOLDEN_BASE64[1:],
        "\u00e9" + GOLDEN_BASE64[1:],
        GOLDEN_BASE64.encode("ascii"),
        "A" * len(GOLDEN_BASE64),
    ],
)
def test_embedding_vector_noncanonical_or_wrong_length_base64_is_rejected(encoded):
    with pytest.raises(EmbeddingValidationError):
        EmbeddingVector.from_dict(VECTOR.to_dict() | {"values_b64": encoded})


@pytest.mark.parametrize("schema_version", [0, 2, True, 1.0, "1"])
def test_embedding_records_unknown_or_noninteger_schema_is_rejected(schema_version):
    for record in (SPACE, VECTOR):
        with pytest.raises(EmbeddingValidationError, match="unsupported.*schema"):
            type(record).from_dict(
                record.to_dict() | {"schema_version": schema_version}
            )
    with pytest.raises(EmbeddingValidationError, match="unsupported.*schema"):
        EmbeddingVector.from_dict(
            VECTOR.to_dict()
            | {"space": SPACE.to_dict() | {"schema_version": schema_version}}
        )


@pytest.mark.parametrize("record", [SPACE, VECTOR])
def test_embedding_records_missing_and_extra_wire_fields_are_rejected(record):
    data = record.to_dict()
    for key in data:
        with pytest.raises(EmbeddingValidationError, match="invalid record fields"):
            type(record).from_dict({k: v for k, v in data.items() if k != key})
    with pytest.raises(EmbeddingValidationError, match="invalid record fields"):
        type(record).from_dict(data | {"extra": None})
    with pytest.raises(EmbeddingValidationError, match="invalid record fields"):
        type(record).from_dict(list(data.items()))


@pytest.mark.parametrize(
    "overrides",
    [
        {"provider": "private/model"},
        {"dimension": True},
        {"normalization": "unsupported"},
        {"extra": "not-permitted"},
    ],
)
def test_embedding_vector_rejects_malformed_nested_space_with_valid_payload(overrides):
    with pytest.raises(EmbeddingValidationError, match="invalid"):
        EmbeddingVector.from_dict(
            VECTOR.to_dict() | {"space": SPACE.to_dict() | overrides}
        )


def test_embedding_contract_repr_and_validation_errors_redact_payloads(caplog):
    sensitive_id = "private-model-identity"
    sensitive_hash = "b" * 64
    space = replace(SPACE, model=sensitive_id)
    vector = replace(VECTOR, space=space, content_hash=sensitive_hash)
    assert repr(space) == "EmbeddingSpace()"
    assert repr(vector) == "EmbeddingVector()"
    malformed_payload = "?" * len(GOLDEN_BASE64)
    failures = (
        (SPACE.from_dict, space.to_dict() | {"version": "PRIVATE SOURCE"}),
        (VECTOR.from_dict, vector.to_dict() | {"values_b64": malformed_payload}),
        (VECTOR.from_dict, vector.to_dict() | {"content_hash": "PRIVATE SOURCE"}),
    )
    for decode, data in failures:
        with pytest.raises(EmbeddingValidationError) as raised:
            decode(data)
        error = raised.value
        diagnostic = "".join(traceback.format_exception_only(error))
        for inner in (error.__cause__, error.__context__):
            if inner is not None:
                assert isinstance(inner, EmbeddingConfigurationError)
                diagnostic += repr(inner)
        assert all(
            marker not in diagnostic
            for marker in (
                sensitive_id,
                sensitive_hash,
                malformed_payload,
                "PRIVATE SOURCE",
            )
        )
    assert not caplog.records


def test_nested_space_decode_keeps_only_the_safe_explicit_configuration_cause():
    record = VECTOR.to_dict() | {"space": SPACE.to_dict() | {"model": "private/model"}}
    marker = "synthetic-caller-credential"
    try:
        raise RuntimeError(marker)
    except RuntimeError:
        with pytest.raises(EmbeddingValidationError) as raised:
            EmbeddingVector.from_dict(record)
    error = raised.value
    assert type(error) is EmbeddingValidationError
    assert str(error) == "invalid embedding space"
    assert repr(error) == "EmbeddingValidationError('invalid embedding space')"
    assert error.__context__ is None
    cause = error.__cause__
    assert type(cause) is EmbeddingConfigurationError
    assert str(cause) == "invalid model identifier"
    assert cause.__cause__ is cause.__context__ is None
    diagnostic = "".join(traceback.format_exception(error))
    assert "invalid model identifier" in diagnostic
    assert all(
        value not in diagnostic for value in (marker, "private/model", CONTENT_HASH)
    )


def test_space_decode_does_not_chain_configuration_errors_from_subclasses():
    class CustomSpace(EmbeddingSpace):
        def __post_init__(self):
            raise EmbeddingConfigurationError("synthetic-subclass-source") from (
                ValueError("synthetic-subclass-credential")
            )

    with pytest.raises(EmbeddingValidationError) as raised:
        CustomSpace.from_dict(SPACE.to_dict())
    error = raised.value
    assert error.__cause__ is error.__context__ is None
    diagnostic = str(error) + repr(error) + "".join(traceback.format_exception(error))
    assert "synthetic-subclass" not in diagnostic


def test_embedding_contract_import_executes_without_io_or_runtime_imports():
    code = """
import base64, binascii, dataclasses, importlib.util, math, re, struct, sys, typing

name = "monthasdevmind.knowledge.embedding_contract"
spec = importlib.util.find_spec(name)
assert spec is not None and spec.loader is not None
body = spec.loader.get_code(name)
module = importlib.util.module_from_spec(spec)
sys.modules[name] = module
events = []

def audit(event, args):
    if event == "open" or event.startswith(("os.", "socket.", "sqlite3.", "subprocess.")):
        events.append(event)

sys.addaudithook(audit)
exec(body, vars(module))
assert not events, events
assert "monthasdevmind.knowledge.embeddings" not in sys.modules
assert "monthasdevmind.knowledge.store" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert result.stderr == ""
