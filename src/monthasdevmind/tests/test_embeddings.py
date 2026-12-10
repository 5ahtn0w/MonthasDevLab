import hashlib
import math
import subprocess
import sys
import traceback
from collections.abc import Sequence
from dataclasses import replace

import pytest

from monthasdevmind.knowledge.chunking.code import CodeAwareChunker
from monthasdevmind.knowledge.chunking.text import TextChunker
from monthasdevmind.knowledge.embeddings import (
    DeterministicHashProvider,
    EmbeddingCancelledError,
    EmbeddingConfigurationError,
    EmbeddingInputError,
    EmbeddingLimitError,
    EmbeddingProvider,
    EmbeddingProviderError,
    EmbeddingSpace,
    EmbeddingTimeoutError,
    EmbeddingUnavailableError,
    EmbeddingValidationError,
    ProviderRegistry,
)

SPACE = EmbeddingSpace(provider="fake", model="testing", version="v1", dimension=2)
UNIT = (1.0, 0.0)
MIB = 1024**2


class FakeProvider(EmbeddingProvider):
    def __init__(self, **kwargs):
        super().__init__(**({"space": SPACE} | kwargs))
        self.calls = []
        self.response = None
        self.fail_on_call = None
        self.failure = None
        self.values = (1.0,) + (0.0,) * (self.space.dimension - 1)

    def _embed_batch(self, texts, /, *, content_hashes, timeout_seconds):
        self.calls.append((texts, content_hashes, timeout_seconds))
        if len(self.calls) == self.fail_on_call:
            raise self.failure
        if self.response is not None:
            return self.response
        return tuple((index, self.values) for index in range(len(texts)))


@pytest.mark.parametrize(
    ("dimension", "text", "golden"),
    [
        (1, "", "000000000000f0bf"),
        (
            8,
            "cafe\u0301",
            (
                "3c42170aed62d83f64899bf3fe30d43f6828c0de7e3acbbfcc76a7b13e2ae0bf"
                "40c26d600401a83f44c9f0ed4259d6bfd0b8a0760d43c43f1242afd0f8b0e13f"
            ),
        ),
        (
            9,
            '\ufeffprint("hi")\r\n',
            (
                "5a295985da1ce33f60194f5f882bb5bff46e845133ffd4bf88e14e3ab6e7c7bf"
                "20d1c8c9fa72e03fc0443795f44bd73f908a3b9f1c18c0bf00222e7b4dda62bf"
                "98e980336941d23f"
            ),
        ),
        (
            256,
            "caf\u00e9\r\n",
            "6ce1df75a064e66fa3663a522943657f22c50380285544f4413f6345e93cb358",
        ),
    ],
)
def test_hash_provider_matches_independent_golden_binary64(dimension, text, golden):
    # Fixtures use a high-precision Decimal norm and ties-to-even rounding.
    (vector,) = DeterministicHashProvider(dimension=dimension).embed_texts((text,))
    blob = vector.to_blob()
    assert len(blob) == 8 * dimension
    assert (
        hashlib.sha256(blob).hexdigest() if dimension == 256 else blob.hex()
    ) == golden
    assert vector.content_hash == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert abs(math.fsum(v * v for v in vector.values) - 1.0) <= 1e-12


def test_hash_provider_is_repeatable_and_preserves_exact_text_and_duplicates():
    texts = [
        "",
        "caf\u00e9",
        "cafe\u0301",
        "\ufeffcaf\u00e9",
        "a\r\n",
        "a\n",
        "a\n",
        " a\n",
    ]
    provider = DeterministicHashProvider()
    assert provider.space.identity == (
        "local",
        "sha256-expand",
        "v1",
        256,
        "l2-unit-v1",
    )
    vectors = provider.embed_texts(texts)
    assert vectors == provider.embed_texts(texts)
    assert vectors == DeterministicHashProvider(batch_size=1).embed_texts(texts)
    assert [v.content_hash for v in vectors] == [
        hashlib.sha256(text.encode("utf-8")).hexdigest() for text in texts
    ]
    assert vectors[5] == vectors[6]
    assert len({v.to_blob() for v in vectors}) == 7


@pytest.mark.parametrize("batch_size", [1, 32, 64])
def test_provider_batches_are_contiguous_sequential_and_not_deduplicated(batch_size):
    texts = tuple(f"text {i % 5}" for i in range(129))
    provider = FakeProvider(batch_size=batch_size)
    vectors = provider.embed_texts(texts)
    assert [call[0] for call in provider.calls] == [
        texts[start : start + batch_size] for start in range(0, len(texts), batch_size)
    ]
    assert all(call[2] is None for call in provider.calls)
    assert [v.content_hash for v in vectors] == [
        digest for _, digests, _ in provider.calls for digest in digests
    ]
    assert len(vectors) == len(texts)
    assert all(v.space is SPACE for v in vectors)


