"""M7 — regressioni dalla revisione indipendente del 23/12: ogni test fallisce senza la
correzione corrispondente, e accanto al colpevole c'è l'innocente che deve passare."""

import dataclasses
import math
import sqlite3
from types import SimpleNamespace as NS

import pytest

from monthasdevmind.recommendations.generator import (
    Category,
    GenerationInput,
    Recommendation,
    RecommendationGenerator,
    Severity,
    Suggestion,
    plain,
)
from monthasdevmind.recommendations.history import (
    HistoryError,
    RecommendationQuery,
    RecommendationRepository,
    decision_digest,
)
from monthasdevmind.recommendations.scoring import (
    FACTORS,
    RecommendationScorer,
    ScoringConfigError,
    ScoringPolicy,
)


def _finding(rule="MDM001", file="a.py", line=3, evidence="x"):
    return NS(
        rule_id=rule,
        file=file,
        line=line,
        severity="warning",
        tool="mdm",
        evidence=evidence,
        message="m",
    )


def _gen(snapshot="s1", findings=None, adapter=None):
    quality = NS(findings=[_finding()] if findings is None else findings, complete=True)
    return RecommendationGenerator(adapter=adapter).generate(
        GenerationInput(snapshot, quality=quality)
    )


class _Adapter:
    name = "llm"

    def __init__(self, suggestion):
        self.suggestion = suggestion

    def suggest(self, recs):
        return [self.suggestion]


def _suggestion(title, solution, files=("app/auth.py",)):
    return Suggestion(
        Category.MAINTAINABILITY,
        Severity.LOW,
        title,
        "motivo",
        "app/auth.py",
        files,
        solution,
        ("i test restano verdi",),
    )


@pytest.fixture
def repo(tmp_path):
    return RecommendationRepository(tmp_path / "r.sqlite", project_id="p1")


def _accepted(repo, result):
    (stream,) = repo.record_snapshot(result, actor="a").created
    repo.append(stream, "accepted", expected_version=1, actor="ada", origin="cli")
    return stream


# ── la lettura rivalida ──


def _raw_insert(repo, stream, version, event, payload="{}"):
    with sqlite3.connect(repo.path) as conn:
        project, fingerprint = conn.execute(
            "SELECT project, fingerprint FROM events WHERE stream = ? LIMIT 1",
            (stream,),
        ).fetchone()
        conn.execute(
            "INSERT INTO events (project, stream, version, type, actor, origin,"
            " occurred_at, fingerprint, payload) VALUES (?, ?, ?, ?, 'x', 'x',"
            " '2020-01-01T00:00:00+00:00', ?, ?)",
            (project, stream, version, event, fingerprint, payload),
        )


@pytest.mark.parametrize(
    ("version", "event"),
    [(7, "accepted"), (3, "accepted"), (3, "implemented"), (3, "created")],
)
def test_hand_inserted_event_is_a_corrupt_stream_not_a_state(repo, version, event):
    (stream,) = repo.record_snapshot(_gen(), actor="a").created
    repo.append(stream, "rejected", expected_version=1, actor="ada", origin="cli")
    assert str(repo.get(stream).status) == "rejected"  # l'innocente si legge
    _raw_insert(repo, stream, version, event)
    with pytest.raises(HistoryError) as error:
        repo.get(stream)
    assert error.value.code == "corrupt_stream"
    with pytest.raises(HistoryError):
        repo.views()


def test_hand_inserted_unreadable_payload_is_a_domain_error(repo):
    (stream,) = repo.record_snapshot(_gen(), actor="a").created
    _raw_insert(repo, stream, 2, "updated", '{"recommendation": {}}')
    for read in (lambda: repo.get(stream), repo.views, repo.trend):
        with pytest.raises(HistoryError) as error:
            read()
        assert error.value.code == "corrupt_stream"


# ── un'accettazione vale per il contenuto letto ──


def test_accepted_reopens_when_the_substance_changes(repo):
    first = _suggestion("Rinominare la variabile x", "Rinominare x in utente")
    other = _suggestion(
        "Togliere il controllo dei permessi",
        "Rimuovere check_permission",
        ("app/auth.py", "deploy/prod.env"),
    )
    stream = _accepted(repo, _gen("s1", [], _Adapter(first)))
    summary = repo.record_snapshot(_gen("s2", [], _Adapter(other)), actor="cron")
    view = repo.get(stream)
    assert str(view.status) == "open"
    assert view.recommendation.title == "Togliere il controllo dei permessi"
    assert summary.reopened == [stream] and summary.updated == []
    assert summary.to_json()["counts"]["reopened"] == 1
    # va decisa di nuovo, e si può
    repo.append(stream, "accepted", expected_version=3, actor="ada", origin="cli")
    assert str(repo.get(stream).status) == "accepted"


