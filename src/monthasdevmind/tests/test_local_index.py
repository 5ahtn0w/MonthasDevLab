"""Indice locale (F012 Linux V1) e ricerca: casi positivi e negativi, senza rete."""

import json
import math
import os
from pathlib import Path

import pytest

from monthasdevmind.knowledge.embedding_contract import EmbeddingConfigurationError
from monthasdevmind.knowledge.embeddings import DeterministicHashProvider
from monthasdevmind.knowledge.embeddings_ollama import OllamaEmbeddingProvider, _unit
from monthasdevmind.knowledge.local_index import (
    index_repository,
    knowledge_database,
    search_repository,
)

pytestmark = pytest.mark.skipif(
    os.name == "nt", reason="perimetro V1 POSIX a utente singolo"
)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "fusion.py").write_text(
        "def reciprocal_rank_fusion(rankings):\n    return sorted(rankings)\n"
    )
    (root / "README.md").write_text(
        "# Progetto\n\nGuida di installazione del server.\n"
    )
    state = tmp_path / "stato"
    return root, state


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file()
    }


def test_first_run_indexes_every_eligible_file_without_touching_the_repository(repo):
    root, state = repo
    before = _snapshot(root)
    report = index_repository(root, state)
    assert (report.indexed, report.unchanged, report.removed, report.failed) == (
        2,
        0,
        0,
        [],
    )
    assert report.chunks >= 2 and report.embedded_chunks == 0
    assert _snapshot(root) == before
    assert knowledge_database(state, root).exists()
    assert not any(knowledge_database(state, root).parent == p for p in root.parents)


def test_second_run_is_incremental_and_detects_edits_and_deletions(repo):
    root, state = repo
    index_repository(root, state)
    assert (
        index_repository(root, state).indexed,
        index_repository(root, state).unchanged,
    ) == (0, 2)
    (root / "README.md").write_text("# Progetto\n\nNuova guida.\n")
    edited = index_repository(root, state)
    assert (edited.indexed, edited.unchanged) == (1, 1)
    (root / "pkg" / "fusion.py").unlink()
    removed = index_repository(root, state)
    assert (removed.indexed, removed.unchanged, removed.removed) == (0, 1, 1)
    _, hits = search_repository(root, state, "reciprocal_rank_fusion", mode="lexical")
    assert hits == []


def test_lexical_search_finds_the_file_and_line(repo):
    root, state = repo
    index_repository(root, state)
    mode, hits = search_repository(root, state, "reciprocal_rank_fusion")
    assert mode == "lexical"
    assert hits[0].path == "pkg/fusion.py" and hits[0].start_line == 1


def test_hybrid_needs_every_chunk_embedded_and_falls_back_to_lexical_otherwise(repo):
    root, state = repo
    provider = DeterministicHashProvider()
    index_repository(root, state)
    with pytest.raises(LookupError):
        search_repository(
            root, state, "installazione", mode="hybrid", provider=provider
        )
    assert (
        search_repository(root, state, "installazione", provider=provider)[0]
        == "lexical"
    )
    report = index_repository(root, state, provider=provider)
    assert report.indexed == 2  # spazio nuovo: pipeline diversa, tutto ripubblicato
    assert report.embedded_chunks == report.chunks
    mode, hits = search_repository(root, state, "installazione", provider=provider)
    assert mode == "hybrid" and hits and hits[0].path == "README.md"
    mode, _ = search_repository(
        root, state, "installazione", mode="semantic", provider=provider
    )
    assert mode == "semantic"


def test_missing_index_and_shared_state_dir_are_refused(repo, tmp_path):
    root, state = repo
    with pytest.raises(FileNotFoundError):
        search_repository(root, state, "x")
    shared = tmp_path / "condivisa"
    shared.mkdir(mode=0o777)
    shared.chmod(0o777)
    with pytest.raises(PermissionError):
        index_repository(root, shared)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.invalid:11434",
        "https://127.0.0.1:11434",
        "http://10.0.0.1:11434",
        "http://127.0.0.1:11434/api",
    ],
)
def test_ollama_provider_refuses_non_local_endpoints(url):
    with pytest.raises(EmbeddingConfigurationError):
        OllamaEmbeddingProvider(url=url)


