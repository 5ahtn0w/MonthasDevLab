"""Contratti del generatore e del formato Problems."""

import json
import re
import subprocess

import pytest

from monthasdevmind.integrations import vscode as v


@pytest.mark.parametrize(
    "path", ["/home/sample/my project", r"C:\Users\sample\my project"]
)
def test_config(path):
    doc = v.configuration()
    assert doc == json.loads(json.dumps(v.configuration()))
    server = doc["mcp.json"]["servers"]["monthasdevmind"]
    args = [path if x == v.ROOT else x for x in server["args"]]
    assert args[args.index("--repository") + 1] == path
    assert args[args.index("--tools") + 1 :] == [
        "index_status",
        "search",
        "symbols",
        "impact",
        "list_recommendations",
    ]
    tasks = doc["tasks.json"]["tasks"]
    assert len(tasks) == 6 and all(t["type"] == "process" for t in tasks)
    assert path not in str(doc)
    assert "ser" + "tor" not in str(doc).lower()


def test_setup(tmp_path, monkeypatch, capsys):
    path = str(tmp_path)
    assert v.main(["preview", path]) == 0
    assert json.loads(capsys.readouterr().out) == v.configuration()
    assert v.main(["install", path]) == 2
    folder = tmp_path / ".vscode"
    assert not folder.exists()
    folder.mkdir()
    settings = folder / "settings.json"
    settings.write_text("{}")
    tasks = folder / "tasks.json"
    for old in ("invalid", "{}"):
        tasks.write_text(old)
        assert v.main(["install", path, "--write"]) == 2
        assert tasks.read_text() == old and not (folder / "mcp.json").exists()
    tasks.write_text(json.dumps(v.configuration()["tasks.json"]))
    assert v.main(["install", path, "--write"]) == 0
    before = (folder / "mcp.json").stat().st_mtime_ns
    assert v.main(["install", path, "--write"]) == 0
    assert (folder / "mcp.json").stat().st_mtime_ns == before
    assert settings.read_text() == "{}"
    monkeypatch.delenv("TERM_PROGRAM", raising=False)
    monkeypatch.setattr(v.shutil, "which", lambda x: None)
    assert v.main(["check", path]) == 2
    monkeypatch.setattr(v.shutil, "which", lambda x: x if x == "uv" else None)
    assert v.main(["check", path]) == 2
    monkeypatch.setenv("TERM_PROGRAM", "vscode")
    monkeypatch.setenv("MDM_PROJECT", path)
    assert v.main(["check", path]) == 2
    (tmp_path / "pyproject.toml").touch()
    assert v.main(["check", path]) == 0


def test_boundary(tmp_path):
    folder = tmp_path / "repo"
    folder.mkdir()
    (folder / ".vscode").symlink_to(tmp_path, target_is_directory=True)
    assert v.main(["install", str(folder), "--write"]) == 2
    assert not (tmp_path / "mcp.json").exists()


def finding(file):
    return {
        "file": file,
        "line": 2,
        "column": 3,
        "severity": "high",
        "rule_id": "MDM003",
        "message": "too\ncomplex",
    }


def test_problems(tmp_path, monkeypatch, capsys):
    pattern = v.configuration()["tasks.json"]["tasks"][-1]["problemMatcher"][0][
        "pattern"
    ]["regexp"]
    assert re.fullmatch(pattern, v.diagnostic(finding(r"src\a b.py"))).groups() == (
        "src/a b.py",
        "2",
        "3",
        "error",
        "MDM003",
        "too complex",
    )
    for bad in ("../outer.py", "/outside", "C:/outside", "bad\nfile"):
        with pytest.raises(ValueError):
            v.diagnostic(finding(bad))

    def run(*args, **kwargs):
        if args[0][0] == "git":
            return subprocess.CompletedProcess([], 0, b"src/a b.py" + bytes(1))
        return subprocess.CompletedProcess(
            [],
            7,
            json.dumps(
                {
                    "complete": False,
                    "findings": [finding("src/a b.py"), finding("other.py")],
                }
            ).encode(),
        )

    monkeypatch.setattr(subprocess, "run", run)
    assert v.main(["changes", str(tmp_path)]) == 7
    out = capsys.readouterr()
    assert (
        "src/a b.py" in out.out and "other.py" not in out.out and "parziale" in out.err
    )


@pytest.mark.parametrize(
    "exc,code",
    [
        (subprocess.TimeoutExpired("git", 120), 124),
        (KeyboardInterrupt(), 130),
        (FileNotFoundError(), 2),
    ],
)
def test_failures(tmp_path, monkeypatch, exc, code):
    def fail(*args, **kwargs):
        raise exc

    monkeypatch.setattr(subprocess, "run", fail)
    assert v.main(["changes", str(tmp_path)]) == code


@pytest.mark.parametrize(
    "diff,quality,expected",
    [
        ((1, b""), None, 2),
        ((0, b""), None, 0),
        ((0, b"a.py"), (1, b""), 2),
        ((0, b"a.py"), (0, b"bad"), 2),
        (
            (0, b"a.py"),
            (0, b'{"findings":[],"complete":true,"findings_truncated":false}'),
            0,
        ),
        (
            (0, b"a.py"),
            (0, b'{"findings":[],"complete":true,"findings_truncated":true}'),
            7,
        ),
    ],
)
def test_changes_status(tmp_path, monkeypatch, diff, quality, expected):
    def run(argv, **kwargs):
        return subprocess.CompletedProcess(
            argv, *(diff if argv[0] == "git" else quality)
        )

    monkeypatch.setattr(subprocess, "run", run)
    assert v.main(["changes", str(tmp_path)]) == expected


def test_check_no_server_start(tmp_path, monkeypatch):
    monkeypatch.setattr(v.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **kw: pytest.fail("unexpected process")
    )
    monkeypatch.setenv("MDM_PROJECT", str(tmp_path))
    (tmp_path / "pyproject.toml").touch()
    assert v.main(["check", str(tmp_path)]) == 2
    assert not (tmp_path / ".vscode").exists()
    v.setup(tmp_path, write=True)
    assert v.main(["check", str(tmp_path)]) == 0