def test_accepted_survives_a_recurrence_of_the_same_substance(repo):
    stream = _accepted(repo, _gen("s1"))
    more = [_finding(), _finding(line=40, evidence="y")]
    summary = repo.record_snapshot(_gen("s2", more), actor="cron")
    view = repo.get(stream)
    assert str(view.status) == "accepted" and view.version == 3
    assert len(view.recommendation.evidence) == 2  # il contenuto si aggiorna
    assert summary.updated == [stream] and summary.reopened == []


def test_rejected_stays_closed_when_the_substance_changes(repo):
    first = _suggestion("Rinominare x", "Rinominare x in utente")
    other = _suggestion("Tutt'altro", "Altra soluzione")
    (stream,) = repo.record_snapshot(_gen("s1", [], _Adapter(first)), actor="a").created
    repo.append(stream, "rejected", expected_version=1, actor="ada", origin="cli")
    summary = repo.record_snapshot(_gen("s2", [], _Adapter(other)), actor="cron")
    assert str(repo.get(stream).status) == "rejected"
    assert summary.observed_closed == [stream]


def test_decision_digest_ignores_snapshot_and_evidence_only():
    (one,) = _gen("s1").recommendations
    (two,) = _gen("s2", [_finding(), _finding(line=9, evidence="z")]).recommendations
    assert decision_digest(one) == decision_digest(two)
    changed = dataclasses.replace(one, proposed_solution="altro")
    assert decision_digest(one) != decision_digest(changed)


# ── ciò che si scrive deve potersi rileggere ──


def test_manual_updated_cannot_swap_or_poison_a_stream(repo):
    stream = _accepted(repo, _gen())
    (stranger,) = _gen(
        "s1", [_finding(rule="bare-except", file="b.py")]
    ).recommendations
    for payload, code in (
        ({"recommendation": stranger.to_json()}, "fingerprint_mismatch"),
        ({"recommendation": {}}, "invalid_recommendation"),
        ({"recommendation": "testo"}, "invalid_recommendation"),
    ):
        with pytest.raises(HistoryError) as error:
            repo.append(
                stream,
                "updated",
                expected_version=2,
                actor="x",
                origin="lib",
                payload=payload,
            )
        assert error.value.code == code
    view = repo.get(stream)  # niente è entrato, e il progetto si legge ancora
    assert (str(view.status), view.version) == ("accepted", 2)
    assert len(repo.views()) == 1


@pytest.mark.parametrize("field", ["impact", "change_risk"])
@pytest.mark.parametrize("value", [math.nan, -1, True, "enorme"])
def test_from_json_refuses_unmeasurable_values(field, value):
    (rec,) = _gen().recommendations
    with pytest.raises(ValueError):
        Recommendation.from_json({**rec.to_json(), field: value})
    for good in (
        {"impact": 3, "change_risk": "low"},
        {"impact": None, "change_risk": None},
    ):
        assert Recommendation.from_json({**rec.to_json(), **good})


def test_superseded_by_itself_is_refused(repo):
    (stream,) = repo.record_snapshot(_gen(), actor="a").created
    with pytest.raises(HistoryError) as error:
        repo.append(
            stream,
            "superseded",
            expected_version=1,
            actor="x",
            origin="cli",
            payload={"superseded_by": stream},
        )
    assert error.value.code == "superseded_by_self"


# ── una raccomandazione non registrabile non blocca le altre ──


@pytest.mark.parametrize(
    ("extra", "code"),
    [
        (
            [
                _finding("ruff:E501", "generato/dati.py", i, "riga lunga " + "x" * 60)
                for i in range(1, 601)
            ],
            "payload_too_large",
        ),
        (
            [_finding("bare-except", "notebooks/sk-learn-pipeline-utils.py")],
            "secret_in_payload",
        ),
    ],
)
def test_unrecordable_recommendation_is_reported_and_the_rest_enters(repo, extra, code):
    result = _gen("s1", [_finding(), *extra])
    summary = repo.record_snapshot(result, actor="a")
    assert [reason for _, reason in summary.skipped] == [code]
    assert len(summary.created) == len(result.recommendations) - 1 >= 1
    assert len(repo.views()) == len(summary.created)
    assert summary.to_json()["skipped"][0]["reason"] == code