def test_provider_empty_sequence_does_not_dispatch_but_empty_text_does():
    provider = FakeProvider()
    assert provider.embed_texts(()) == []
    assert provider.calls == []
    (vector,) = provider.embed_texts([""])
    assert provider.calls == [(("",), (hashlib.sha256(b"").hexdigest(),), None)]
    assert vector.values == UNIT


@pytest.mark.parametrize(
    "texts", ["text", b"text", iter(("text",)), {"text"}, ["ok", 1]]
)
def test_provider_invalid_sequences_or_items_fail_before_dispatch(texts):
    provider = FakeProvider(batch_size=1)
    with pytest.raises(EmbeddingInputError):
        provider.embed_texts(texts)
    assert provider.calls == []


def test_provider_preflight_rejects_later_surrogates_without_leaking_text():
    provider = FakeProvider(batch_size=1)
    with pytest.raises(EmbeddingInputError, match="not valid UTF-8") as raised:
        provider.embed_texts(["valid", "private\ud800"])
    assert raised.value.__cause__ is raised.value.__context__ is None
    assert provider.calls == []


def test_provider_redacts_errors_from_input_sequence():
    class BrokenSequence(Sequence):
        def __len__(self):
            return 1

        def __getitem__(self, index):
            raise ValueError("private input")

    provider = FakeProvider()
    with pytest.raises(EmbeddingInputError, match="could not read") as raised:
        provider.embed_texts(BrokenSequence())
    assert raised.value.__cause__ is raised.value.__context__ is None
    assert "private input" not in str(raised.value)
    assert provider.calls == []


@pytest.mark.parametrize("batch_size", [0, 65, -1, True, 1.0])
def test_provider_invalid_batch_sizes_are_configuration_errors(batch_size):
    with pytest.raises(EmbeddingConfigurationError, match="batch size"):
        DeterministicHashProvider(batch_size=batch_size)


@pytest.mark.parametrize("dimension", [0, 2049, True, 2.0])
def test_hash_provider_invalid_dimensions_are_configuration_errors(dimension):
    with pytest.raises(EmbeddingConfigurationError, match="dimension"):
        DeterministicHashProvider(dimension=dimension)


@pytest.mark.parametrize(
    "timeout", [0, -1, 30.001, True, float("nan"), float("inf"), "1"]
)
def test_provider_invalid_timeout_is_a_configuration_error(timeout):
    with pytest.raises(EmbeddingConfigurationError, match="batch timeout"):
        FakeProvider(batch_timeout_seconds=timeout)


@pytest.mark.parametrize(
    "response",
    [
        (),
        ((0, UNIT),),
        ((0, UNIT), (1, UNIT), (2, UNIT)),
        [(0, UNIT), (1, UNIT)],
        ((1, UNIT), (0, UNIT)),
        ((0, UNIT), (0, UNIT)),
        ((0, UNIT), (2, UNIT)),
        ((0, UNIT), (-1, UNIT)),
        ((0, UNIT), (True, UNIT)),
        ((0, UNIT), (1.0, UNIT)),
        ((0, UNIT), (1,)),
    ],
)
def test_provider_malformed_indexed_responses_are_rejected(response):
    provider = FakeProvider()
    provider.response = response
    with pytest.raises(EmbeddingValidationError, match="batch response"):
        provider.embed_texts(["one", "two"])
    assert len(provider.calls) == 1


@pytest.mark.parametrize(
    "values",
    [
        (float("nan"), 0.0),
        (float("inf"), 0.0),
        (-float("inf"), 0.0),
        (0.0, 0.0),
        (0.5, 0.5),
        (1.0,),
    ],
)
def test_provider_malformed_vectors_are_rejected(values):
    provider = FakeProvider()
    provider.response = ((0, values),)
    with pytest.raises(EmbeddingValidationError):
        provider.embed_texts(["one"])


def test_provider_item_limit_is_inclusive_and_checked_before_dispatch():
    provider = FakeProvider()
    assert len(provider.embed_texts(["x"] * 256)) == 256
    provider.calls.clear()
    with pytest.raises(EmbeddingLimitError, match="too many"):
        provider.embed_texts(["x"] * 257)
    assert provider.calls == []


