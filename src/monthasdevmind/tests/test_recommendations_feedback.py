"""F031 — feedback sulle raccomandazioni."""

import csv
import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.intelligence.quality import (
    PluginResult,
    QualityFinding,
    QualityReport,
)
from monthasdevmind.private_fs import is_private
from monthasdevmind.recommendations.feedback import (
    FeedbackError,
    FeedbackService,
    ReasonCode,
    propose_policy_changes,
)
from monthasdevmind.recommendations.generator import (
    GenerationInput,
    RecommendationGenerator,
)
from monthasdevmind.recommendations.history import (
    RecommendationNotFoundError,
    RecommendationRepository,
)
from monthasdevmind.recommendations.scoring import PROFILES

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        self.now += timedelta(hours=1)
        return self.now


@pytest.fixture
def env(tmp_path):
    findings = [
        QualityFinding("a.py", 10, 0, "MDM001", "warning", "m", "x", "ast"),
        QualityFinding("b.py", 10, 0, "MDM001", "warning", "m", "x", "ast"),
        QualityFinding("c.py", 10, 0, "MDM004", "warning", "m", "x", "ast"),
    ]
    result = RecommendationGenerator().generate(
        GenerationInput(
            "s1", quality=QualityReport(findings, [PluginResult("ast", "ok")])
        )
    )
    repo = RecommendationRepository(tmp_path / "h.sqlite", project_id="p1")
    repo.record_snapshot(result, actor="t", origin="test")
    streams = {v.recommendation.affected_files[0]: v.stream_id for v in repo.views()}
    clock = Clock()
    return repo, FeedbackService(repo, clock=clock), streams, clock, tmp_path


def test_feedback_revision_creates_new_record_and_summary_uses_latest(env):
    _, fb, streams, _, _ = env
    first = fb.submit(streams["a.py"], useful=False, reason="inaccurate", actor="rev")
    second = fb.submit(
        streams["a.py"], useful=True, reason=ReasonCode.ACCURATE, actor="rev"
    )
    assert (first.revision, second.revision) == (1, 2)
    assert first.actor_key == second.actor_key
    assert len(fb.records(streams["a.py"])) == 2  # la prima revisione resta
    summary = fb.summary(by="rule")
    (group,) = summary.groups
    assert group.denominator == 1 and group.useful == 1
    assert group.record_ids == (second.feedback_id,)
    assert summary.superseded_revisions == 1 and summary.records_in_period == 2


@pytest.mark.parametrize(
    ("kw", "code"),
    [
        ({"reason": "bello"}, "invalid_reason"),
        ({"rating": 0}, "invalid_rating"),
        ({"rating": 6}, "invalid_rating"),
        ({"rating": True}, "invalid_rating"),
        ({"rating": 2.5}, "invalid_rating"),
        ({"useful": "sì"}, "invalid_useful"),
        ({"comment": "x" * 501}, "comment_too_long"),
        ({"comment": 42}, "invalid_comment"),
        ({"actor": "token=abc123"}, "invalid_actor"),
        ({"actor": " "}, "invalid_actor"),
    ],
)
def test_feedback_invalid_input_rejected_and_nothing_stored(env, kw, code):
    _, fb, streams, _, _ = env
    args = {"useful": True, "reason": "accurate", "actor": "rev", **kw}
    with pytest.raises(FeedbackError) as error:
        fb.submit(streams["a.py"], **args)
    assert error.value.code == code
    assert fb.records() == ()


def test_feedback_unknown_recommendation_is_not_found(env):
    _, fb, _, _, _ = env
    with pytest.raises(RecommendationNotFoundError):
        fb.submit("rh-assente", useful=True, reason="accurate", actor="rev")


def test_feedback_aggregates_with_denominator_period_and_traceable_ids(env):
    _, fb, streams, _, _ = env
    a = fb.submit(streams["a.py"], useful=True, reason="accurate", actor="x", rating=4)
    b = fb.submit(
        streams["b.py"], useful=False, reason="not_actionable", actor="x", rating=2
    )
    c = fb.submit(streams["c.py"], useful=False, reason="duplicate", actor="y")
    by_cat = {g.key: g for g in fb.summary(by="category").groups}
    maint = by_cat["maintainability"]
    assert (maint.denominator, maint.useful, maint.useful_rate) == (2, 1, 0.5)
    assert maint.rating_mean == 3.0 and maint.rated == 2
    assert maint.reasons == {"accurate": 1, "not_actionable": 1}
    assert set(maint.record_ids) == {a.feedback_id, b.feedback_id}
    assert by_cat["complexity"].record_ids == (c.feedback_id,)
    all_ids = {r.feedback_id for r in fb.records()}
    for g in by_cat.values():
        assert set(g.record_ids) <= all_ids
    window = fb.summary(since=b.created_at, until=c.created_at)
    assert [g.record_ids for g in window.groups] == [(b.feedback_id,)]
    doc = window.to_json()
    assert (
        doc["period"]["since"] == b.created_at.isoformat() and doc["denominator"] == 1
    )
    with pytest.raises(FeedbackError, match="invalid_period"):
        fb.summary(since=c.created_at, until=a.created_at)
    with pytest.raises(FeedbackError, match="invalid_group"):
        fb.summary(by="autore")


