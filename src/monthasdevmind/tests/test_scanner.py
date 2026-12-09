from monthasdevmind.knowledge.scanner import RepositoryScanner


def test_scanner_finds_python_files(tmp_path):
    source_file = tmp_path / "example.py"
    source_file.write_text("print('Hello')")

    scanner = RepositoryScanner(str(tmp_path))

    result = scanner.scan()

    assert source_file in result


def test_scanner_ignores_excluded_directories(tmp_path):
    # Creiamo un file Python valido
    valid_file = tmp_path / "main.py"
    valid_file.write_text("print('Hello')")

    # Creiamo una directory che deve essere ignorata
    excluded_dir = tmp_path / ".venv"
    excluded_dir.mkdir()

    excluded_file = excluded_dir / "hidden.py"
    excluded_file.write_text("print('Ignore me')")

    # Eseguiamo la scansione
    scanner = RepositoryScanner(str(tmp_path))
    result = scanner.scan()

    # Verifichiamo il comportamento
    assert valid_file in result
    assert excluded_file not in result


def test_scanner_returns_metadata(tmp_path):
    source_file = tmp_path / "example.py"
    source_file.write_text("print('Hello')")

    scanner = RepositoryScanner(str(tmp_path))

    result = scanner.scan_with_metadata()

    assert len(result) == 1

    metadata = result[0]

    assert metadata.absolute_path == source_file
    assert metadata.relative_path.as_posix() == "example.py"
    assert metadata.extension == ".py"
    assert metadata.size_bytes == source_file.stat().st_size
    assert metadata.last_modified.tzinfo is not None