def test_provider_utf8_limits_are_inclusive_and_count_duplicates():
    provider = FakeProvider(batch_size=1)
    item = "\U0001f680" * MIB
    assert len(provider.embed_texts([item, item])) == 2
    assert len(provider.calls) == 2
    provider.calls.clear()
    with pytest.raises(EmbeddingLimitError, match="input item limit"):
        provider.embed_texts(["valid", item + "x"])
    with pytest.raises(EmbeddingLimitError, match="input byte limit"):
        provider.embed_texts([item, item, "x"])
    with pytest.raises(EmbeddingLimitError, match="input item limit"):
        provider.embed_texts(["x" * (4 * MIB + 1)])
    assert provider.calls == []


def test_provider_output_limit_accepts_two_mib_and_rejects_more_before_dispatch():
    provider = FakeProvider(space=replace(SPACE, dimension=2048))
    vectors = provider.embed_texts(["x"] * 128)
    assert sum(len(v.to_blob()) for v in vectors) == 2 * MIB
    provider.calls.clear()
    with pytest.raises(EmbeddingLimitError, match="output limit"):
        provider.embed_texts(["x"] * 129)
    assert provider.calls == []


@pytest.mark.parametrize(
    ("failure", "expected_type"),
    [
        (RuntimeError, EmbeddingProviderError),
        (EmbeddingProviderError, EmbeddingProviderError),
        (TimeoutError, EmbeddingTimeoutError),
        (EmbeddingTimeoutError, EmbeddingTimeoutError),
        (EmbeddingCancelledError, EmbeddingCancelledError),
        (EmbeddingUnavailableError, EmbeddingUnavailableError),
    ],
)
def test_provider_late_batch_error_is_redacted_and_not_retried(
    failure, expected_type, caplog
):
    provider = FakeProvider(batch_size=1, batch_timeout_seconds=30.0)
    provider.fail_on_call = 2
    provider.failure = failure("private credential")
    provider.failure.__cause__ = ValueError("private path")
    texts = ["first", "private source", "never dispatched"]
    with pytest.raises(expected_type) as raised:
        provider.embed_texts(texts)
    error = raised.value
    assert type(error) is expected_type
    assert error.__cause__ is error.__context__ is None
    assert "private" not in "".join(traceback.format_exception(error))
    assert [call[0] for call in provider.calls] == [("first",), ("private source",)]
    assert [call[2] for call in provider.calls] == [30.0, 30.0]
    assert not caplog.records


def test_registry_requires_explicit_registration_and_exact_full_space():
    registry = ProviderRegistry()
    provider = FakeProvider()
    with pytest.raises(EmbeddingConfigurationError, match="not registered"):
        registry.resolve(SPACE)
    registry.register(provider)
    assert registry.resolve(replace(SPACE)) is provider
    for overrides in (
        {"provider": "unknown"},
        {"model": "unknown"},
        {"version": "v2"},
        {"dimension": 3},
    ):
        space = replace(SPACE, **overrides)
        with pytest.raises(EmbeddingConfigurationError, match="not registered"):
            registry.resolve(space)
        other = FakeProvider(space=space)
        registry.register(other)
        assert registry.resolve(space) is other
    with pytest.raises(EmbeddingConfigurationError, match="already registered"):
        registry.register(FakeProvider(batch_size=1))
    assert registry.resolve(SPACE) is provider
    with pytest.raises(EmbeddingConfigurationError, match="invalid embedding provider"):
        registry.register(object())
    with pytest.raises(EmbeddingConfigurationError, match="invalid provider space"):
        registry.resolve(SPACE.identity)


def test_hash_provider_matches_f006_and_f007_exact_chunk_digests():
    text = '\ufeffdef greet():\r\n    return "caf\u00e9"\r\n'
    plain = TextChunker(chunk_size=24, overlap=3).chunk_text(text, "example.py")
    code_result = CodeAwareChunker(chunk_size=64, overlap=3).chunk_text(
        text, "example.py"
    )
    code = [item.chunk for item in code_result.chunks]
    chunks = [*plain, *code]
    vectors = DeterministicHashProvider(dimension=9).embed_texts(
        [chunk.content for chunk in chunks]
    )
    assert plain and code
    assert any("\ufeff" in chunk.content for chunk in code)
    assert [v.content_hash for v in vectors] == [chunk.content_hash for chunk in chunks]


def test_embeddings_import_and_local_execution_do_not_perform_io():
    code = """
import abc, collections.abc, hashlib, importlib.util, itertools, math, struct, sys, typing
import monthasdevmind.knowledge.embedding_contract

name = "monthasdevmind.knowledge.embeddings"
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
provider = module.DeterministicHashProvider()
registry = module.ProviderRegistry()
registry.register(provider)
assert len(registry.resolve(provider.space).embed_texts(["", "text"])) == 2
assert not events, events
assert "monthasdevmind.knowledge.store" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert result.stderr == ""
