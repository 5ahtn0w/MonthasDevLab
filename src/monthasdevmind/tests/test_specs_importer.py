"""F044 — importatore di specifiche: sezioni, normalizzazione, limiti, rifiuti dichiarati.

Ogni guardia è provata nei due versi: il file che deve essere rifiutato lo è, e accanto
c'è il file legittimo che deve passare.
"""

import json
import logging
import os
import unicodedata
from pathlib import Path

import pytest

from monthasdevmind.knowledge.policy import FileAccessPolicy
from monthasdevmind.knowledge.reader import ContentReader
from monthasdevmind.specs import importer as importer_module
from monthasdevmind.specs.importer import (
    ImportOptions,
    ImportReasonCode,
    SpecificationImporter,
)
from monthasdevmind.specs.models import (
    InvalidImportOptionsError,
    NoSpecificationsFoundError,
    SpecificationError,
    SpecificationSet,
)

SENTINEL = "TESTO-RISERVATO-4471"


def _markdown(text: str, **options):
    importer = SpecificationImporter(ImportOptions(**options))
    return importer.import_text(text, name="spec.md", format="markdown")


def _reasons(result: SpecificationSet) -> dict[str, str]:
    return {item.relative_path: item.reason_code for item in result.rejected}


# ── sezioni Markdown ─────────────────────────────────────────────────────────────────


def test_markdown_headings_nested_sections_have_paths_and_lines():
    document = _markdown("# A\n\nuno\n\n## B\n\ndue\ntre\n\n# C\n")
    paths = [section.section_path for section in document.sections]
    assert paths == [("A",), ("A", "B"), ("C",)]
    first, second, third = document.sections
    assert (first.heading_level, first.text) == (1, "\nuno")
    assert (first.ref.start_line, first.ref.end_line) == (1, 3)
    assert (second.ref.start_line, second.ref.end_line) == (5, 8)
    assert second.text.split("\n")[1] == "due"
    assert second.body_start_line + 1 == 7  # «due» è alla riga 7 del documento
    assert (third.ref.start_line, third.ref.end_line) == (10, 10)
    assert document.title == "A"


def test_markdown_level_jump_keeps_real_level_and_parent_path():
    document = _markdown("# A\n\n### C\n\ntesto\n\n## B\n")
    assert [(s.section_path, s.heading_level) for s in document.sections] == [
        (("A",), 1),
        (("A", "C"), 3),
        (("A", "B"), 2),
    ]


def test_markdown_heading_inside_code_fence_is_not_a_section():
    document = _markdown("# A\n\n```\n# finto\n```\n\n~~~~\n## finto\n~~~~\n\n## B\n")
    assert [s.section_path for s in document.sections] == [("A",), ("A", "B")]
    assert "# finto" in document.sections[0].text


def test_markdown_text_before_first_heading_is_a_preamble_section():
    document = _markdown("premessa\n\n# A\n")
    assert document.sections[0].section_path == ()
    assert document.sections[0].heading_level == 0
    assert document.sections[0].body_start_line == 1


@pytest.mark.parametrize("line", ["#senza spazio", "####### sette", "    # indentato"])
def test_markdown_non_headings_stay_in_the_body(line):
    document = _markdown(f"# A\n\n{line}\n")
    assert len(document.sections) == 1
    assert line.strip() in document.sections[0].text


def test_markdown_depth_over_limit_is_rejected_and_within_limit_passes():
    text = "# A\n## B\n### C\n"
    assert len(_markdown(text, max_section_depth=3).sections) == 3
    with pytest.raises(SpecificationError) as error:
        _markdown(text, max_section_depth=2)
    assert error.value.reason_code == ImportReasonCode.DEPTH_EXCEEDED


# ── normalizzazione, hash, identità ──────────────────────────────────────────────────


def test_normalization_crlf_cr_bom_and_nfc_give_the_same_document():
    plain = "# Città\n\nriga\n"
    decomposed = unicodedata.normalize("NFD", plain)
    variants = [
        plain.replace("\n", "\r\n"),
        plain.replace("\n", "\r"),
        "\ufeff" + plain,
        decomposed,
    ]
    assert decomposed != plain
    reference = _markdown(plain)
    for variant in variants:
        assert _markdown(variant) == reference
    assert reference.sections[0].section_path == ("Città",)