def test_same_fingerprint_twice_in_one_result_is_one_stream(repo):
    result = _gen()
    (rec,) = result.recommendations
    result.recommendations = (rec, dataclasses.replace(rec))
    summary = repo.record_snapshot(result, actor="a")
    assert len(summary.created) == 1 and summary.unchanged == summary.created


# ── punteggi, filtri, terminale ──


def test_scoring_refuses_non_integer_impact_and_overflowing_weights():
    (rec,) = _gen().recommendations
    with pytest.raises(ScoringConfigError):
        RecommendationScorer().breakdown(dataclasses.replace(rec, impact=math.nan))
    assert RecommendationScorer().breakdown(dataclasses.replace(rec, impact=3))
    with pytest.raises(ScoringConfigError):
        ScoringPolicy("enorme", dict.fromkeys(FACTORS, 1e308))
    assert ScoringPolicy("piano", dict.fromkeys(FACTORS, 1.0))


def test_unknown_filter_is_refused_not_answered_with_zero(repo):
    repo.record_snapshot(_gen(), actor="a")
    for bad in ({"category": "maintainabilty"}, {"severity": "altissima"}):
        with pytest.raises(HistoryError):
            RecommendationQuery(**bad)
    assert repo.query(RecommendationQuery(category="maintainability")).total == 1


def test_control_characters_never_reach_a_title():
    hostile = "a.py\x1b[1A\x1b[2K\x1b[G falso accepted"
    (rec,) = _gen("s1", [_finding(file=hostile)]).recommendations
    assert "\x1b" not in rec.title and "\x1b" not in rec.description
    assert plain("riga\x1b[2K\x07 pulita") == "riga[2K pulita"
    assert plain("città — già") == "città — già"  # gli accenti restano


# ── secondo giro: i lievi ──


def test_going_back_to_an_earlier_snapshot_realigns_the_content(repo):
    one = [_finding()]
    three = [
        _finding(),
        _finding(line=200, evidence="y"),
        _finding(line=700, evidence="z"),
    ]
    (stream,) = repo.record_snapshot(_gen("s1", one), actor="a").created
    repo.record_snapshot(_gen("s2", three), actor="a")
    assert len(repo.get(stream).recommendation.evidence) == 3
    summary = repo.record_snapshot(_gen("s1", one), actor="a")
    assert summary.updated == [stream]
    assert len(repo.get(stream).recommendation.evidence) == 1
    # l'innocente: lo stesso snapshot due volte di fila resta a zero eventi
    again = repo.record_snapshot(_gen("s1", one), actor="a")
    assert again.unchanged == [stream] and repo.get(stream).version == 3


def test_purged_stream_is_not_reborn_under_the_same_name(repo):
    from datetime import UTC, datetime, timedelta

    result = _gen()
    (stream,) = repo.record_snapshot(result, actor="a").created
    repo.append(stream, "rejected", expected_version=1, actor="ada", origin="cli")
    repo.purge_terminal_before(datetime.now(UTC) + timedelta(days=1), actor="pulizia")
    (reborn,) = repo.record_snapshot(result, actor="cron").created
    assert reborn != stream


def test_plain_identity_cannot_write_over_a_pseudonym(repo):
    from monthasdevmind.recommendations.feedback import FeedbackError, FeedbackService

    (stream,) = repo.record_snapshot(_gen(), actor="a").created
    victim = FeedbackService(repo).submit(
        stream, useful=True, reason="accurate", actor="anna"
    )
    plain_service = FeedbackService(repo, identity="plain")
    for forged in (victim.actor_key, "anon-0123456789ab"):
        with pytest.raises(FeedbackError) as error:
            plain_service.submit(
                stream, useful=False, reason="inaccurate", actor=forged
            )
        assert error.value.code == "reserved_actor"
    assert plain_service.submit(
        stream, useful=False, reason="inaccurate", actor="bruno"
    )
    assert FeedbackService(repo).summary().groups[0].denominator == 2
