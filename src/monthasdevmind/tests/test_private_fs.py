"""File e cartelle private: stesso significato su POSIX e su Windows, provato nei due versi."""

import os
import subprocess

import pytest

from monthasdevmind.cli_autonomy import _split_command
from monthasdevmind.private_fs import (
    is_private,
    make_private,
    open_private,
    private_dir,
    writable_by_others,
)

_FLAGS = os.O_WRONLY | os.O_CREAT


def _open_to_everyone(path):
    """Rende il file scrivibile da chiunque, con lo strumento del sistema."""
    if os.name == "nt":
        subprocess.run(
            ["icacls", str(path), "/grant", "*S-1-1-0:(M)"],
            check=True,
            capture_output=True,
        )
    else:
        path.chmod(0o666)


def test_new_directory_is_private_and_parents_are_created(tmp_path):
    target = tmp_path / "a" / "b" / "stato"
    private_dir(target)
    assert target.is_dir() and is_private(target)
    private_dir(target)  # una seconda chiamata non è un errore
    assert is_private(target)


def test_existing_directory_is_never_modified(tmp_path):
    target = tmp_path / "comune"
    target.mkdir(mode=0o755)
    private_dir(target)
    assert not is_private(target)


def test_file_inside_a_private_directory_is_private(tmp_path):
    target = tmp_path / "stato"
    private_dir(target)
    (target / "dato.txt").write_text("x", encoding="utf-8")
    if os.name == "nt":  # su POSIX decide la modalità del file, non la cartella
        assert is_private(target / "dato.txt")


def test_new_file_is_private_and_existing_file_is_never_modified(tmp_path):
    new = tmp_path / "nuovo.log"
    os.close(open_private(new, _FLAGS))
    assert is_private(new)
    old = tmp_path / "vecchio.log"
    old.write_text("x", encoding="utf-8")
    old.chmod(0o644)
    os.close(open_private(old, _FLAGS))
    assert not is_private(old)
    make_private(old)
    assert is_private(old)


def test_writable_by_others_in_both_directions(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("x = 1\n", encoding="utf-8")
    path.chmod(0o644)
    assert writable_by_others(path) is False
    _open_to_everyone(path)
    assert writable_by_others(path) is True
    make_private(path)
    assert writable_by_others(path) is False


def test_missing_file_is_an_error_not_a_verdict(tmp_path):
    with pytest.raises(OSError):
        writable_by_others(tmp_path / "manca.toml")


def test_test_command_keeps_windows_paths():
    line = r"C:\Python 3\python.exe"
    assert _split_command(f'"{line}" -B -m pytest "a b"', windows=True) == [
        line,
        "-B",
        "-m",
        "pytest",
        "a b",
    ]
    assert _split_command(r"C:\Py\python.exe -m pytest", windows=True)[0] == (
        r"C:\Py\python.exe"
    )
    assert _split_command("uv run pytest 'a b'", windows=False) == [
        "uv",
        "run",
        "pytest",
        "a b",
    ]