def _fake_ollama(monkeypatch):
    from monthasdevmind.knowledge import embeddings_ollama

    sent = []

    def post(url, payload, timeout):
        sent.append(payload)
        return {"embeddings": [[1.0, 0.0] for _ in payload["input"]]}

    monkeypatch.setattr(embeddings_ollama, "_post", post)
    monkeypatch.setattr(embeddings_ollama, "_post_tags", lambda base, timeout: [])
    return sent


def test_ollama_thread_limit_is_sent_only_when_configured(monkeypatch):
    sent = _fake_ollama(monkeypatch)
    OllamaEmbeddingProvider().embed_texts(["a"])
    assert all("options" not in payload for payload in sent) and len(sent) == 2
    sent.clear()
    OllamaEmbeddingProvider(threads=2).embed_texts(["a"])
    assert [payload["options"] for payload in sent] == [{"num_thread": 2}] * 2


@pytest.mark.parametrize("threads", [-1, 65, 2.0, True])
def test_ollama_thread_limit_is_validated(monkeypatch, threads):
    _fake_ollama(monkeypatch)
    with pytest.raises(EmbeddingConfigurationError):
        OllamaEmbeddingProvider(threads=threads)


def test_ollama_vectors_are_unit_length_within_contract_tolerance():
    vector = _unit([3.0, 4.0, 1e-9, 7.5], 4)
    assert abs(math.sqrt(math.fsum(v * v for v in vector)) - 1.0) <= 1e-12


def test_search_after_an_edit_reports_a_stale_index_until_reindexed(repo, capsys):
    from monthasdevmind.cli import ExitCode, main

    root, state = repo
    index_repository(root, state)
    (root / "pkg" / "fusion.py").write_text("def altro():\n    return 2\n")
    argv = [
        "search",
        "reciprocal_rank_fusion",
        "--repository",
        str(root),
        "--state-dir",
        str(state),
        "--mode",
        "lexical",
        "--json",
    ]
    assert main(argv) == ExitCode.SOURCE_CHANGED
    assert "index_stale" in capsys.readouterr().out
    index_repository(root, state)
    assert main(argv) == ExitCode.OK


def test_missing_provider_never_silently_drops_the_semantic_index(repo):
    from monthasdevmind.knowledge.local_index import EmbeddingsRequiredError

    root, state = repo
    provider = DeterministicHashProvider()
    index_repository(root, state, provider=provider)
    with pytest.raises(EmbeddingsRequiredError):
        index_repository(root, state)  # Ollama spento: rifiuto, vettori intatti
    assert (
        search_repository(root, state, "installazione", provider=provider)[0]
        == "hybrid"
    )
    report = index_repository(root, state, lexical_only=True)  # consenso esplicito
    assert report.indexed == 2 and report.embedded_chunks == 0


def test_interrupted_run_is_recovered_and_deleted_files_leave_the_index(repo):
    from monthasdevmind.knowledge.local_index import IncompleteIndexError

    root, state = repo

    def stop_after_first(name, kind):
        if kind == "indexed":
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        index_repository(root, state, on_file=stop_after_first)
    with pytest.raises(IncompleteIndexError):
        search_repository(root, state, "installazione")
    (root / "README.md").unlink()  # il primo pubblicato, in ordine alfabetico
    report = index_repository(root, state)
    assert report.complete and report.removed == 1
    _, hits = search_repository(root, state, "reciprocal_rank_fusion")
    assert hits and {hit.path for hit in hits} == {"pkg/fusion.py"}


def test_files_over_the_size_limit_are_not_indexed_and_leave_when_they_grow(repo):
    root, state = repo
    big = root / "pkg" / "dati.py"
    big.write_text("x = 1\n")
    assert index_repository(root, state).indexed == 3
    big.write_text("x = 1\n" * 200_000)  # oltre 1 MiB, limite F004
    report = index_repository(root, state)
    assert report.complete and report.removed == 1 and report.unchanged == 2