def test_hash_and_document_id_are_stable_and_path_distinguishes_identical_files():
    importer = SpecificationImporter()
    first = importer.import_text("# A\n", name="a/spec.md", format="markdown")
    again = importer.import_text("# A\n", name="a/spec.md", format="markdown")
    other = importer.import_text("# A\n", name="b/spec.md", format="markdown")
    assert first == again
    assert first.sha256 == other.sha256
    assert first.document_id != other.document_id
    assert first.document_id.startswith("DOC-") and len(first.document_id) == 16


def test_document_id_survives_an_edit_while_the_hash_changes():
    importer = SpecificationImporter()
    before = importer.import_text("# A\n", name="spec.md", format="markdown")
    after = importer.import_text("# A\n\nnuovo\n", name="spec.md", format="markdown")
    assert before.document_id == after.document_id
    assert before.sha256 != after.sha256


@pytest.mark.parametrize("name", ["", "/assoluto.md", "../fuori.md", "a\\b.md"])
def test_import_text_rejects_names_that_are_not_relative_posix(name):
    with pytest.raises(InvalidImportOptionsError):
        SpecificationImporter().import_text("x", name=name, format="text")


def test_import_text_unknown_format_is_unsupported():
    with pytest.raises(SpecificationError) as error:
        SpecificationImporter().import_text("x", name="a.docx", format="docx")
    assert error.value.reason_code == ImportReasonCode.UNSUPPORTED_FORMAT


# ── testo e JSON ─────────────────────────────────────────────────────────────────────


def test_plain_text_is_one_section():
    document = SpecificationImporter().import_text(
        "uno\ndue\n\n", name="note.txt", format="text"
    )
    (section,) = document.sections
    assert (section.section_path, section.heading_level) == ((), 0)
    assert (section.ref.start_line, section.ref.end_line) == (1, 2)
    assert document.title is None


def test_json_top_level_keys_become_sections_with_their_lines():
    text = (
        '{\n  "title": "Progetto",\n  "requisiti": [\n    "uno",\n    "due"\n  ]\n}\n'
    )
    document = SpecificationImporter().import_text(text, name="s.json", format="json")
    title, requirements = document.sections
    assert document.title == "Progetto"
    assert (title.section_path, title.text) == (("title",), "Progetto")
    assert (title.ref.start_line, title.ref.end_line) == (2, 2)
    assert (requirements.ref.start_line, requirements.ref.end_line) == (3, 6)
    assert json.loads(requirements.text) == ["uno", "due"]


def test_json_non_object_is_a_single_section():
    document = SpecificationImporter().import_text(
        '["a", "b"]', name="s.json", format="json"
    )
    assert [s.section_path for s in document.sections] == [()]


@pytest.mark.parametrize("text", ["{", '{"a": NaN}', '{"a": 1} x', ""])
def test_json_invalid_is_rejected(text):
    with pytest.raises(SpecificationError) as error:
        SpecificationImporter().import_text(text, name="s.json", format="json")
    assert error.value.reason_code == ImportReasonCode.INVALID_JSON


def test_json_too_deep_is_rejected_without_parsing_and_limit_depth_passes():
    importer = SpecificationImporter(ImportOptions(max_section_depth=3))
    ok = importer.import_text('{"a": [[1]]}', name="s.json", format="json")
    assert len(ok.sections) == 1
    with pytest.raises(SpecificationError) as error:
        importer.import_text('{"a": [[[1]]]}', name="s.json", format="json")
    assert error.value.reason_code == ImportReasonCode.DEPTH_EXCEEDED
    hostile = "[" * 100_000
    with pytest.raises(SpecificationError) as error:
        SpecificationImporter().import_text(hostile, name="s.json", format="json")
    assert error.value.reason_code == ImportReasonCode.DEPTH_EXCEEDED


def test_json_brackets_inside_strings_do_not_count_as_depth():
    importer = SpecificationImporter(ImportOptions(max_section_depth=1))
    document = importer.import_text('{"a": "[[[[\\"{{"}', name="s.json", format="json")
    assert document.sections[0].text == '[[[["{{'