def test_feedback_project_scope(env):
    _, fb, streams, _, tmp_path = env
    fb.submit(streams["a.py"], useful=True, reason="accurate", actor="rev")
    other = FeedbackService(
        RecommendationRepository(tmp_path / "h.sqlite", project_id="p2")
    )
    with pytest.raises(RecommendationNotFoundError):
        other.submit(streams["a.py"], useful=True, reason="accurate", actor="rev")
    assert other.records() == () and other.summary().groups == ()


def test_feedback_identity_minimized_by_default(env):
    repo, fb, streams, _, tmp_path = env
    fb.submit(streams["a.py"], useful=True, reason="accurate", actor="mario-rossi")
    assert b"mario-rossi" not in (tmp_path / "h.sqlite").read_bytes()
    anon = FeedbackService(repo, identity="anonymous")
    r1 = anon.submit(
        streams["b.py"], useful=True, reason="accurate", actor="mario-rossi"
    )
    r2 = anon.submit(streams["b.py"], useful=False, reason="other", actor="mario-rossi")
    assert r1.actor_key != r2.actor_key and r1.revision == r2.revision == 1
    plain = FeedbackService(repo, identity="plain")
    assert (
        plain.submit(
            streams["c.py"], useful=True, reason="accurate", actor="ci"
        ).actor_key
        == "ci"
    )
    with pytest.raises(FeedbackError, match="invalid_identity_mode"):
        FeedbackService(repo, identity="email")


def test_feedback_comment_sanitized_and_records_immutable(env):
    _, fb, streams, _, tmp_path = env
    token = "ghp_" + "A1b2C3d4" * 5
    rec = fb.submit(
        streams["a.py"],
        useful=False,
        reason="other",
        actor="rev",
        comment=f"vedi\x00 {token}\n\n riga due",
    )
    assert rec.comment == "vedi <redacted> riga due"
    assert token.encode() not in (tmp_path / "h.sqlite").read_bytes()
    conn = sqlite3.connect(tmp_path / "h.sqlite")
    with pytest.raises(sqlite3.DatabaseError, match="append_only"):
        conn.execute("UPDATE feedback SET useful = 1")
    with pytest.raises(sqlite3.DatabaseError, match="append_only"):
        conn.execute("DELETE FROM feedback")
    conn.close()


def test_feedback_export_without_sensitive_data_and_csv_neutralized(env):
    _, fb, streams, _, tmp_path = env
    fb.submit(
        streams["a.py"],
        useful=False,
        reason="other",
        actor="rev",
        comment="=HYPERLINK(1)",
    )
    out = tmp_path / "fb.json"
    assert fb.export(out) == 1
    assert is_private(out)
    (row,) = json.loads(out.read_text())["records"]
    assert "comment" not in row and "actor_key" not in row
    with pytest.raises(FeedbackError, match="export_exists"):
        fb.export(out)
    plain_csv = tmp_path / "fb.csv"
    fb.export(plain_csv, fmt="csv")
    assert "HYPERLINK" not in plain_csv.read_text()
    full = tmp_path / "full.csv"
    fb.export(full, fmt="csv", include_comments=True)
    (line,) = list(csv.DictReader(full.open()))
    assert line["comment"] == "'=HYPERLINK(1)"
    with pytest.raises(FeedbackError, match="invalid_format"):
        fb.export(tmp_path / "x.xml", fmt="xml")


def test_feedback_policy_proposals_never_change_weights(env):
    _, fb, streams, _, _ = env
    before = {k: p.to_json() for k, p in PROFILES.items()}
    for i in range(5):
        fb.submit(streams["c.py"], useful=False, reason="inaccurate", actor=f"r{i}")
    summary = fb.summary(by="rule")
    (proposal,) = propose_policy_changes(summary, min_samples=5)
    assert proposal.key == "MDM004" and proposal.applied is False
    assert proposal.denominator == 5 and proposal.observed_useful_rate == 0.0
    assert len(proposal.record_ids) == 5
    assert propose_policy_changes(summary, min_samples=6) == ()
    assert {k: p.to_json() for k, p in PROFILES.items()} == before
