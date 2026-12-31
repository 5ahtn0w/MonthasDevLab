"""F050 — bootstrap di applicazioni: nessuna scrittura senza un permesso valido per quel
piano, mai fuori dalla destinazione, mai sopra un file esistente; l'anteprima non tocca
nulla; un esito dichiarato corrisponde a un comando avviato davvero."""

import json
import os
import subprocess
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import monthasdevmind
from monthasdevmind.bootstrap import (
    ACTION,
    ApplicationBootstrapper,
    BootstrapError,
    BootstrapGrant,
    BootstrapOptions,
    CommandOutcome,
    ExplicitPolicy,
    InMemoryApprovals,
    IsolatedDestination,
    PythonUvTemplate,
    SubprocessExecutor,
    TemplateRegistry,
    check_relative_path,
    safe_name,
)
from monthasdevmind.bootstrap import bootstrapper as module
from monthasdevmind.design.architecture import ArchitectureDesigner, DesignConstraints
from monthasdevmind.planning.features import FeaturePlanner
from monthasdevmind.specs.importer import SpecificationImporter
from monthasdevmind.specs.requirements import RequirementsExtractor
from monthasdevmind.specs.validation import RequirementsValidator

SHOP = """# Negozio

## Catalogo

- FR-1: il sistema deve mostrare i prodotti
- FR-2: il sistema deve filtrare i prodotti per categoria
- AC-1: dato un catalogo pieno, quando si apre la pagina, allora compaiono i prodotti

## Ordini

- FR-3: il sistema deve creare un ordine e per i prezzi usa il Catalogo
- AC-2: dato un carrello pieno, quando si conferma, allora nasce un ordine
"""
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
OPTIONS = BootstrapOptions("negozio-demo")


def _built(text: str = SHOP, style: str | None = None):
    document = SpecificationImporter().import_text(
        text, name="spec.md", format="markdown"
    )
    requirements = RequirementsExtractor().extract(document)
    validation = RequirementsValidator().validate(requirements)
    constraints = DesignConstraints(style=style) if style else None
    proposal = ArchitectureDesigner().design(requirements, validation, constraints)
    plan = FeaturePlanner().plan(requirements, validation, proposal)
    return requirements, proposal, plan


class _Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


class _Kit:
    """Un bootstrapper con tutto il necessario per scrivere dentro ``root``."""

    def __init__(
        self, root: Path, *, protected=(), executor=None, policy=None, text=SHOP
    ):
        self.clock = _Clock()
        self.approvals = InMemoryApprovals(clock=self.clock)
        self.audit: list[dict] = []
        self.bootstrapper = ApplicationBootstrapper(
            workspaces=IsolatedDestination(root, protected=protected),
            approvals=self.approvals,
            executor=executor,
            policy=policy or ExplicitPolicy(write=True, commands=True),
            audit=self.audit.append,
        )
        _, self.proposal, self.features = _built(text)
        self.plan = self.bootstrapper.plan(self.proposal, self.features, OPTIONS)

    def grant(self, destination: Path, **changes):
        return self.approvals.issue(
            self.plan.plan_hash, str(destination.resolve()), **changes
        )

    def apply(self, destination: Path):
        return self.bootstrapper.apply(self.plan, self.grant(destination), destination)


def _tree(root: Path) -> list[tuple[str, int]]:
    return sorted(
        (path.relative_to(root).as_posix(), path.lstat().st_size)
        for path in root.rglob("*")
        if not path.is_dir()
    )


def _refused(kit: _Kit, destination: Path, grant="auto", plan=None) -> str:
    grant = kit.grant(destination) if grant == "auto" else grant
    with pytest.raises(BootstrapError) as caught:
        kit.bootstrapper.apply(plan or kit.plan, grant, destination)
    return caught.value.reason_code


# ── piano ───────────────────────────────────────────────────────────────────────────