# ── cartelle: rifiuti dichiarati ─────────────────────────────────────────────────────


def _spec_directory(root: Path) -> Path:
    specs = root / "specs"
    (specs / "sub").mkdir(parents=True)
    (specs / "b.md").write_text("# B\n\ntesto\n", encoding="utf-8")
    (specs / "a.txt").write_text("appunti\n", encoding="utf-8")
    (specs / "sub" / "c.json").write_text('{"k": 1}', encoding="utf-8")
    return specs


def test_directory_import_reads_supported_files_and_declares_the_others(tmp_path):
    specs = _spec_directory(tmp_path)
    (specs / "logo.png").write_bytes(b"\x89PNG\x00")
    (specs / "codice.py").write_text("x = 1\n", encoding="utf-8")
    (specs / ".env").write_text(f"TOKEN={SENTINEL}\n", encoding="utf-8")
    outside = tmp_path / "fuori.md"
    outside.write_text(f"# {SENTINEL}\n", encoding="utf-8")
    (specs / "link.md").symlink_to(outside)
    (specs / "interno.md").symlink_to(specs / "b.md")
    (specs / "rotto.md").symlink_to(tmp_path / "assente.md")
    (specs / ".git").mkdir()
    (specs / ".git" / "config.md").write_text("# no\n", encoding="utf-8")

    result = SpecificationImporter().import_path(specs)

    assert [d.relative_path for d in result.documents] == [
        "a.txt",
        "b.md",
        "sub/c.json",
    ]
    assert [d.format for d in result.documents] == ["text", "markdown", "json"]
    assert _reasons(result) == {
        ".env": "access_denied",
        ".git/": "access_denied",
        "codice.py": "unsupported_format",
        "interno.md": "access_denied",
        "link.md": "access_denied",
        "logo.png": "unsupported_format",
        "rotto.md": "access_denied",
    }
    assert result.complete is False
    assert SENTINEL not in json.dumps(result.to_json())


def test_clean_directory_is_complete(tmp_path):
    result = SpecificationImporter().import_path(_spec_directory(tmp_path))
    assert result.complete is True
    assert result.rejected == ()


def test_single_file_import_is_rooted_in_its_parent(tmp_path):
    specs = _spec_directory(tmp_path)
    result = SpecificationImporter().import_path(specs / "b.md")
    assert [d.relative_path for d in result.documents] == ["b.md"]
    assert result.complete is True


def test_import_is_idempotent_and_does_not_touch_the_sources(tmp_path):
    specs = _spec_directory(tmp_path)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in specs.rglob("*.*")}
    first = SpecificationImporter().import_path(specs)
    second = SpecificationImporter().import_path(specs)
    assert json.dumps(first.to_json()) == json.dumps(second.to_json())
    assert before == {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in specs.rglob("*.*")
    }


def test_specification_set_json_round_trip_is_lossless(tmp_path):
    specs = _spec_directory(tmp_path)
    (specs / "x.bin").write_bytes(b"\x00")
    result = SpecificationImporter().import_path(specs)
    restored = SpecificationSet.from_json(json.loads(json.dumps(result.to_json())))
    assert restored == result
    assert result.rejected


def test_binary_content_behind_a_supported_extension_is_denied(tmp_path):
    specs = _spec_directory(tmp_path)
    (specs / "finto.md").write_bytes(b"# titolo\x00binario")
    result = SpecificationImporter().import_path(specs)
    assert _reasons(result) == {"finto.md": "access_denied"}
    assert "b.md" in [d.relative_path for d in result.documents]


def test_invalid_utf8_is_a_decode_error(tmp_path):
    specs = _spec_directory(tmp_path)
    (specs / "latin.md").write_bytes("# città\n".encode("latin-1"))
    assert _reasons(SpecificationImporter().import_path(specs)) == {
        "latin.md": "decode_error"
    }


