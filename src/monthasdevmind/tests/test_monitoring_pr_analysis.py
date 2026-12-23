"""F026 — analisi fra due commit: diff, righe, limiti, provider assente, sola lettura."""

import subprocess

import pytest

from monthasdevmind.monitoring.pr_analysis import (
    DiffParseError,
    LocalGitScm,
    PullRequestAnalyzer,
    PullRequestSnapshot,
    ScmProvider,
    ScmUnavailableError,
    parse_unified_diff,
)

BASE, HEAD = "a" * 40, "b" * 40
SMALL = """diff --git a/src/app.py b/src/app.py
index 1111111..2222222 100644
--- a/src/app.py
+++ b/src/app.py
@@ -1,3 +1,4 @@
 import os
-x = 1
+x = 2
+y = 3
 print(x)
"""
MULTI = (
    SMALL
    + """diff --git a/src/new.py b/src/new.py
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/src/new.py
@@ -0,0 +1,2 @@
+def f():
+    return 1
diff --git a/old.py b/old.py
deleted file mode 100644
index 4444444..0000000
--- a/old.py
+++ /dev/null
@@ -1 +0,0 @@
-gone = True
diff --git a/a.py b/b.py
similarity index 100%
rename from a.py
rename to b.py
diff --git a/logo.png b/logo.png
index 5555555..6666666 100644
Binary files a/logo.png and b/logo.png differ
"""
)


def snapshot(text=SMALL, **options):
    files, truncated = parse_unified_diff(text, **options)
    return PullRequestSnapshot(BASE, HEAD, files, truncated=truncated)


def test_small_diff_maps_added_lines_to_new_file_numbers():
    (app,), truncated = parse_unified_diff(SMALL)
    assert truncated == ()
    assert (app.path, app.status, app.added_lines) == ("src/app.py", "modified", (2, 3))
    assert (app.additions, app.deletions) == (2, 1)


def test_multi_file_diff_reads_added_deleted_renamed_and_binary():
    files, _ = parse_unified_diff(MULTI)
    assert [(f.path, f.status, f.binary) for f in files] == [
        ("src/app.py", "modified", False),
        ("src/new.py", "added", False),
        ("old.py", "deleted", False),
        ("b.py", "renamed", False),
        ("logo.png", "modified", True),
    ]
    assert files[3].old_path == "a.py" and files[4].added_lines == ()


def test_limits_truncate_and_say_so():
    files, truncated = parse_unified_diff(MULTI, max_files=2)
    assert len(files) == 2 and truncated == ("diff_truncated_files",)
    files, truncated = parse_unified_diff(MULTI, max_bytes=len(SMALL) + 40)
    assert "diff_truncated_bytes" in truncated and files[0].path == "src/app.py"
    report = PullRequestAnalyzer().analyze(snapshot(MULTI, max_files=2))
    assert (
        report.status == "partial"
        and "diff_truncated_files" in report.incomplete_reasons
    )


def test_malformed_diff_fails_without_partial_result():
    with pytest.raises(DiffParseError):
        parse_unified_diff("testo qualsiasi\n")
    with pytest.raises(DiffParseError):
        parse_unified_diff(SMALL.replace("@@ -1,3 +1,4 @@", "@@ rotto @@"))

    class Broken:
        def snapshot(self, base, head):
            raise DiffParseError("hunk_header")

    report = PullRequestAnalyzer().analyze_refs(Broken(), BASE, HEAD)
    assert report.status == "failed" and report.files == () and report.findings == ()
    assert report.incomplete_reasons == ("diff_malformed:hunk_header",)


def quality(paths):
    return (
        [
            {"file": "src/app.py", "line": 3, "rule_id": "R1", "severity": "high",
             "message": "nuovo", "tool": "ast"},
            {"file": "src/app.py", "line": 1, "rule_id": "R2", "severity": "low",
             "message": "vecchio", "tool": "ast"},
            {"file": "src/app.py", "line": 0, "rule_id": "R3", "severity": "low",
             "message": "di file", "tool": "graph"},
            {"file": "altro.py", "line": 3, "rule_id": "R4", "severity": "high",
             "message": "fuori dalla PR", "tool": "ast"},
        ],
        [],
    )  # fmt: skip


def impact(path):
    return (
        [{"file": "src/uses_app.py", "confidence": "confirmed"},
         {"file": "src/maybe.py", "confidence": "potential"}],
        [],
        [],
    )  # fmt: skip


def test_every_finding_cites_file_and_line_or_says_why_not():
    report = PullRequestAnalyzer(quality=quality, impact=impact).analyze(snapshot())
    assert report.status == "ok"
    assert [(f["rule_id"], f["line"], f["in_diff"]) for f in report.findings] == [
        ("R1", 3, True),
        ("R3", None, False),
        ("R2", 1, False),
    ]
    assert report.findings[1]["line_reason"] == "finding_without_line"
    assert report.summary["findings_in_diff"] == 1
    assert [c["component"] for c in report.impacted_components] == [
        "src/maybe.py",
        "src/uses_app.py",
    ]
    assert report.impacted_components[1] == {
        "component": "src/uses_app.py", "confidence": "confirmed", "via": ["src/app.py"],
    }  # fmt: skip