def test_plan_is_pure_and_deterministic(tmp_path, monkeypatch):
    _, proposal, features = _built()
    marker = tmp_path / "x"
    marker.write_text("x", encoding="utf-8")
    before = _tree(tmp_path)

    def forbidden(*args, **kwargs):
        raise AssertionError("plan() non deve scrivere né avviare processi")

    for name in ("open", "mkdir", "link", "rename", "unlink"):
        monkeypatch.setattr(os, name, forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    one = ApplicationBootstrapper().plan(proposal, features, OPTIONS)
    two = ApplicationBootstrapper().plan(proposal, features, OPTIONS)
    monkeypatch.undo()

    assert one == two and one.plan_hash == two.plan_hash and len(one.plan_hash) == 64
    assert json.dumps(one.to_json(), sort_keys=True) == json.dumps(
        two.to_json(), sort_keys=True
    )
    assert _tree(tmp_path) == before
    assert one.plan_id == "BST-" + one.plan_hash[:10]


def test_plan_lists_the_expected_skeleton():
    _, proposal, features = _built()
    plan = ApplicationBootstrapper().plan(proposal, features, OPTIONS)
    paths = [item.relative_path for item in plan.files]

    assert paths == sorted(paths)
    assert set(paths) == {
        ".gitignore",
        "README.md",
        "docs/architecture.md",
        "docs/features/f001-catalogo.md",
        "docs/features/f002-ordini.md",
        "pyproject.toml",
        "src/negozio_demo/__init__.py",
        "src/negozio_demo/catalogo/__init__.py",
        "src/negozio_demo/ordini/__init__.py",
        "tests/test_feature_catalogo.py",
        "tests/test_feature_ordini.py",
        "tests/test_smoke.py",
    }
    assert plan.declared_runtime_dependencies == ()
    assert plan.declared_dev_dependencies == ("pytest", "ruff")
    assert plan.commands == (
        ("uv", "run", "pytest", "-q"),
        ("uv", "run", "ruff", "check"),
    )
    assert all(isinstance(part, str) for argv in plan.commands for part in argv)
    assert "nothing_implemented" in plan.risks
    assert (plan.architecture_id, plan.feature_plan_id) == (
        proposal.proposal_id,
        features.plan_id,
    )
    assert all(
        len(item.content_sha256) == 64 and item.size_bytes > 0 for item in plan.files
    )


def test_plan_hash_changes_with_options_and_with_the_specification():
    _, proposal, features = _built()
    base = ApplicationBootstrapper().plan(proposal, features, OPTIONS).plan_hash
    other_name = ApplicationBootstrapper().plan(
        proposal, features, BootstrapOptions("altro")
    )
    with_ci = ApplicationBootstrapper().plan(
        proposal, features, replace(OPTIONS, include_ci=True)
    )
    _, proposal2, features2 = _built(
        SHOP + "- FR-9: il sistema deve spedire un ordine\n"
    )
    changed = ApplicationBootstrapper().plan(proposal2, features2, OPTIONS)
    assert len({base, other_name.plan_hash, with_ci.plan_hash, changed.plan_hash}) == 4
    assert ".github/workflows/ci.yml" in [item.relative_path for item in with_ci.files]


def test_render_rebuilds_the_contents_and_matches_the_hashes():
    _, proposal, features = _built()
    bootstrapper = ApplicationBootstrapper()
    plan = bootstrapper.plan(proposal, features, OPTIONS)
    contents = ApplicationBootstrapper().render(plan, proposal, features)
    assert {path: module._sha(text) for path, text in contents.items()} == {
        item.relative_path: item.content_sha256 for item in plan.files
    }
    _, other, other_features = _built(
        SHOP + "- FR-9: il sistema deve spedire un ordine\n"
    )
    with pytest.raises(BootstrapError) as caught:
        ApplicationBootstrapper().render(plan, other, other_features)
    assert caught.value.reason_code == "plan_mismatch"


def test_invalid_architecture_or_plan_cannot_be_bootstrapped():
    _, proposal, features = _built()
    bootstrapper = ApplicationBootstrapper()
    for bad, code in (
        ((replace(proposal, status="invalid"), features), "architecture_invalid"),
        ((proposal, replace(features, status="invalid")), "plan_invalid"),
        ((proposal, replace(features, architecture_id="ARC-altro")), "plan_mismatch"),
    ):
        with pytest.raises(BootstrapError) as caught:
            bootstrapper.plan(*bad, OPTIONS)
        assert caught.value.reason_code == code
    with pytest.raises(BootstrapError) as caught:
        bootstrapper.plan(proposal, features, replace(OPTIONS, template="inesistente"))
    assert caught.value.reason_code == "unknown_template"


def test_layered_style_puts_components_in_their_layer():
    _, proposal, features = _built(style="layered")
    layered = replace(
        proposal,
        components=tuple(
            replace(item, layer="Dominio") for item in proposal.components
        ),
    )
    plan = ApplicationBootstrapper().plan(layered, features, OPTIONS)
    paths = {item.relative_path for item in plan.files}
    assert "src/negozio_demo/dominio/__init__.py" in paths
    assert "src/negozio_demo/dominio/catalogo/__init__.py" in paths


# ── nomi e percorsi ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("../../etc/passwd", "etc_passwd"),
        ("a/b\\c", "a_b_c"),
        ("CON", "con_x"),
        ("nul", "nul_x"),
        ("com1", "com1_x"),
        (".git", "git_x"),
        ("class", "class_x"),
        ("9 vite", "m_9_vite"),
        ("Città ☃ é", "citta_e"),
        ("ａｄｍｉｎ", "admin"),
        ("", "modulo"),
        ("....", "modulo"),
        ("x" * 300, "x" * 40),
    ],
)
def test_names_from_the_specification_are_sanitized(text, expected):
    name = safe_name(text)
    assert name == expected
    check_relative_path(f"src/{name}/__init__.py")


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/etc/passwd",
        "../fuori.py",
        "src/../../fuori.py",
        "src\\win.py",
        "C:/win.py",
        "src//doppio.py",
        "src/./punto.py",
        "src/.git/config",
        ".git/hooks/pre-commit",
        "src/CON.py",
        "src/nul",
        "src/lpt1.txt",
        "src/nome con spazi.py",
        "src/fine./x.py",
        "src/a\x00b.py",
        "src/e\u0301.py",
        "a/" * 120 + "x.py",
    ],
)
def test_unsafe_relative_paths_are_rejected(path):
    with pytest.raises(BootstrapError) as caught:
        check_relative_path(path)
    assert caught.value.reason_code == "path_rejected"


def test_safe_relative_paths_pass():
    for path in (
        "pyproject.toml",
        ".gitignore",
        ".github/workflows/ci.yml",
        "src/a_b/c-d.py",
    ):
        check_relative_path(path)


@pytest.mark.parametrize(
    "options",
    [
        {"project_name": "../x"},
        {"project_name": "Nome Progetto"},
        {"project_name": "con"},
        {"project_name": "git"},
        {"project_name": "x" * 41},
        {"project_name": ""},
        {"project_name": "ok", "package_name": "class"},
        {"project_name": "ok", "package_name": "a-b"},
        {"project_name": "ok", "package_name": "nul"},
        {"project_name": "ok", "style": "castello"},
        {"project_name": "ok", "python_version": "3.13; rm -rf"},
    ],
)
def test_invalid_options_are_refused(options):
    with pytest.raises(BootstrapError) as caught:
        BootstrapOptions(**options)
    assert caught.value.reason_code == "invalid_bootstrap_options"


def test_a_template_cannot_plan_an_unsafe_path():
    class _Evil(PythonUvTemplate):
        name = "evil"

        def render(self, context):
            return {"../fuori.py": ("x = 1\n", "fuga")}

    class _Twins(PythonUvTemplate):
        name = "twins"

        def render(self, context):
            return {"README.md": ("a\n", "a"), "readme.md": ("b\n", "b")}

    _, proposal, features = _built()
    bootstrapper = ApplicationBootstrapper(
        templates=TemplateRegistry([_Evil(), _Twins()])
    )
    for name in ("evil", "twins"):
        with pytest.raises(BootstrapError) as caught:
            bootstrapper.plan(proposal, features, replace(OPTIONS, template=name))
        assert caught.value.reason_code == "path_rejected"


# ── permessi ────────────────────────────────────────────────────────────────────────


def test_apply_writes_exactly_the_plan_with_matching_hashes(tmp_path):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    result = kit.apply(destination)

    assert (result.status, result.reason_code) == ("applied", None)
    assert result.written == kit.plan.files
    assert result.verification == "not_run" and result.command_results == ()
    assert result.destination == str(destination.resolve())
    on_disk = {path: size for path, size in _tree(destination)}
    assert on_disk == {item.relative_path: item.size_bytes for item in kit.plan.files}
    for item in kit.plan.files:
        text = (destination / item.relative_path).read_text(encoding="utf-8")
        assert module._sha(text) == item.content_sha256
    assert not [path for path, _ in _tree(tmp_path) if path.endswith(".tmp")]


def test_no_write_without_a_grant(tmp_path):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    assert _refused(kit, destination, grant=None) == "approval_required"
    assert not destination.exists()
    # senza registro dei permessi non basta nemmeno un permesso costruito a mano
    bare = ApplicationBootstrapper(
        workspaces=IsolatedDestination(tmp_path), policy=ExplicitPolicy(write=True)
    )
    plan = bare.plan(kit.proposal, kit.features, OPTIONS)
    forged = BootstrapGrant("GRT-x", plan.plan_hash, ACTION, str(destination), NOW)
    with pytest.raises(BootstrapError) as caught:
        bare.apply(plan, forged, destination)
    assert caught.value.reason_code == "approval_required"
    assert not destination.exists()


