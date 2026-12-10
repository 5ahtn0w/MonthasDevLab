"""Strict, immutable JSON-object metadata for F008."""

from __future__ import annotations

import json
import math
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import cast

from ._validation import utf8
from .errors import InvalidPublicationError, StoreLimitError, _without_implicit_context

type JSONValue = (
    None | bool | int | float | str | list[JSONValue] | dict[str, JSONValue]
)
type FrozenJSONValue = (
    None | bool | int | float | str | tuple[FrozenJSONValue, ...] | FrozenJSONObject
)

_MAX_BYTES = 16 * 1024
_MAX_DEPTH = 16
_MAX_NODES = 1024


@dataclass(frozen=True, slots=True, repr=False, eq=False, init=False)
class FrozenJSONObject(Mapping[str, FrozenJSONValue]):
    """Copy a JSON object, counting the root as depth one and values as nodes."""

    _data: Mapping[str, FrozenJSONValue]

    @_without_implicit_context
    def __init__(self, value: dict[str, JSONValue]) -> None:
        if type(value) is not dict:
            raise InvalidPublicationError()
        frozen = cast(FrozenJSONObject, self._freeze(value, 1, [0], set()))
        if len(utf8(frozen.to_json())) > _MAX_BYTES:
            raise StoreLimitError()
        object.__setattr__(self, "_data", frozen._data)

    @classmethod
    def _freeze(
        cls, value: object, depth: int, count: list[int], ancestors: set[int]
    ) -> FrozenJSONValue:
        count[0] += 1
        if id(value) in ancestors:
            raise InvalidPublicationError()
        if depth > _MAX_DEPTH or count[0] > _MAX_NODES:
            raise StoreLimitError()
        if type(value) is dict or type(value) is list:
            ancestors.add(id(value))
            try:
                if type(value) is list:
                    return tuple(
                        cls._freeze(child, depth + 1, count, ancestors)
                        for child in value
                    )
                copied = {}
                for key, child in value.items():
                    _string(key)
                    copied[key] = cls._freeze(child, depth + 1, count, ancestors)
                result = object.__new__(cls)
                object.__setattr__(result, "_data", MappingProxyType(copied))
                return result
            finally:
                ancestors.remove(id(value))
        if value is None or type(value) is bool:
            return value
        if type(value) is int:
            if value.bit_length() > _MAX_BYTES * 4:
                raise StoreLimitError()
            return value
        if type(value) is float and math.isfinite(value):
            return value
        if type(value) is str:
            _string(value)
            return value
        raise InvalidPublicationError()

    def __getitem__(self, key: str) -> FrozenJSONValue:
        return self._data[key]

    def __iter__(self) -> Iterator[str]:
        return iter(sorted(self._data))

    def __len__(self) -> int:
        return len(self._data)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, FrozenJSONObject):
            return NotImplemented
        return self.to_json() == other.to_json()

    def __repr__(self) -> str:
        return "FrozenJSONObject()"

    def to_dict(self) -> dict[str, JSONValue]:
        """Return an independent, mutable JSON-compatible copy."""
        return {key: _thaw(self[key]) for key in self}

    def to_json(self) -> str:
        """Return canonical JSON: sorted keys, compact, with UTF-8 text unchanged."""
        return _encode(self)

    @classmethod
    @_without_implicit_context
    def from_json(cls, value: str) -> FrozenJSONObject:
        """Decode a JSON object without accepting duplicate keys or nonfinite numbers."""
        if type(value) is not str:
            raise InvalidPublicationError()
        too_deep = False
        try:
            decoded = json.loads(
                value, object_pairs_hook=_unique_pairs, parse_int=_decode_integer
            )
        except json.JSONDecodeError:
            decoded = None
        except RecursionError:
            decoded = None
            too_deep = True
        # Do not expose JSONDecodeError.doc in exception diagnostics.
        if too_deep:
            raise StoreLimitError()
        return cls(decoded)


def freeze_metadata(value: FrozenJSONObject) -> FrozenJSONObject:
    if type(value) is FrozenJSONObject:
        return value
    return FrozenJSONObject(value)


def _string(value: str) -> None:
    if type(value) is not str:
        raise InvalidPublicationError()
    if len(value) > _MAX_BYTES or len(utf8(value)) > _MAX_BYTES:
        raise StoreLimitError()


def _unique_pairs(pairs: list[tuple[str, JSONValue]]) -> dict[str, JSONValue]:
    result: dict[str, JSONValue] = {}
    for key, value in pairs:
        if key in result:
            raise InvalidPublicationError()
        result[key] = value
    return result


def _decode_integer(value: str) -> int:
    if len(value) > _MAX_BYTES:
        raise StoreLimitError()
    return int(Decimal(value))


def _encode(value: FrozenJSONValue) -> str:
    if isinstance(value, FrozenJSONObject):
        return (
            "{"
            + ",".join(
                f"{json.dumps(key, ensure_ascii=False)}:{_encode(value[key])}"
                for key in value
            )
            + "}"
        )
    if isinstance(value, tuple):
        return "[" + ",".join(map(_encode, value)) + "]"
    if type(value) is int:
        # The JSON byte budget, not CPython's int-to-string digit limit, bounds integers.
        return str(Decimal(value))
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _thaw(value: FrozenJSONValue) -> JSONValue:
    if isinstance(value, FrozenJSONObject):
        return value.to_dict()
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value
