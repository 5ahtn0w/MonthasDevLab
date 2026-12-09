"""Fingerprint deterministico della policy di idoneità (F005, decisione A9).

Il fingerprint ha la forma ``p1:<SHA-256 esadecimale minuscolo>`` ed è calcolato
sul JSON canonico di tutti i valori che influenzano l'idoneità dei file: la
configurazione di ``PolicyConfig``, le esclusioni predefinite effettive e i
valori di ``RepositoryScanner``. Le collezioni non ordinate sono ordinate; le
regole ``extra_rules`` mantengono l'ordine originale perché il primo match
determina il codice motivo (le ripetizioni successive sono ridondanti e sono
scartate).

Sono esclusi la radice del repository, i timestamp e ogni valore dell'ambiente:
solo il digest esce da questo modulo. Il fingerprint è prudente: configurazioni
equivalenti solo per il confronto di maiuscole/minuscole dei pattern producono
digest diversi (si richiede un nuovo baseline, mai un falso risultato).

Limite noto (D6): una modifica al solo codice di valutazione non cambia il
fingerprint; in tal caso va incrementata ``ELIGIBILITY_RULES_VERSION``.
"""

import hashlib
import json
from collections.abc import Iterable
from typing import Any

from monthasdevmind.knowledge.policy import (
    DEFAULT_EXCLUDED_DIRECTORIES,
    DEFAULT_SENSITIVE_FILE_PATTERNS,
    ConfigurationError,
    ExclusionRule,
    FileAccessPolicy,
    RuleScope,
    SymlinkPolicy,
)
from monthasdevmind.knowledge.scanner import RepositoryScanner

ALGORITHM_VERSION = 1
ELIGIBILITY_RULES_VERSION = 1
FINGERPRINT_PREFIX = f"p{ALGORITHM_VERSION}:"

_FORBIDDEN_NAME_CHARS = "/\\\x00"


def _strings(value: object, name: str) -> list[str]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        raise ConfigurationError(f"{name} deve essere una collezione di stringhe")
    items = list(value)
    if not all(isinstance(item, str) for item in items):
        raise ConfigurationError(f"{name} deve contenere solo stringhe")
    return sorted(set(items))


def _extensions(value: object, name: str) -> list[str]:
    items = _strings(value, name)
    for item in items:
        if (
            len(item) < 2
            or not item.startswith(".")
            or any(char in item for char in _FORBIDDEN_NAME_CHARS)
        ):
            raise ConfigurationError(f"{name}: estensioni nel formato '.ext'")
    return items


def _directory_names(value: object, name: str) -> list[str]:
    items = _strings(value, name)
    for item in items:
        if not item.strip() or any(char in item for char in _FORBIDDEN_NAME_CHARS):
            raise ConfigurationError(f"{name}: nomi di directory non validi")
    return items


def _positive_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ConfigurationError(f"{name} deve essere un intero > 0")
    return value


def _rules(value: object) -> list[dict[str, str]]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        raise ConfigurationError("extra_rules deve essere una collezione")
    rules: list[dict[str, str]] = []
    for rule in value:
        if not isinstance(rule, ExclusionRule):
            raise ConfigurationError("extra_rules deve contenere ExclusionRule")
        if not isinstance(rule.pattern, str) or not rule.pattern.strip():
            raise ConfigurationError("pattern di una regola non valido")
        if not isinstance(rule.scope, RuleScope):
            raise ConfigurationError("scope di una regola non valido")
        if not isinstance(rule.reason_code, str) or not rule.reason_code.strip():
            raise ConfigurationError("reason_code di una regola non valido")
        entry = {
            "pattern": rule.pattern,
            "scope": rule.scope.value,
            "reason_code": str(rule.reason_code),
        }
        if entry not in rules:
            rules.append(entry)
    return rules


def _canonical_json(
    policy: FileAccessPolicy,
    supported_extensions: Iterable[str] | None,
    excluded_directories: Iterable[str] | None,
) -> str:
    if not isinstance(policy, FileAccessPolicy):
        raise TypeError("policy deve essere una FileAccessPolicy")
    config = policy.config

    if not isinstance(config.symlink_policy, SymlinkPolicy):
        raise ConfigurationError("symlink_policy deve essere un SymlinkPolicy")
    if not isinstance(config.case_sensitive, bool):
        raise ConfigurationError("case_sensitive deve essere un bool")

    weakened = _strings(config.weakened_defaults, "weakened_defaults")
    known = DEFAULT_EXCLUDED_DIRECTORIES | DEFAULT_SENSITIVE_FILE_PATTERNS
    if not set(weakened) <= known:
        raise ConfigurationError("weakened_defaults contiene pattern non predefiniti")

    if supported_extensions is None:
        supported_extensions = RepositoryScanner.SUPPORTED_EXTENSIONS
    if excluded_directories is None:
        excluded_directories = RepositoryScanner.EXCLUDED_DIRS

    material: dict[str, Any] = {
        "algorithm_version": ALGORITHM_VERSION,
        "eligibility_rules_version": ELIGIBILITY_RULES_VERSION,
        "policy": {
            "max_file_size_bytes": _positive_int(
                config.max_file_size_bytes, "max_file_size_bytes"
            ),
            "binary_probe_bytes": _positive_int(
                config.binary_probe_bytes, "binary_probe_bytes"
            ),
            "symlink_policy": config.symlink_policy.value,
            "case_sensitive": config.case_sensitive,
            "binary_extensions": _extensions(
                config.binary_extensions, "binary_extensions"
            ),
            "weakened_defaults": weakened,
            "default_excluded_directories": sorted(
                DEFAULT_EXCLUDED_DIRECTORIES - set(weakened)
            ),
            "default_sensitive_patterns": sorted(
                DEFAULT_SENSITIVE_FILE_PATTERNS - set(weakened)
            ),
            "extra_rules": _rules(config.extra_rules),
        },
        "scanner": {
            "supported_extensions": _extensions(
                supported_extensions, "supported_extensions"
            ),
            "excluded_directories": _directory_names(
                excluded_directories, "excluded_directories"
            ),
        },
    }
    return json.dumps(
        material, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )


def policy_fingerprint(
    policy: FileAccessPolicy,
    *,
    supported_extensions: Iterable[str] | None = None,
    excluded_directories: Iterable[str] | None = None,
) -> str:
    """Restituisce ``p1:<SHA-256>`` della policy di idoneità effettiva.

    ``supported_extensions`` ed ``excluded_directories`` valgono per default i
    valori correnti di ``RepositoryScanner.SUPPORTED_EXTENSIONS`` ed
    ``EXCLUDED_DIRS``, letti a ogni chiamata.

    Raises:
        TypeError: ``policy`` non è una ``FileAccessPolicy``.
        ConfigurationError: un valore di configurazione non è supportato.
    """
    canonical = _canonical_json(policy, supported_extensions, excluded_directories)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"{FINGERPRINT_PREFIX}{digest}"