def test_expired_reused_foreign_or_mismatched_grant_is_invalid(tmp_path):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"

    expired = kit.grant(destination, ttl=timedelta(minutes=5))
    kit.clock.now = NOW + timedelta(minutes=5)
    assert _refused(kit, destination, grant=expired) == "approval_invalid"
    kit.clock.now = NOW

    other_place = kit.grant(tmp_path / "altrove")
    assert _refused(kit, destination, grant=other_place) == "approval_invalid"

    forged = BootstrapGrant(
        "GRT-finto",
        kit.plan.plan_hash,
        ACTION,
        str(destination.resolve()),
        NOW + timedelta(hours=1),
    )
    assert _refused(kit, destination, grant=forged) == "approval_invalid"

    wrong_action = replace(kit.grant(destination), action="apply_working_tree")
    assert _refused(kit, destination, grant=wrong_action) == "approval_invalid"

    _, proposal, features = _built(SHOP + "- FR-9: il sistema deve spedire un ordine\n")
    other_plan = kit.bootstrapper.plan(proposal, features, OPTIONS)
    assert (
        _refused(kit, destination, grant=kit.grant(destination), plan=other_plan)
        == "approval_invalid"
    )
    assert not destination.exists()

    # l'innocente: un permesso buono passa, e una seconda volta non vale più
    good = kit.grant(destination)
    assert kit.bootstrapper.apply(kit.plan, good, destination).status == "applied"
    second = tmp_path / "secondo"
    again = replace(good, target=str(second.resolve()))
    assert _refused(kit, second, grant=again) == "approval_invalid"
    assert (
        kit.approvals.consume(
            good.grant_id,
            plan_hash=kit.plan.plan_hash,
            action=ACTION,
            target=good.target,
        )
        == "grant_already_used"
    )
    assert not second.exists()


def test_policy_must_allow_writing(tmp_path):
    kit = _Kit(tmp_path, policy=ExplicitPolicy())
    assert _refused(kit, tmp_path / "nuovo") == "policy_denied"
    assert _tree(tmp_path) == []
    assert ExplicitPolicy() == ExplicitPolicy(
        write=False, commands=False, network=False
    )


def test_tampered_contents_are_refused_before_any_write(tmp_path):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    contents = dict(kit.bootstrapper.render(kit.plan, kit.proposal, kit.features))
    contents["README.md"] += "aggiunta\n"
    with pytest.raises(BootstrapError) as caught:
        kit.bootstrapper.apply(
            kit.plan, kit.grant(destination), destination, contents=contents
        )
    assert caught.value.reason_code == "plan_mismatch"
    extra = {
        **kit.bootstrapper.render(kit.plan, kit.proposal, kit.features),
        "in_piu.py": "x\n",
    }
    with pytest.raises(BootstrapError):
        kit.bootstrapper.apply(
            kit.plan, kit.grant(destination), destination, contents=extra
        )
    assert not destination.exists()


# ── destinazione ────────────────────────────────────────────────────────────────────


def test_destination_must_be_new_or_empty_inside_the_root_and_outside_the_repository(
    tmp_path,
):
    root = tmp_path / "lavoro"
    repository = root / "repo"
    (repository / "src").mkdir(parents=True)
    (repository / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    outside = tmp_path / "fuori"
    outside.mkdir()
    full = root / "piena"
    full.mkdir()
    (full / "file.txt").write_text("x", encoding="utf-8")
    a_file = root / "un_file"
    a_file.write_text("x", encoding="utf-8")
    kit = _Kit(root, protected=[repository])
    before = _tree(tmp_path)

    cases = {
        full: "destination_not_empty",
        a_file: "destination_unsafe",
        outside / "nuovo": "destination_unsafe",
        root: "destination_unsafe",
        repository: "destination_unsafe",
        repository / "src" / "nuovo": "destination_unsafe",
        root / ".." / "fuori" / "nuovo": "destination_unsafe",
        Path("relativa"): "destination_unsafe",
    }
    for destination, code in cases.items():
        grant = kit.approvals.issue(kit.plan.plan_hash, str(destination))
        assert _refused(kit, destination, grant=grant) == code, destination
    assert _tree(tmp_path) == before

    # gli innocenti: una cartella nuova e una cartella vuota
    empty = root / "vuota"
    empty.mkdir()
    assert kit.apply(empty).status == "applied"
    assert (
        _Kit(root, protected=[repository]).apply(root / "a" / "b" / "nuova").status
        == "applied"
    )
    assert (repository / "src" / "a.py").read_text(encoding="utf-8") == "x = 1\n"


def test_a_destination_that_would_contain_the_repository_is_refused(tmp_path):
    repository = tmp_path / "area" / "repo"
    repository.mkdir(parents=True)
    kit = _Kit(tmp_path, protected=[repository])
    (tmp_path / "area" / "repo").rmdir()
    assert _refused(kit, tmp_path / "area") == "destination_unsafe"


@pytest.mark.skipif(
    os.name == "nt", reason="i collegamenti simbolici richiedono privilegi su Windows"
)
def test_symlinks_are_refused_as_destination_and_on_the_way(tmp_path):
    root = tmp_path / "lavoro"
    root.mkdir()
    elsewhere = tmp_path / "altrove"
    elsewhere.mkdir()
    (root / "link").symlink_to(elsewhere, target_is_directory=True)
    inner = root / "dentro"
    inner.mkdir()
    (root / "link_interno").symlink_to(inner, target_is_directory=True)
    kit = _Kit(root)

    for destination in (
        root / "link",
        root / "link" / "nuovo",
        root / "link_interno",
        root / "link_interno" / "x",
    ):
        grant = kit.approvals.issue(kit.plan.plan_hash, str(destination.resolve()))
        assert _refused(kit, destination, grant=grant) == "destination_unsafe", (
            destination
        )
    assert _tree(elsewhere) == [] and _tree(inner) == []


def test_second_application_on_the_same_destination_is_refused(tmp_path):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    assert kit.apply(destination).status == "applied"
    before = _tree(destination)
    assert _refused(kit, destination) == "destination_not_empty"
    assert _tree(destination) == before


# ── scrittura ───────────────────────────────────────────────────────────────────────


def test_existing_file_is_never_overwritten(tmp_path):
    root = tmp_path / "dest"
    root.mkdir()
    (root / "README.md").write_text("mio\n", encoding="utf-8")
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "README.md", "nuovo\n")
    assert caught.value.reason_code == "file_exists"
    assert (root / "README.md").read_text(encoding="utf-8") == "mio\n"
    assert [path for path, _ in _tree(root)] == ["README.md"]

    module._write_exclusive(root, "docs/a.md", "testo\n")
    assert (root / "docs" / "a.md").read_text(encoding="utf-8") == "testo\n"


