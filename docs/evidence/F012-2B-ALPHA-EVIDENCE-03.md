# F012 2B-ALPHA-EVIDENCE-03 — Durable Windows Alpha E4 Evidence Registration

> **Classification:** USER-PROVIDED WINDOWS HOST EVIDENCE.
> **Status:** Documentation record only. Not independently executed by this documentation task. Not CI VERIFIED. Not FULL SUITE VERIFIED. Not NATIVE QUALIFIED. Not PRODUCTION QUALIFIED. Alpha Stable NOT DECLARED.

## 1. Provenance statement

- The E4 execution result, the post-execution observations, and the environment values were supplied by the user through Windows PowerShell output and reported observations.
- They were not independently verified by this documentation task. No test, Ruff check, uv command, or native API was run to produce this document.
- The execution timestamp of E4 is NOT RECORDED. None is invented here.
- No raw log files are retained in the repository.
- The reported command structure uses the user's notation (`<exact-node>`, `$root`). The literal node ID is listed in section 3.
- These observations do not constitute exhaustive process or handle isolation proof.

## 2. Code provenance

- E4 execution commit: NOT RECORDED. The execution-time commit was not supplied.
- HEAD `f6b089b` (`docs(F012,F038): clarify Alpha CI applicability`) was observed after E4, during E5-R1. It is not presented as an independently verified execution-time commit.
- Source and test files: `git diff --stat 09fe36f f6b089b -- src tests pyproject.toml uv.lock` was not re-run by this task. Earlier read-only reviews (ALPHA-R8, R13, R14) recorded no `src`, `tests`, `pyproject.toml`, or `uv.lock` change between 09fe36f and the observed HEADs (8355f16, c072132, 6fdd312, f6b089b). That statement comes from those earlier reviews, not from this task.
- The E1, E2, and E3 code provenance is recorded in `F012-2B-ALPHA-EVIDENCE-01.md` (section 2) and `F012-2B-ALPHA-EVIDENCE-02.md` (section 2). This document does not change those records.

## 3. Evidence F012-ALPHA-E4

| Field | Value |
|---|---|
| Evidence ID | F012-ALPHA-E4 |
| Classification | USER-PROVIDED WINDOWS HOST EVIDENCE |
| Reported execution environment | Windows PowerShell (user-reported) |
| Original code commit | NOT RECORDED (see section 2) |
| Command structure (as reported) | `python -B -m pytest <exact-node> -p no:cacheprovider --basetemp="$root" -q` |
| Scope | 1 node ID |
| Reported output | `1 passed in 1.08s` |
| Pytest exit code | 0 |
| Reported wall-clock duration | 3.5902545 seconds |
| Temporary root identifier | `mdm-alpha-e4-da67dd3e23c256b3f612927a2926df85` |
| Original execution timestamp | NOT RECORDED (not supplied) |

Exact pytest node ID:

```
src/monthasdevmind/tests/test_cli.py::test_index_budget_over_24_targets_is_limit_without_partial_plan
```

The node carries the `@_NATIVE` marker (`skipif(sys.platform != "win32")`, `test_cli.py:1697`). It is not parametrized.

## 4. E4 test contract

Source: `src/monthasdevmind/tests/test_cli.py`, function `test_index_budget_over_24_targets_is_limit_without_partial_plan`.

The test:
- creates 25 Python files (`f00.py` … `f24.py`, contents `x = N`) in a temporary repository under `tmp_path`;
- invokes `index <repo> --dry-run --json`;
- asserts `main(...) == ExitCode.LIMIT`;
- asserts the returned error document has `error` exactly `{category: "limit", kind: "resource_limit", reason_code: null}`;
- asserts the key `targets` is absent from the document.

Scope of the contract: the test checks the exit code and error envelope when 25 targets exceed the configured 24-target budget. It does not prove the absence of every possible side effect or every partial internal computation.

## 5. Post-execution evidence (user-reported observations)

