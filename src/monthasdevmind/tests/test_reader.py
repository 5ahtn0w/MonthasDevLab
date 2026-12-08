import pytest

from monthasdevmind.knowledge.reader import ContentReader
from monthasdevmind.knowledge.scanner import RepositoryScanner


def test_reader_valid_python_file_returns_content(tmp_path):
    file_path = tmp_path / "example.py"
    file_path.write_bytes(b"print('Hello')\n")

    assert ContentReader().read(file_path) == "print('Hello')\n"


def test_reader_markdown_file_returns_content(tmp_path):
    file_path = tmp_path / "README.md"
    file_path.write_bytes(b"# Titolo\n\ntesto\n")

    assert ContentReader().read(file_path) == "# Titolo\n\ntesto\n"


def test_reader_empty_file_returns_empty_string(tmp_path):
    file_path = tmp_path / "empty.py"
    file_path.write_bytes(b"")

    assert ContentReader().read(file_path) == ""


def test_reader_unicode_content_roundtrips_byte_for_byte(tmp_path):
    original = "àèìòù — 日本語 🚀\n"
    file_path = tmp_path / "unicode.md"
    file_path.write_bytes(original.encode("utf-8"))

    result = ContentReader().read(file_path)

    assert result == original
    assert result.encode("utf-8") == file_path.read_bytes()


def test_reader_missing_file_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        ContentReader().read(tmp_path / "missing.py")


def test_reader_directory_raises_is_a_directory(tmp_path):
    with pytest.raises(IsADirectoryError):
        ContentReader().read(tmp_path)


def test_reader_invalid_utf8_raises_unicode_decode_error(tmp_path):
    file_path = tmp_path / "invalid.py"
    file_path.write_bytes(b"valid\xff\xfeinvalid")

    with pytest.raises(UnicodeDecodeError):
        ContentReader().read(file_path)


def test_reader_preserves_newlines_trailing_spaces_and_bom(tmp_path):
    raw = b"\xef\xbb\xbfline1\r\nline2\nline3  \r\n\n  "
    file_path = tmp_path / "mixed.py"
    file_path.write_bytes(raw)

    result = ContentReader().read(file_path)

    assert result == "\ufeffline1\r\nline2\nline3  \r\n\n  "


def test_reader_does_not_modify_file(tmp_path):
    file_path = tmp_path / "stable.py"
    file_path.write_bytes(b"x = 1\r\n")
    before = file_path.stat().st_mtime_ns

    ContentReader().read(file_path)

    assert file_path.read_bytes() == b"x = 1\r\n"
    assert file_path.stat().st_mtime_ns == before


def test_reader_does_not_execute_file_content(tmp_path):
    marker = tmp_path / "marker.txt"
    file_path = tmp_path / "evil.py"
    file_path.write_text(
        f"open({str(marker)!r}, 'w').write('executed')\n", encoding="utf-8"
    )

    ContentReader().read(file_path)

    assert not marker.exists()


def test_reader_is_reusable_across_files(tmp_path):
    first = tmp_path / "a.py"
    second = tmp_path / "b.py"
    first.write_text("a", encoding="utf-8")
    second.write_text("b", encoding="utf-8")
    reader = ContentReader()

    assert reader.read(first) == "a"
    assert reader.read(second) == "b"
    assert reader.read(first) == "a"


def test_reader_reads_files_found_by_scanner(tmp_path):
    file_path = tmp_path / "main.py"
    file_path.write_text("ok", encoding="utf-8")

    scanned = RepositoryScanner(str(tmp_path)).scan()

    assert [ContentReader().read(path) for path in scanned] == ["ok"]