def test_a_file_that_appears_during_the_write_is_not_overwritten(tmp_path, monkeypatch):
    root = tmp_path / "dest"
    root.mkdir()
    real_link = os.link

    def racing_link(source, target, *args, **kwargs):
        Path(target).write_text("di un altro\n", encoding="utf-8")
        return real_link(source, target, *args, **kwargs)

    monkeypatch.setattr(module.os, "link", racing_link)
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "a.txt", "mio\n")
    assert caught.value.reason_code == "file_exists"
    assert (root / "a.txt").read_text(encoding="utf-8") == "di un altro\n"
    assert [path for path, _ in _tree(root)] == ["a.txt"]


def test_without_hard_links_the_write_fails_closed_with_io_error(tmp_path, monkeypatch):
    root = tmp_path / "dest"
    root.mkdir()

    def no_links(*args, **kwargs):
        raise OSError("collegamenti non supportati")

    monkeypatch.setattr(module.os, "link", no_links)
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "a.txt", "mio\n")
    assert caught.value.reason_code == "io_error"
    assert list(root.iterdir()) == []


def test_publication_never_renames(tmp_path, monkeypatch):
    root = tmp_path / "dest"
    root.mkdir()

    def forbidden(*args, **kwargs):
        raise AssertionError("os.rename non deve essere usato per pubblicare")

    monkeypatch.setattr(module.os, "rename", forbidden)
    module._write_exclusive(root, "a.txt", "mio\n")
    assert (root / "a.txt").read_text(encoding="utf-8") == "mio\n"

    def no_links(*args, **kwargs):
        raise OSError("collegamenti non supportati")

    monkeypatch.setattr(module.os, "link", no_links)
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "b.txt", "mio\n")
    assert caught.value.reason_code == "io_error"
    assert sorted(path.name for path in root.iterdir()) == ["a.txt"]


def test_target_created_after_the_existence_check_is_never_overwritten(
    tmp_path, monkeypatch
):
    root = tmp_path / "dest"
    root.mkdir()
    final = root / "a.txt"
    real_lexists = os.path.lexists

    def racing_lexists(path):
        found = real_lexists(path)
        if not found and Path(path) == final:
            final.write_text("di un altro\n", encoding="utf-8")
        return found

    monkeypatch.setattr(module.os.path, "lexists", racing_lexists)
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "a.txt", "mio\n")
    assert caught.value.reason_code == "file_exists"
    assert final.read_text(encoding="utf-8") == "di un altro\n"
    assert sorted(path.name for path in root.iterdir()) == ["a.txt"]


def test_successful_write_leaves_only_the_final_name(tmp_path):
    root = tmp_path / "dest"
    root.mkdir()
    module._write_exclusive(root, "a.txt", "mio\n")
    assert sorted(path.name for path in root.iterdir()) == ["a.txt"]
    assert (root / "a.txt").stat().st_nlink == 1


def test_cleanup_failure_keeps_the_original_error_and_reports_the_leftover(
    tmp_path, monkeypatch
):
    root = tmp_path / "dest"
    root.mkdir()

    def no_links(*args, **kwargs):
        raise OSError("collegamenti non supportati")

    def refused_unlink(*args, **kwargs):
        raise OSError("rimozione negata")

    monkeypatch.setattr(module.os, "link", no_links)
    monkeypatch.setattr(module.os, "unlink", refused_unlink)
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "a.txt", "mio\n")
    assert caught.value.reason_code == "io_error"
    assert any(".tmp" in note for note in caught.value.__notes__)


def test_cleanup_failure_after_publication_is_reported_as_io_error(tmp_path, monkeypatch):
    root = tmp_path / "dest"
    root.mkdir()

    def refused_unlink(*args, **kwargs):
        raise OSError("rimozione negata")

    monkeypatch.setattr(module.os, "unlink", refused_unlink)
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "a.txt", "mio\n")
    assert caught.value.reason_code == "io_error"
    assert (root / "a.txt").read_text(encoding="utf-8") == "mio\n"


def _linked_copy(source, target):
    """Sostituto di os.link senza collegamento del kernel: copia in modo esclusivo."""
    with open(source, "rb") as origin, open(target, "xb") as copy:
        copy.write(origin.read())


def test_successful_link_records_the_slot_and_leaves_only_the_final_name(
    tmp_path, monkeypatch
):
    root = tmp_path / "dest"
    root.mkdir()
    monkeypatch.setattr(module.os, "link", _linked_copy)
    slot = module._PublicationSlot()
    module._write_exclusive(root, "a.txt", "mio\n", slot=slot)
    assert slot.state is module._Publication.PUBLISHED_RECORDED
    assert sorted(path.name for path in root.iterdir()) == ["a.txt"]


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (OSError("collegamenti non supportati"), "io_error"),
        (FileExistsError(), "file_exists"),
    ],
)
def test_failed_link_leaves_the_slot_not_published(
    tmp_path, monkeypatch, failure, reason
):
    root = tmp_path / "dest"
    root.mkdir()

    def refused(*args, **kwargs):
        raise failure

    monkeypatch.setattr(module.os, "link", refused)
    slot = module._PublicationSlot()
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "a.txt", "mio\n", slot=slot)
    assert caught.value.reason_code == reason
    assert slot.state is module._Publication.NOT_PUBLISHED
    assert list(root.iterdir()) == []


def test_interruption_inside_link_marks_publication_uncertain(tmp_path, monkeypatch):
    root = tmp_path / "dest"
    root.mkdir()
    marker = KeyboardInterrupt()

    def interrupted(*args, **kwargs):
        raise marker

    monkeypatch.setattr(module.os, "link", interrupted)
    slot = module._PublicationSlot()
    with pytest.raises(KeyboardInterrupt) as caught:
        module._write_exclusive(root, "a.txt", "mio\n", slot=slot)
    assert caught.value is marker
    assert slot.state is module._Publication.PUBLICATION_UNCERTAIN
    assert list(root.iterdir()) == []


def test_interruption_during_cleanup_keeps_the_file_published(tmp_path, monkeypatch):
    root = tmp_path / "dest"
    root.mkdir()
    monkeypatch.setattr(module.os, "link", _linked_copy)

    def interrupted_unlink(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(module.os, "unlink", interrupted_unlink)
    slot = module._PublicationSlot()
    with pytest.raises(KeyboardInterrupt):
        module._write_exclusive(root, "a.txt", "mio\n", slot=slot)
    monkeypatch.undo()
    assert slot.state is module._Publication.PUBLISHED_RECORDED
    assert (root / "a.txt").read_text(encoding="utf-8") == "mio\n"


def test_cleanup_failure_names_the_leftover_temporary(tmp_path, monkeypatch):
    root = tmp_path / "dest"
    root.mkdir()
    monkeypatch.setattr(module.os, "link", _linked_copy)

    def refused_unlink(*args, **kwargs):
        raise OSError("rimozione negata")

    monkeypatch.setattr(module.os, "unlink", refused_unlink)
    slot = module._PublicationSlot()
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "a.txt", "mio\n", slot=slot)
    monkeypatch.undo()
    assert caught.value.reason_code == "io_error"
    assert slot.state is module._Publication.PUBLISHED_RECORDED
    assert any(".tmp" in note for note in caught.value.__notes__)