- Git working tree remained clean.
- The temporary root identity matched the expected TEMP location.
- The root was a directory, not a reparse point.
- No descendant reparse points were detected.
- Two pre-existing Python processes were observed. Their creation timestamps preceded the E4 execution.
- No process command line explicitly referenced the E4 root.
- Windows Resource Monitor returned no matching associated handles at the time of inspection.
- The temporary root was removed using a guarded PowerShell `Remove-Item` operation.
- Post-cleanup `Test-Path` confirmed the root was absent.
- Git working tree remained clean after cleanup.

These observations do not constitute exhaustive process or handle isolation proof. They are user-reported and were not independently verified.

## 6. Environment isolation (as reported)

- Environment variables temporarily isolated for the run: `HOME`, `USERPROFILE`, `LOCALAPPDATA`, `XDG_STATE_HOME`, `PYTHONPATH`.
- The original process environment values were restored through a `finally` block.
- No environment observation for the E4 run was supplied separately. The environment values recorded in `F012-2B-ALPHA-EVIDENCE-01.md` (section 6) were observed after E1 and E2 and are not proof of the E4 environment.

## 7. Evidence reconciliation

| Record | Distinct pytest nodes | Reported pytest executions |
|---|---:|---:|
| Evidence-01, E1 | 8 | 1 |
| Evidence-01, E2 | 6 | 1, plus 2 reruns (not new nodes) |
| Evidence-02, E3 | 12 | 1 |
| Evidence-03, E4 (this record) | 1 | 1 |
| **Cumulative** | **27 distinct selected pytest nodes** | **6 reported pytest executions** (E1 ×1, E2 ×3, E3 ×1, E4 ×1) |

- The 27 count is distinct node IDs. The two E2 reruns are re-executions of six existing nodes and are not counted as new nodes.
- Ruff checks (`ruff check src --no-cache`, `ruff format --check src --no-cache`), recorded in Evidence-02, are static-check evidence and are not counted as pytest nodes.
- Evidence-01 and Evidence-02 are preserved unchanged.
- The cumulative total does not imply that the complete test suite was executed.

## 8. Provenance and limitations

- No independent execution verification by this documentation task.
- Execution-time commit of E4 not recorded.
- Execution timestamp of E4 not recorded.
- No raw log files retained.
- The process and handle observations are user-reported and are not exhaustive isolation proof.
- No CI qualification. The CI workflow has not run on this branch.
- No full-suite pass. No complete current-suite result.
- No full native qualification. No Windows Broker qualification.
- No production qualification and no production indexing.
- No real Ctrl+C timing test.
- No Windows console or pipe transport qualification.
- The E4 test has `@_NATIVE` and runs the real native observer. The native backend is not claimed to be qualified.
- No guarantee that all Alpha requirements are satisfied.
- Alpha Stable NOT DECLARED.

## 9. Security invariants

- OUT-D6 ACCEPTED Option A.
- OUT-D7 ACCEPTED Option B.
- JOB-D3 unchanged.
- G4, G5, G6 OPEN. G9 BLOCKED.
- N6P-D3 OPEN. N6 NOT NATIVE QUALIFIED.
- IPC-D8 OPEN. IPC-D9 OPEN.
- P4-D3 OPEN. P4-D5 OPEN.
- C3 global incomplete. N1–N15 NOT NATIVE QUALIFIED.
- Windows Broker HOLD. Production BLOCKED.
- Alpha Stable NOT DECLARED.

## 10. Summary

Reported: E4 — 1 distinct pytest node (`test_index_budget_over_24_targets_is_limit_without_partial_plan`) passed (`1 passed in 1.08s`, exit 0). Cumulative with Evidence-01 and Evidence-02: 27 distinct selected pytest nodes from 6 reported pytest executions. Classified as USER-PROVIDED WINDOWS HOST EVIDENCE. Not independently verified. Not a complete suite run, not CI, not native qualification, not production qualification.