def test_file_over_the_size_limit_is_too_large_and_at_the_limit_passes(tmp_path):
    specs = tmp_path / "specs"
    specs.mkdir()
    (specs / "giusto.txt").write_text("a" * 100, encoding="utf-8")
    (specs / "grande.txt").write_text("a" * 101, encoding="utf-8")
    result = SpecificationImporter(ImportOptions(max_file_bytes=100)).import_path(specs)
    assert [d.relative_path for d in result.documents] == ["giusto.txt"]
    assert _reasons(result) == {"grande.txt": "too_large"}


def test_invalid_and_deep_json_files_are_rejected_with_their_reason(tmp_path):
    specs = _spec_directory(tmp_path)
    (specs / "rotto.json").write_text("{", encoding="utf-8")
    (specs / "profondo.json").write_text("[" * 50 + "]" * 50, encoding="utf-8")
    assert _reasons(SpecificationImporter().import_path(specs)) == {
        "profondo.json": "depth_exceeded",
        "rotto.json": "invalid_json",
    }


def test_max_files_rejects_the_rest_with_limit_reached(tmp_path):
    specs = _spec_directory(tmp_path)
    result = SpecificationImporter(ImportOptions(max_files=2)).import_path(specs)
    assert [d.relative_path for d in result.documents] == ["a.txt", "b.md"]
    assert _reasons(result) == {"sub/c.json": "limit_reached"}
    assert result.complete is False


def test_max_total_bytes_rejects_the_following_sources(tmp_path):
    specs = tmp_path / "specs"
    specs.mkdir()
    for name in ("a.txt", "b.txt", "c.txt"):
        (specs / name).write_text("x" * 60, encoding="utf-8")
    result = SpecificationImporter(ImportOptions(max_total_bytes=100)).import_path(
        specs
    )
    assert [d.relative_path for d in result.documents] == ["a.txt"]
    assert _reasons(result) == {"b.txt": "limit_reached", "c.txt": "limit_reached"}
    assert result.complete is False


def test_oversized_directory_stops_the_walk_and_is_incomplete(tmp_path, monkeypatch):
    specs = tmp_path / "specs"
    for folder in ("a", "b", "c"):
        (specs / folder).mkdir(parents=True)
        for index in range(600):
            (specs / folder / f"{index:04}.txt").write_text("x", encoding="utf-8")
    result = SpecificationImporter(ImportOptions(max_files=5)).import_path(specs)
    assert len(result.documents) == 5
    assert _reasons(result)["."] == "limit_reached"
    assert len(result.rejected) < 1300


def test_reader_errors_become_io_error_and_do_not_stop_the_others(tmp_path):
    specs = _spec_directory(tmp_path)

    class FlakyReader:
        def __init__(self, policy):
            self._real = ContentReader(policy=policy)

        def read(self, path):
            if path.name == "a.txt":
                raise OSError("disco")
            return self._real.read(path)

    result = SpecificationImporter(reader_factory=FlakyReader).import_path(specs)
    assert _reasons(result) == {"a.txt": "io_error"}
    assert len(result.documents) == 2


def test_reader_always_receives_a_policy_rooted_in_the_spec_directory(tmp_path):
    specs = _spec_directory(tmp_path)
    seen = []

    def factory(policy):
        seen.append(policy)
        return ContentReader(policy=policy)

    SpecificationImporter(reader_factory=factory).import_path(specs)
    SpecificationImporter(reader_factory=factory).import_path(specs / "b.md")
    assert len(seen) == 2
    assert all(isinstance(policy, FileAccessPolicy) for policy in seen)
    assert {policy.config.root for policy in seen} == {specs.resolve()}