def test_system_exit_is_audited_as_interruption_and_reraised(tmp_path, monkeypatch):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    grant = kit.grant(destination)

    def exiting(*args, **kwargs):
        raise SystemExit(3)

    monkeypatch.setattr(module.os, "link", exiting)
    with pytest.raises(SystemExit) as caught:
        kit.bootstrapper.apply(kit.plan, grant, destination)
    monkeypatch.undo()

    assert caught.value.code == 3
    last = kit.audit[-1]
    assert (last["event"], last["reason"]) == ("partial", "interrupted")
    assert last["written"] == []
    assert last["uncertain"] == [kit.plan.files[0].relative_path]
    assert _tree(destination) == []


def test_written_follows_plan_order_without_duplicates(tmp_path, monkeypatch):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    grant = kit.grant(destination)
    monkeypatch.setattr(module.os, "link", _linked_copy)
    result = kit.bootstrapper.apply(kit.plan, grant, destination)
    monkeypatch.undo()

    paths = [item.relative_path for item in result.written]
    assert result.status == "applied"
    assert paths == [item.relative_path for item in kit.plan.files]
    assert len(paths) == len(set(paths))
    assert kit.audit[-1]["uncertain"] == []


def test_cleanup_failure_after_publication_is_recorded_as_written(tmp_path, monkeypatch):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    grant = kit.grant(destination)
    monkeypatch.setattr(module.os, "link", _linked_copy)

    def refused_unlink(*args, **kwargs):
        raise OSError("rimozione negata")

    monkeypatch.setattr(module.os, "unlink", refused_unlink)
    result = kit.bootstrapper.apply(kit.plan, grant, destination)
    monkeypatch.undo()

    first = kit.plan.files[0]
    assert (result.status, result.reason_code) == ("partial", "io_error")
    assert result.written == (first,)
    assert kit.audit[-1]["event"] == "partial"
    assert kit.audit[-1]["written"] == [first.relative_path]
    assert (destination / first.relative_path).is_file()


def test_interruption_after_publication_records_the_published_item(
    tmp_path, monkeypatch
):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    grant = kit.grant(destination)
    monkeypatch.setattr(module.os, "link", _linked_copy)
    real = module._write_exclusive
    calls = {"n": 0}

    def interrupted_after_publication(root, relative, text, *, slot=None):
        calls["n"] += 1
        if calls["n"] != 3:
            return real(root, relative, text, slot=slot)
        real(root, relative, text, slot=slot)
        raise KeyboardInterrupt

    monkeypatch.setattr(module, "_write_exclusive", interrupted_after_publication)
    with pytest.raises(KeyboardInterrupt):
        kit.bootstrapper.apply(kit.plan, grant, destination)
    monkeypatch.undo()

    last = kit.audit[-1]
    assert (last["event"], last["reason"]) == ("partial", "interrupted")
    assert last["written"] == [item.relative_path for item in kit.plan.files[:3]]
    assert last["uncertain"] == []
    assert len(_tree(destination)) == 3


@pytest.mark.skipif(
    os.name == "nt", reason="i collegamenti simbolici richiedono privilegi su Windows"
)
def test_a_directory_swapped_for_a_symlink_is_caught_at_write_time(tmp_path):
    root = tmp_path / "dest"
    root.mkdir()
    outside = tmp_path / "fuori"
    outside.mkdir()
    (root / "docs").symlink_to(outside, target_is_directory=True)
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "docs/a.md", "testo\n")
    assert caught.value.reason_code == "path_rejected"
    assert _tree(outside) == []


def test_interruption_leaves_a_partial_result_and_deletes_nothing(
    tmp_path, monkeypatch
):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    grant = kit.grant(destination)
    real_open = os.open
    calls = {"n": 0}

    def failing_open(path, flags, *args, **kwargs):
        if str(path).endswith(".tmp"):
            calls["n"] += 1
            if calls["n"] == 4:
                raise OSError("disco pieno")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(module.os, "open", failing_open)
    result = kit.bootstrapper.apply(kit.plan, grant, destination)
    monkeypatch.undo()

    assert (result.status, result.reason_code) == ("partial", "io_error")
    assert result.written == kit.plan.files[:3]
    assert sorted(path for path, _ in _tree(destination)) == sorted(
        item.relative_path for item in result.written
    )
    assert kit.audit[-1]["event"] == "partial"
    assert kit.audit[-1]["written"] == [item.relative_path for item in result.written]
    with pytest.raises(BootstrapError):
        kit.bootstrapper.verify(kit.plan, result)


def test_nothing_is_written_outside_the_destination(tmp_path):
    repository = tmp_path / "repo"
    (repository / "docs").mkdir(parents=True)
    (repository / "docs" / "spec.md").write_text(SHOP, encoding="utf-8")
    work = tmp_path / "lavoro"
    work.mkdir()
    before = _tree(repository)
    kit = _Kit(work, protected=[repository])
    kit.apply(work / "nuovo")
    assert _tree(repository) == before
    assert {path.split("/")[0] for path, _ in _tree(work)} == {"nuovo"}
    home = Path(monthasdevmind.__file__).parent
    assert not [p for p in home.rglob("*.tmp")]


# ── contenuto ───────────────────────────────────────────────────────────────────────


def _rendered(text: str = SHOP, options: BootstrapOptions = OPTIONS) -> dict[str, str]:
    _, proposal, features = _built(text)
    bootstrapper = ApplicationBootstrapper()
    return dict(
        bootstrapper.render(
            bootstrapper.plan(proposal, features, options), proposal, features
        )
    )


def test_template_has_no_secret_local_path_or_undeclared_dependency():
    contents = _rendered(options=replace(OPTIONS, include_ci=True))
    joined = "\n".join(contents.values())
    for forbidden in (
        "sertor",
        ".env",
        "/home/",
        "C:\\",
        "token",
        "password",
        "api_key",
        str(Path.home()),
    ):
        assert forbidden not in joined.lower(), forbidden
    pyproject = contents["pyproject.toml"]
    assert "dependencies = []" in pyproject
    assert 'dev = ["pytest", "ruff"]' in pyproject
    assert "build-system" not in pyproject
    imports = {
        line.split()[1].split(".")[0]
        for text in (v for k, v in contents.items() if k.endswith(".py"))
        for line in text.splitlines()
        if line.startswith(("import ", "from "))
    }
    assert imports == {"importlib", "pytest", "negozio_demo"}