def test_files_with_more_chunks_than_one_embedding_call_are_split(repo):
    root, state = repo
    (root / "lungo.md").write_text("parola " * 6000)
    report = index_repository(
        root, state, provider=DeterministicHashProvider(), chunk_size=100, overlap=0
    )
    assert report.complete and report.embedded_chunks == report.chunks > 256


def test_a_timed_out_batch_is_split_until_it_fits(repo):
    from monthasdevmind.knowledge.embeddings import EmbeddingTimeoutError

    calls: list[int] = []

    class SlowOnBigBatches(DeterministicHashProvider):
        def embed_texts(self, texts, **kwargs):
            texts = tuple(texts)
            calls.append(len(texts))
            if len(texts) > 2:
                raise EmbeddingTimeoutError()
            return super().embed_texts(texts, **kwargs)

    root, state = repo
    (root / "lungo.md").write_text("parola " * 400)
    provider = SlowOnBigBatches()
    report = index_repository(root, state, provider=provider, chunk_size=100, overlap=0)
    assert report.complete and report.embedded_chunks == report.chunks
    assert max(calls) > 2 and min(calls) <= 2


def test_index_builds_the_code_graph_incrementally_before_embeddings(repo):
    from monthasdevmind.intelligence.graph import GraphStore
    from monthasdevmind.knowledge.local_index import graph_database

    root, state = repo
    first = index_repository(root, state)
    assert (first.graph_files, first.graph_updated) == (
        1,
        1,
    )  # solo pkg/fusion.py è Python
    again = index_repository(root, state)
    assert (again.graph_files, again.graph_updated) == (1, 0)
    (root / "pkg" / "altro.py").write_text(
        "from pkg.fusion import reciprocal_rank_fusion\n"
    )
    grown = index_repository(root, state)
    assert (grown.graph_files, grown.graph_updated) == (2, 1)
    graph = GraphStore(graph_database(state, root)).load()
    assert graph.node("symbol:pkg.fusion.reciprocal_rank_fusion") is not None
    (root / "pkg" / "fusion.py").unlink()
    index_repository(root, state)
    assert (
        GraphStore(graph_database(state, root)).load().node("module:pkg.fusion") is None
    )


def test_index_declares_python_files_with_syntax_errors_on_every_run(repo):
    root, state = repo
    (root / "pkg" / "rotto.py").write_text("def rotto(:\n")
    first = index_repository(root, state)
    assert not first.complete and first.graph_failed == [
        ("pkg/rotto.py", "syntax_error")
    ]
    again = index_repository(root, state)
    assert again.graph_updated == 0 and again.graph_failed == [
        ("pkg/rotto.py", "syntax_error")
    ]


# ── directory di stato esposta: configurazione da correggere, non errore interno ──


@pytest.mark.skipif(os.name != "posix", reason="permessi POSIX")
def test_index_explains_a_state_dir_reachable_by_others(tmp_path, capsys, monkeypatch):
    from monthasdevmind.cli import ExitCode, main
    from monthasdevmind.cli_local import state_dir_exposed

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("x = 1\n")
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o775)
    exposed = shared / "state"
    argv = ["index", str(repo), "--no-embeddings", "--json", "--state-dir"]
    assert main([*argv, str(exposed)]) == ExitCode.CONFIGURATION
    error = json.loads(capsys.readouterr().out)["error"]
    assert error["kind"] == "state_dir_exposed" and state_dir_exposed(exposed)
    # stessa cartella con lo sticky bit (come /tmp): non è esposta
    shared.chmod(0o1777)
    assert not state_dir_exposed(exposed)
    # il caso buono accanto: cartella privata, l'indice si fa
    private = tmp_path / "private" / "state"
    private.parent.mkdir(mode=0o700)
    assert not state_dir_exposed(private)
    assert main([*argv, str(private)]) == ExitCode.OK