def test_every_reason_code_is_produced(tmp_path):
    specs = tmp_path / "specs"
    specs.mkdir()
    (specs / "a.md").write_text("# ok\n", encoding="utf-8")
    (specs / "b.docx").write_text("x", encoding="utf-8")
    (specs / "c.md").write_bytes(b"\xff\xfe")
    (specs / "d.txt").write_text("x" * 5000, encoding="utf-8")
    (specs / "e.json").write_text("{", encoding="utf-8")
    (specs / "f.json").write_text("[" * 9 + "]" * 9, encoding="utf-8")
    (specs / ".env").write_text("X=1", encoding="utf-8")
    (specs / "g.md").write_text("# g\n", encoding="utf-8")
    (specs / "z.md").write_text("# z\n", encoding="utf-8")

    class Reader:
        def __init__(self, policy):
            self._real = ContentReader(policy=policy)

        def read(self, path):
            if path.name == "g.md":
                raise PermissionError("negato")
            return self._real.read(path)

    options = ImportOptions(max_file_bytes=4000, max_files=1)
    result = SpecificationImporter(options, reader_factory=Reader).import_path(specs)
    produced = set(_reasons(result).values())
    # con max_files=1 i file dopo il primo importato sono limit_reached: gli altri
    # motivi si ottengono alzando il limite
    wide = ImportOptions(max_file_bytes=4000)
    produced |= set(
        _reasons(
            SpecificationImporter(wide, reader_factory=Reader).import_path(specs)
        ).values()
    )
    assert produced == {code.value for code in ImportReasonCode}


# ── errori e riservatezza ────────────────────────────────────────────────────────────


def test_no_importable_file_raises_with_the_rejections(tmp_path):
    specs = tmp_path / "specs"
    specs.mkdir()
    (specs / "foto.png").write_bytes(b"x")
    with pytest.raises(NoSpecificationsFoundError) as error:
        SpecificationImporter().import_path(specs)
    assert error.value.reason_code == "no_specifications_found"
    assert [item.reason_code for item in error.value.rejected] == ["unsupported_format"]


def test_missing_source_error_has_no_absolute_path(tmp_path):
    missing = tmp_path / "riservata" / "specs"
    with pytest.raises(InvalidImportOptionsError) as error:
        SpecificationImporter().import_path(missing)
    assert isinstance(error.value, ValueError)
    assert str(tmp_path) not in str(error.value)
    assert "riservata" not in str(error.value)


@pytest.mark.parametrize(
    "options",
    [
        {"formats": (".docx",)},
        {"formats": ()},
        {"max_file_bytes": 0},
        {"max_total_bytes": -1},
        {"max_files": True},
        {"max_section_depth": 0},
        {"max_section_depth": 65},
        {"follow_symlinks": True},
    ],
)
def test_invalid_options_are_rejected(options):
    with pytest.raises(InvalidImportOptionsError):
        ImportOptions(**options)


def test_formats_option_restricts_the_whitelist(tmp_path):
    specs = _spec_directory(tmp_path)
    result = SpecificationImporter(ImportOptions(formats=(".md",))).import_path(specs)
    assert [d.relative_path for d in result.documents] == ["b.md"]
    assert set(_reasons(result).values()) == {"unsupported_format"}


def test_log_carries_counts_and_reasons_but_never_content(tmp_path, caplog):
    specs = _spec_directory(tmp_path)
    (specs / "segreto.md").write_text(f"# {SENTINEL}\n\n{SENTINEL}\n", encoding="utf-8")
    (specs / "x.png").write_bytes(b"x")
    with caplog.at_level(logging.DEBUG, logger="monthasdevmind"):
        SpecificationImporter().import_path(specs)
    events = [record for record in caplog.records if record.name.endswith("specs")]
    completed = next(r for r in events if r.getMessage() == "specs_import_completed")
    assert completed.fields["documents"] == 4
    assert completed.fields["reasons"] == "unsupported_format=1"
    dumped = " ".join(str(vars(record)) for record in events)
    assert SENTINEL not in dumped
    assert str(tmp_path) not in dumped


def test_document_id_collision_gets_a_stable_suffix(tmp_path, monkeypatch):
    specs = _spec_directory(tmp_path)
    monkeypatch.setattr(importer_module, "_document_id", lambda _path: "DOC-fisso")
    result = SpecificationImporter().import_path(specs)
    assert [d.document_id for d in result.documents] == [
        "DOC-fisso",
        "DOC-fisso-2",
        "DOC-fisso-3",
    ]
    for document in result.documents:
        assert {s.ref.document_id for s in document.sections} == {document.document_id}


def test_importing_the_module_has_no_side_effects_and_no_network():
    source = Path(importer_module.__file__).read_text(encoding="utf-8")
    for forbidden in ("socket", "urllib", "http.client", "subprocess", "shell=True"):
        assert forbidden not in source
    assert os.path.basename(importer_module.__file__) == "importer.py"