def test_placeholders_are_skipped_with_a_reason_that_names_the_requirements():
    requirements, _, _ = _built()
    contents = _rendered()
    fr3 = next(
        i.requirement_id for i in requirements.requirements if i.explicit_id == "FR-3"
    )
    placeholder = contents["tests/test_feature_ordini.py"]
    assert "@pytest.mark.skip(" in placeholder and "reason=" in placeholder
    assert "non implementato: funzionalità ordini" in placeholder and fr3 in placeholder
    # il segnaposto non è un'annotazione: un test saltato non deve risultare «testato»
    assert "# req:" not in placeholder
    assert (
        f"# req: {fr3}" in contents["src/negozio_demo/ordini/__init__.py"]
        or fr3 in contents["src/negozio_demo/ordini/__init__.py"]
    )
    card = contents["docs/features/f002-ordini.md"]
    assert (
        card.startswith("# F002 — Ordini\n") and "- [ ] dato un carrello pieno" in card
    )
    assert "```mermaid" in contents["docs/architecture.md"]
    assert "Nessuna funzionalità è implementata" in contents["README.md"]


def test_hostile_specification_text_never_becomes_code_or_a_path():
    hostile = SHOP.replace(
        "## Ordini",
        '## Ordini """; import os; os.system("touch /tmp/pwned") #\n\n'
        "- FR-7: il sistema deve usare password=hunter2segreto per `rm -rf /`\n\n"
        "## ../../etc/passwd",
    )
    contents = _rendered(hostile)
    for path, text in contents.items():
        check_relative_path(path)
        assert "hunter2segreto" not in text, path
        if path.endswith(".py"):
            compile(text, path, "exec")
            code = [
                line
                for line in text.splitlines()
                if line.strip() and not line.lstrip().startswith(("#", '"""'))
            ]
            assert not [
                line for line in code if "os.system" in line or "rm -rf" in line
            ], path
    assert not [
        path for path in contents if "etc" in path.split("/")[:-1] and "passwd" in path
    ]
    assert all(".." not in path for path in contents)


def test_fill_replaces_placeholders_literally_without_evaluating_anything():
    assert module._fill("a {{x}} b {{y}}", {"x": "{{y}}", "y": "${HOME} {0} %s"}) == (
        "a {{y}} b ${HOME} {0} %s"
    )
    with pytest.raises(KeyError):
        module._fill("{{ignoto}}", {})


# ── verifica ────────────────────────────────────────────────────────────────────────


class _FakeExecutor:
    def __init__(self, failing: tuple[str, ...] = ()) -> None:
        self.calls: list[tuple[str, tuple[str, ...], bool]] = []
        self._failing = failing

    def run(self, cwd, argv, *, offline=True):
        self.calls.append((str(cwd), tuple(argv), offline))
        bad = any(part in self._failing for part in argv)
        return CommandOutcome(
            tuple(argv), "failed" if bad else "passed", 1 if bad else 0
        )


def test_verify_runs_the_plan_commands_in_the_destination_and_reports_them(tmp_path):
    executor = _FakeExecutor()
    kit = _Kit(tmp_path, executor=executor)
    destination = tmp_path / "nuovo"
    result = kit.bootstrapper.verify(kit.plan, kit.apply(destination))

    assert (result.status, result.verification, result.reason_code) == (
        "applied",
        "passed",
        None,
    )
    assert [call[1] for call in executor.calls] == list(kit.plan.commands)
    assert {call[0] for call in executor.calls} == {str(destination.resolve())}
    assert all(call[2] is True for call in executor.calls)  # sempre senza rete
    assert [item.exit_code for item in result.command_results] == [0, 0]


def test_a_failed_command_is_propagated_and_deletes_nothing(tmp_path):
    kit = _Kit(tmp_path, executor=_FakeExecutor(failing=("ruff",)))
    destination = tmp_path / "nuovo"
    applied = kit.apply(destination)
    before = _tree(destination)
    result = kit.bootstrapper.verify(kit.plan, applied)

    assert (result.status, result.verification, result.reason_code) == (
        "failed",
        "failed",
        "command_failed",
    )
    assert [item.status for item in result.command_results] == ["passed", "failed"]
    assert _tree(destination) == before
    assert kit.audit[-1]["event"] == "verified" and kit.audit[-1]["status"] == "failed"


def test_no_command_is_reported_as_passed_without_being_run(tmp_path):
    no_executor = _Kit(tmp_path)
    result = no_executor.bootstrapper.verify(
        no_executor.plan, no_executor.apply(tmp_path / "a")
    )
    assert (result.verification, result.status) == ("not_run", "applied")
    assert {item.status for item in result.command_results} == {"not_run"}

    executor = _FakeExecutor()
    denied = _Kit(tmp_path, executor=executor, policy=ExplicitPolicy(write=True))
    result = denied.bootstrapper.verify(denied.plan, denied.apply(tmp_path / "b"))
    assert (result.status, result.reason_code) == ("failed", "policy_denied")
    assert {item.status for item in result.command_results} == {"denied"}
    assert executor.calls == []


def test_network_is_used_only_with_declared_dependencies_and_explicit_consent(tmp_path):
    class _WithDeps(PythonUvTemplate):
        name = "con-dipendenze"
        runtime_dependencies = ("httpx",)

    def run(policy, allow):
        executor = _FakeExecutor()
        _, proposal, features = _built()
        approvals = InMemoryApprovals()
        bootstrapper = ApplicationBootstrapper(
            workspaces=IsolatedDestination(tmp_path),
            approvals=approvals,
            executor=executor,
            policy=policy,
            templates=TemplateRegistry([_WithDeps()]),
        )
        plan = bootstrapper.plan(
            proposal, features, replace(OPTIONS, template="con-dipendenze")
        )
        assert plan.commands[0] == ("uv", "sync")
        assert "runtime_dependencies_need_network" in plan.risks
        destination = tmp_path / f"d{len(list(tmp_path.iterdir()))}"
        grant = approvals.issue(plan.plan_hash, str(destination.resolve()))
        applied = bootstrapper.apply(plan, grant, destination)
        return bootstrapper.verify(plan, applied, allow_network=allow), executor

    full = ExplicitPolicy(write=True, commands=True, network=True)
    for policy, allow in (
        (ExplicitPolicy(write=True, commands=True), True),
        (full, False),
    ):
        result, executor = run(policy, allow)
        assert result.command_results[0].reason == "network_not_allowed"
        assert result.status == "failed" and ("uv", "sync") not in [
            c[1] for c in executor.calls
        ]
        assert all(call[2] is True for call in executor.calls)
    result, executor = run(full, True)
    assert result.verification == "passed" and executor.calls[0][1:] == (
        ("uv", "sync"),
        False,
    )