def test_missing_tests_and_docs_are_reported_and_cleared_by_evidence():
    report = PullRequestAnalyzer(quality=quality, impact=impact).analyze(snapshot())
    assert report.missing_tests == ("src/app.py",) and report.missing_docs is True

    def with_tests(path):
        return [], ["tests/test_app.py"], []

    covered = PullRequestAnalyzer(quality=quality, impact=with_tests).analyze(
        snapshot()
    )
    assert covered.missing_tests == ()
    assert covered.evidence["related_tests"] == {"src/app.py": ["tests/test_app.py"]}

    touching = (
        SMALL
        + SMALL.replace("src/app.py", "tests/test_app.py").replace(
            "import os", "import app"
        )
        + SMALL.replace("src/app.py", "docs/guida.md")
    )
    both = PullRequestAnalyzer(quality=quality, impact=impact).analyze(
        snapshot(touching)
    )
    assert both.missing_tests == () and both.missing_docs is False


def test_worktree_not_at_head_skips_quality_and_impact_and_declares_it():
    analyzer = PullRequestAnalyzer(
        quality=quality, impact=impact, worktree_at=lambda sha, paths: False
    )
    report = analyzer.analyze(snapshot())
    assert report.status == "partial" and report.findings == ()
    assert report.incomplete_reasons == (
        "impact_skipped:worktree_not_at_head",
        "quality_skipped:worktree_not_at_head",
    )
    assert report.summary["files"] == 1  # il diff resta valido


def test_provider_rate_limit_uses_the_given_snapshot_or_reports_unavailable():
    class Limited:
        calls = 0

        def snapshot(self, base, head):
            Limited.calls += 1
            raise ScmUnavailableError("rate_limited")

    analyzer = PullRequestAnalyzer(quality=quality, impact=impact)
    report = analyzer.analyze_refs(Limited(), BASE, HEAD)
    assert (report.status, report.incomplete_reasons) == (
        "unavailable",
        ("rate_limited",),
    )
    report = analyzer.analyze_refs(Limited(), BASE, HEAD, fallback=snapshot())
    assert report.status == "partial" and len(report.findings) == 3
    assert "provider_unavailable:rate_limited" in report.incomplete_reasons


def test_provider_contract_has_no_write_or_comment_method():
    public = {name for name in dir(ScmProvider) if not name.startswith("_")}
    assert public == {"snapshot"}
    assert {n for n in dir(LocalGitScm) if not n.startswith("_")} == {
        "resolve", "snapshot", "worktree_at",
    }  # fmt: skip


def test_cache_by_base_and_head_sha_serves_only_complete_reports(tmp_path):
    calls = []

    def counted(paths):
        calls.append(1)
        return quality(paths)

    analyzer = PullRequestAnalyzer(quality=counted, impact=impact, cache_dir=tmp_path)
    first = analyzer.analyze(snapshot())
    second = analyzer.analyze(snapshot())
    assert (first.cached, second.cached, len(calls)) == (False, True, 1)
    assert second.to_json() == {**first.to_json(), "cached": True}

    partial = PullRequestAnalyzer(cache_dir=tmp_path / "altro")
    partial.analyze(snapshot())
    assert not (
        tmp_path / "altro"
    ).exists()  # un report incompleto non si mette in cache


def test_snapshot_requires_full_immutable_sha():
    with pytest.raises(ValueError, match="snapshot_requires_full_sha"):
        PullRequestSnapshot("main", HEAD, ())


def test_local_git_snapshot_is_read_only_and_matches_the_real_diff(tmp_path):
    def git(*arguments):
        return subprocess.run(
            ["git", *arguments],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    git("init", "-q")
    git("config", "user.email", "prova@example.invalid")
    git("config", "user.name", "Prova")
    (tmp_path / "app.py").write_text("x = 1\n")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    base = git("rev-parse", "HEAD")
    (tmp_path / "app.py").write_text("x = 1\ny = 2\n")
    (tmp_path / "nuovo file.py").write_text("z = 3\n")
    git("add", ".")
    git("commit", "-q", "-m", "testa")
    head = git("rev-parse", "HEAD")
    refs_before = git("for-each-ref")
    scm = LocalGitScm(tmp_path)
    snap = scm.snapshot("HEAD~1", "HEAD")
    assert (snap.base_sha, snap.head_sha) == (base, head)
    assert [(f.path, f.status, f.added_lines) for f in snap.files] == [
        ("app.py", "modified", (2,)),
        ("nuovo file.py", "added", (1,)),
    ]
    assert scm.worktree_at(head, ["app.py"]) is True
    (tmp_path / "app.py").write_text("sporco\n")
    assert scm.worktree_at(head, ["app.py"]) is False
    assert scm.worktree_at(base, []) is False
    assert git("for-each-ref") == refs_before and git("rev-parse", "HEAD") == head
    with pytest.raises(ScmUnavailableError, match="ref_not_found"):
        scm.snapshot("ramo-che-non-esiste", "HEAD")
    with pytest.raises(ScmUnavailableError, match="invalid_ref"):
        scm.resolve("--upload-pack=x")
