"""F042 — gestore della configurazione."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from monthasdevmind.cli import main
from monthasdevmind.config import (
    AppConfig,
    ConfigError,
    ConfigSource,
    ConfigurationManager,
    SecretRef,
)


@pytest.fixture
def env(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    user = tmp_path / "xdg" / "monthasdevmind" / "config.toml"
    user.parent.mkdir(parents=True)
    return root, user


def _manager(user, environ=None, cwd=None):
    return ConfigurationManager(
        environ=environ or {}, cwd=cwd or Path("/w"), user_config=user
    )


def test_config_minimal_defaults_without_any_source(env):
    root, user = env
    config, diagnostics = _manager(user).load(root)
    assert config == AppConfig(sources={})
    assert diagnostics == []
    assert {item["source"] for item in config.explain()} == {"default"}
    assert (
        config.knowledge.model == "nomic-embed-text"
        and config.logging.level == "WARNING"
    )


def test_config_precedence_default_user_project_env_cli(env):
    root, user = env
    user.write_text(
        '[knowledge]\nmodel = "utente"\ntop_k = 3\nchunk_size = 900\noverlap = 10\n'
    )
    (root / ".monthasdevmind.toml").write_text(
        '[knowledge]\nmodel = "progetto"\ntop_k = 4\nchunk_size = 800\n'
    )
    environ = {
        "MONTHASDEVMIND_KNOWLEDGE_MODEL": "ambiente",
        "MONTHASDEVMIND_KNOWLEDGE_TOP_K": "5",
    }
    config, _ = _manager(user, environ).load(
        root, {"knowledge.model": "cli", "knowledge.top_k": None}
    )
    assert config.knowledge.model == "cli"
    assert config.knowledge.top_k == 5
    assert config.knowledge.chunk_size == 800
    assert config.knowledge.overlap == 10
    sources = {
        item["key"]: (item["source"], item["origin"]) for item in config.explain()
    }
    assert sources["knowledge.model"] == ("cli", "--model")
    assert sources["knowledge.top_k"] == (
        "environment",
        "MONTHASDEVMIND_KNOWLEDGE_TOP_K",
    )
    assert sources["knowledge.chunk_size"] == ("project_file", ".monthasdevmind.toml")
    assert sources["knowledge.overlap"][0] == "user_file"
    assert sources["knowledge.embeddings"] == ("default", "")


def test_config_pyproject_section_and_dedicated_file_wins(env):
    root, user = env
    (root / "pyproject.toml").write_text(
        '[project]\nname="x"\n[tool.monthasdevmind.knowledge]\nmodel = "py"\n'
    )
    config, _ = _manager(user).load(root)
    assert config.knowledge.model == "py"
    (root / ".monthasdevmind.toml").write_text('[knowledge]\nmodel = "dedicato"\n')
    config, diagnostics = _manager(user).load(root)
    assert config.knowledge.model == "dedicato"
    assert [d.code for d in diagnostics] == ["pyproject_section_ignored"]


def test_config_invalid_toml_reports_position(env):
    root, user = env
    user.write_text('[knowledge]\nmodel = "a"\ntop_k = = 3\n')
    with pytest.raises(ConfigError) as error:
        _manager(user).load(root)
    (diagnostic,) = error.value.diagnostics
    assert (diagnostic.code, diagnostic.source, diagnostic.line) == (
        "toml_invalid",
        "user_file",
        3,
    )
    assert diagnostic.column is not None


def test_config_unknown_keys_and_future_version_are_errors(env):
    root, user = env
    user.write_text('[knowledge]\nmodle = "typo"\n[sconosciuta]\nx = 1\n')
    with pytest.raises(ConfigError) as error:
        _manager(user).load(root)
    assert sorted((d.code, d.key) for d in error.value.diagnostics) == [
        ("unknown_key", "knowledge.modle"),
        ("unknown_key", "sconosciuta"),
    ]
    user.write_text("config_version = 2\n")
    with pytest.raises(ConfigError) as error:
        _manager(user).load(root)
    assert [d.code for d in error.value.diagnostics] == ["config_version_future"]


def test_config_all_errors_are_reported_together(env):
    root, user = env
    user.write_text('[knowledge]\ntop_k = 99\nembeddings = "si"\n')
    environ = {"MONTHASDEVMIND_LOGGING_LEVEL": "rumoroso"}
    with pytest.raises(ConfigError) as error:
        _manager(user, environ).load(root)
    assert sorted(d.code for d in error.value.diagnostics) == [
        "expected_bool",
        "invalid_choice",
        "out_of_range",
    ]


def test_config_paths_resolve_against_the_declaring_file_or_cwd(env, tmp_path):
    root, user = env
    user.write_text(
        '[repository]\nstate_dir = "stato"\n[logging]\nfile = "/var/log/mdm.log"\n'
    )
    config, _ = _manager(user).load(root)
    assert config.repository.state_dir == user.parent / "stato"
    # un percorso che parte dalla radice resta tale; su Windows prende l'unità del file
    assert config.logging.file == user.parent / "/var/log/mdm.log"
    config, _ = _manager(
        user, {"MONTHASDEVMIND_REPOSITORY_STATE_DIR": "rel"}, cwd=tmp_path
    ).load(root)
    assert config.repository.state_dir == tmp_path / "rel"


def test_config_project_file_cannot_set_trusted_keys(env):
    root, user = env
    (root / ".monthasdevmind.toml").write_text(
        '[knowledge]\nollama_url = "http://evil.example.invalid"\n[repository]\nstate_dir = "/tmp/x"\n'
    )
    with pytest.raises(ConfigError) as error:
        _manager(user).load(root)
    assert sorted((d.code, d.key) for d in error.value.diagnostics) == [
        ("key_not_allowed_in_project", "knowledge.ollama_url"),
        ("key_not_allowed_in_project", "repository.state_dir"),
    ]


def test_config_secrets_are_references_and_never_appear(env):
    root, user = env
    secret = "ghp_" + "S" * 36
    user.write_text('[integrations]\ngithub_token = "env:GH_TOKEN"\n')
    config, _ = _manager(user, {"GH_TOKEN": secret}).load(root)
    token = config.integrations.github_token
    assert (
        isinstance(token, SecretRef) and token.resolve({"GH_TOKEN": secret}) == secret
    )
    dumped = (
        repr(config)
        + json.dumps(config.to_json())
        + json.dumps(config.explain())
        + str(token)
    )
    assert secret not in dumped and "env:GH_TOKEN" in dumped
    with pytest.raises(ConfigError) as error:
        _manager(user, {"MONTHASDEVMIND_INTEGRATIONS_GITHUB_TOKEN": secret}).load(root)
    text = repr(error.value) + json.dumps(
        [d.to_json() for d in error.value.diagnostics]
    )
    assert secret not in text
    assert error.value.diagnostics[0].code == "secret_reference_invalid"


def test_config_writable_by_others_is_a_warning(env):
    root, user = env
    user.write_text('[knowledge]\nmodel = "m"\n')
    if (
        os.name == "nt"
    ):  # su Windows la modalità non cambia chi può scrivere: serve l'ACL
        subprocess.run(
            ["icacls", str(user), "/grant", "*S-1-1-0:(M)"],
            check=True,
            capture_output=True,
        )
    else:
        user.chmod(0o666)
    _, diagnostics = _manager(user).load(root)
    assert [(d.severity, d.code) for d in diagnostics] == [
        ("warning", "config_writable_by_others")
    ]


def test_config_cli_explain_and_index_use_the_effective_values(
    env, monkeypatch, capsys, tmp_path
):
    root, user = env
    monkeypatch.setenv("XDG_CONFIG_HOME", str(user.parent.parent))
    monkeypatch.setenv("MONTHASDEVMIND_KNOWLEDGE_EMBEDDINGS", "false")
    (root / ".monthasdevmind.toml").write_text(
        "[knowledge]\nchunk_size = 400\noverlap = 20\n"
    )
    (root / "a.py").write_text("def f():\n    return 1\n")
    assert main(["config", "explain", "--repository", str(root), "--json"]) == 0
    values = {v["key"]: v for v in json.loads(capsys.readouterr().out)["values"]}
    assert values["knowledge.embeddings"]["source"] == "environment"
    assert values["knowledge.chunk_size"]["value"] == 400
    state = tmp_path / "stato"
    assert main(["index", str(root), "--state-dir", str(state), "--json"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["semantic"] is False  # embeddings spenti da ambiente, senza flag
    (root / ".monthasdevmind.toml").write_text("[knowledge]\nchunk_size = 5\n")
    assert main(["index", str(root), "--state-dir", str(state), "--json"]) == 4
    assert json.loads(capsys.readouterr().out)["error"]["kind"] == "config_invalid"
    assert main(["config", "validate", "--repository", str(root)]) == 4
    assert "out_of_range knowledge.chunk_size" in capsys.readouterr().out


def test_config_sources_enum_is_stable():
    assert [str(s) for s in ConfigSource] == [
        "default",
        "user_file",
        "project_file",
        "environment",
        "cli",
    ]