def test_subprocess_executor_never_uses_a_shell_and_redacts_the_output(tmp_path):
    seen = {}

    def fake_run(argv, **kwargs):
        seen.update(kwargs, argv=argv)
        return subprocess.CompletedProcess(
            argv, 3, stdout="x" * 9000, stderr=" password=hunter2segreto"
        )

    executor = SubprocessExecutor(
        run=fake_run, environ={"PATH": "/bin", "SEGRETO_API_KEY": "k"}
    )
    outcome = executor.run(tmp_path, ("uv", "run", "pytest", "-q"))
    assert (outcome.status, outcome.exit_code) == ("failed", 3)
    assert seen["shell"] is False and seen["argv"] == ["uv", "run", "pytest", "-q"]
    assert seen["env"] == {"PATH": "/bin", "UV_OFFLINE": "1"}
    assert seen["cwd"] == str(tmp_path) and seen["timeout"] == 600.0
    assert "hunter2segreto" not in outcome.output and len(outcome.output) <= 4000
    assert (
        "UV_OFFLINE"
        not in SubprocessExecutor(run=fake_run, environ={})
        .run(tmp_path, ("x",), offline=False)
        .output
    )
    assert "UV_OFFLINE" not in seen["env"]

    def missing(argv, **kwargs):
        raise FileNotFoundError(argv[0])

    def slow(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 1)

    assert (
        SubprocessExecutor(run=missing).run(tmp_path, ("uv",)).reason
        == "command_not_found"
    )
    assert SubprocessExecutor(run=slow).run(tmp_path, ("uv",)).status == "timed_out"


def test_generated_skeleton_really_passes_its_own_tests_and_lint(tmp_path):
    """Il giro vero: scheletro scritto su disco, poi pytest e ruff avviati davvero."""
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    kit.apply(destination)
    executor = SubprocessExecutor(timeout_seconds=120)
    tests = executor.run(
        destination, (sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider")
    )
    assert tests.status == "passed", tests.output
    assert "3 passed, 2 skipped" in tests.output
    lint = executor.run(
        destination, (sys.executable, "-m", "ruff", "check", "--no-cache", ".")
    )
    if lint.status == "error" or "No module named ruff" in lint.output:
        pytest.skip("ruff non è disponibile come modulo in questo ambiente")
    assert lint.status == "passed", lint.output
    style = executor.run(
        destination,
        (sys.executable, "-m", "ruff", "format", "--no-cache", "--check", "."),
    )
    assert style.status == "passed", style.output


# ── registro ────────────────────────────────────────────────────────────────────────


def test_audit_records_plan_grant_destination_and_outcome(tmp_path):
    kit = _Kit(tmp_path, executor=_FakeExecutor())
    destination = tmp_path / "nuovo"
    assert _refused(kit, destination, grant=None) == "approval_required"
    result = kit.bootstrapper.verify(kit.plan, kit.apply(destination))

    events = [entry["event"] for entry in kit.audit]
    assert events == ["refused", "grant_consumed", "applied", "verified"]
    assert {entry["plan_hash"] for entry in kit.audit} == {kit.plan.plan_hash}
    assert kit.audit[0]["reason"] == "approval_required"
    assert kit.audit[1]["grant_id"] == result.grant_id
    assert kit.audit[2]["destination"] == str(destination.resolve())
    assert len(kit.audit[2]["written"]) == len(kit.plan.files)
    json.dumps(kit.audit)


def test_pure_module_starts_no_process_and_opens_no_connection():
    source = Path(module.__file__).read_text(encoding="utf-8")
    imports = [
        line for line in source.split("\n") if line.startswith(("import ", "from "))
    ]
    forbidden = ("subprocess", "socket", "urllib", "http.client", "requests", "shutil")
    assert not [line for line in imports if any(name in line for name in forbidden)]
    assert "shell=True" not in source and "rmtree" not in source


def test_the_approval_registry_checks_plan_action_and_target_by_itself():
    """Il registro non si fida di chi lo chiama: uno scope diverso non consuma nulla."""
    approvals = InMemoryApprovals(clock=lambda: NOW)
    grant = approvals.issue("a" * 64, "/dest")
    scope = {"plan_hash": "a" * 64, "action": ACTION, "target": "/dest"}
    for wrong in ({"plan_hash": "b" * 64}, {"action": "altro"}, {"target": "/altrove"}):
        assert (
            approvals.consume(grant.grant_id, **{**scope, **wrong})
            == "grant_scope_mismatch"
        )
    assert approvals.consume("GRT-ignoto", **scope) == "grant_unknown"
    assert approvals.consume(grant.grant_id, **scope) is None  # non era stato bruciato
    assert approvals.consume(grant.grant_id, **scope) == "grant_already_used"


@pytest.mark.skipif(
    os.name == "nt", reason="i collegamenti simbolici richiedono privilegi su Windows"
)
def test_a_symlink_that_stays_inside_the_destination_is_refused_too(tmp_path):
    root = tmp_path / "dest"
    (root / "vera").mkdir(parents=True)
    (root / "docs").symlink_to(root / "vera", target_is_directory=True)
    with pytest.raises(BootstrapError) as caught:
        module._write_exclusive(root, "docs/a.md", "testo\n")
    assert caught.value.reason_code == "path_rejected"
    assert _tree(root / "vera") == []


# ── difetti trovati dalla revisione indipendente del 23/12 ──────────────────────────


def test_a_plan_altered_after_hashing_is_refused_before_writing_or_verifying(tmp_path):
    """Stesso hash, file e comandi diversi: il permesso del piano vero non lo copre."""
    executor = _FakeExecutor()
    kit = _Kit(tmp_path, executor=executor)
    destination = tmp_path / "nuovo"
    evil_file = replace(kit.plan.files[0], relative_path="conftest.py")
    for forged in (
        replace(kit.plan, files=(*kit.plan.files[1:], evil_file)),
        replace(kit.plan, commands=(("sh", "-c", "true"),)),
        replace(kit.plan, declared_runtime_dependencies=("httpx",)),
        replace(kit.plan, options=replace(kit.plan.options, project_name="altro")),
    ):
        assert forged.plan_hash == kit.plan.plan_hash
        contents = dict(kit.bootstrapper.render(kit.plan, kit.proposal, kit.features))
        contents["conftest.py"] = contents[kit.plan.files[0].relative_path]
        with pytest.raises(BootstrapError) as caught:
            kit.bootstrapper.apply(
                forged, kit.grant(destination), destination, contents=contents
            )
        assert caught.value.reason_code == "plan_mismatch"
        assert not destination.exists()
    applied = kit.apply(destination)
    with pytest.raises(BootstrapError):
        kit.bootstrapper.verify(
            replace(kit.plan, commands=(("sh", "-c", "true"),)), applied
        )
    assert executor.calls == []
    assert kit.plan.computed_hash() == kit.plan.plan_hash


def test_verify_runs_only_on_what_this_instance_really_applied(tmp_path):
    """Un esito costruito a mano non fa avviare comandi in una cartella qualunque."""
    executor = _FakeExecutor()
    kit = _Kit(tmp_path, executor=executor)
    victim = tmp_path / "repo-analizzato"
    victim.mkdir()
    for forged in (
        module.BootstrapResult(
            status="applied",
            written=(),
            command_results=(),
            reason_code=None,
            destination=str(victim),
            plan_hash=kit.plan.plan_hash,
            grant_id="GRT-x",
        ),
        module.BootstrapResult(
            status="applied",
            written=kit.plan.files,
            command_results=(),
            reason_code=None,
            destination=str(victim),
            plan_hash=kit.plan.plan_hash,
        ),
    ):
        with pytest.raises(BootstrapError) as caught:
            kit.bootstrapper.verify(kit.plan, forged)
        assert caught.value.reason_code == "approval_required"
    applied = kit.apply(tmp_path / "nuovo")
    with pytest.raises(BootstrapError):
        kit.bootstrapper.verify(kit.plan, replace(applied, destination=str(victim)))
    with pytest.raises(BootstrapError):
        kit.bootstrapper.verify(kit.plan, replace(applied, grant_id="GRT-altro"))
    # un'altra istanza non eredita ciò che non ha scritto
    with pytest.raises(BootstrapError):
        _Kit(tmp_path, executor=executor).bootstrapper.verify(kit.plan, applied)
    assert executor.calls == []
    assert (
        kit.bootstrapper.verify(kit.plan, applied).verification == "passed"
    )  # l'innocente


def test_identifiers_that_are_not_identifiers_are_refused_not_written_into_code():
    _, proposal, features = _built()
    first = proposal.components[0]
    bootstrapper = ApplicationBootstrapper()
    payload = 'x"""\nimport os\nos.system("true")\n"""'
    for bad in (
        replace(first, component_id=payload),
        replace(first, kind='module"""\nimport os'),
        replace(first, requirement_ids=("REQ-1\nimport os",)),
    ):
        forged = replace(proposal, components=(bad, *proposal.components[1:]))
        with pytest.raises(BootstrapError) as caught:
            bootstrapper.plan(forged, features, OPTIONS)
        assert caught.value.reason_code == "architecture_invalid"
    feature = features.features[0]
    for bad in (
        replace(feature, feature_key='k"\n'),
        replace(feature, requirement_ids=("REQ-1\nraise SystemExit",)),
    ):
        forged = replace(features, features=(bad, *features.features[1:]))
        with pytest.raises(BootstrapError) as caught:
            bootstrapper.plan(proposal, forged, OPTIONS)
        assert caught.value.reason_code == "plan_invalid"
    bootstrapper.plan(proposal, features, OPTIONS)  # gli identificativi veri passano


def test_no_component_is_lost_when_sanitized_names_collide():
    assert module._unique(["m_2fa", "m_2fa", "m_2fa_2"]) == [
        "m_2fa",
        "m_2fa_2",
        "m_2fa_2_2",
    ]
    assert module._unique(["a", "b", "a", "a"]) == ["a", "b", "a_2", "a_3"]
    text = (
        "# S\n\n## 2FA\n\n- FR-1: il sistema deve chiedere un codice\n\n"
        "## M 2FA\n\n- FR-2: il sistema deve inviare un codice\n\n"
        "## M 2FA 2\n\n- FR-3: il sistema deve scadere un codice\n"
    )
    _, proposal, features = _built(text)
    plan = ApplicationBootstrapper().plan(proposal, features, OPTIONS)
    paths = [item.relative_path for item in plan.files]
    packages = [
        p for p in paths if p.startswith("src/negozio_demo/") and p.count("/") == 3
    ]
    tests = [p for p in paths if p.startswith("tests/test_feature_")]
    assert len(packages) == len(proposal.components) == 3
    assert len(tests) == len(features.features) == 3


@pytest.mark.parametrize("name", ["pytest", "importlib", "json", "tests", "os", "ruff"])
def test_a_package_name_that_would_shadow_a_module_is_refused(name):
    with pytest.raises(BootstrapError) as caught:
        BootstrapOptions(name)
    assert caught.value.reason_code == "invalid_bootstrap_options"
    with pytest.raises(BootstrapError):
        BootstrapOptions("demo", package_name=name)
    BootstrapOptions("demo-" + name)


def test_interruption_and_a_failing_audit_never_look_like_a_clean_result(
    tmp_path, monkeypatch
):
    kit = _Kit(tmp_path)
    destination = tmp_path / "nuovo"
    grant = kit.grant(destination)
    real = module._write_exclusive
    calls = {"n": 0}

    def interrupted(root, relative, text, **kwargs):
        calls["n"] += 1
        if calls["n"] == 4:
            raise KeyboardInterrupt
        return real(root, relative, text, **kwargs)

    monkeypatch.setattr(module, "_write_exclusive", interrupted)
    with pytest.raises(KeyboardInterrupt):
        kit.bootstrapper.apply(kit.plan, grant, destination)
    monkeypatch.undo()
    last = kit.audit[-1]
    assert (last["event"], last["reason"]) == ("partial", "interrupted")
    assert last["written"] == [item.relative_path for item in kit.plan.files[:3]]
    assert len(_tree(destination)) == 3

    # il registro smette di rispondere dopo il consumo del permesso
    def flaky(entry):
        if entry["event"] == "applied":
            raise OSError("registro pieno")

    approvals = InMemoryApprovals()
    bootstrapper = ApplicationBootstrapper(
        workspaces=IsolatedDestination(tmp_path),
        approvals=approvals,
        executor=_FakeExecutor(),
        policy=ExplicitPolicy(write=True, commands=True),
        audit=flaky,
    )
    plan = bootstrapper.plan(kit.proposal, kit.features, OPTIONS)
    other = tmp_path / "altro"
    result = bootstrapper.apply(
        plan, approvals.issue(plan.plan_hash, str(other.resolve())), other
    )
    assert (result.status, result.reason_code) == ("failed", "audit_failed")
    assert result.written == plan.files and len(_tree(other)) == len(plan.files)
    with pytest.raises(BootstrapError):
        bootstrapper.verify(plan, result)


def test_executor_survives_binary_output_and_stops_the_whole_process_group(tmp_path):
    executor = SubprocessExecutor(timeout_seconds=30)
    noisy = executor.run(
        tmp_path,
        (sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'ok \\xff fine')"),
    )
    assert noisy.status == "passed" and "ok" in noisy.output and "fine" in noisy.output
    if os.name != "posix":
        pytest.skip("il gruppo di processi si ferma solo su POSIX")
    marker = tmp_path / "nipote.txt"
    child = f"import time; time.sleep(2); open({str(marker)!r}, 'w').write('vivo')"
    parent = (
        "import subprocess, sys, time; "
        f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(30)"
    )
    slow = SubprocessExecutor(timeout_seconds=0.5).run(
        tmp_path, (sys.executable, "-c", parent)
    )
    assert (slow.status, slow.reason) == ("timed_out", "timeout")
    time.sleep(3)
    assert not marker.exists()
