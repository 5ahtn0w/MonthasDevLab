# F012 2B-ALPHA-EVIDENCE-02 — Durable E3 and Ruff Evidence Registration

> **Classification:** USER-PROVIDED WINDOWS HOST EVIDENCE (E3, pytest) and USER-PROVIDED STATIC CHECK EVIDENCE (Ruff).
> **Status:** Documentation record only. Not executed by this review. Not CI VERIFIED. Not FULL SUITE VERIFIED. Not NATIVE QUALIFIED. Not PRODUCTION QUALIFIED. Alpha Stable NOT DECLARED.

## 1. Provenance statement

- The E3 pytest results and the Ruff results were supplied by the user through PowerShell output (transcript excerpts).
- They were not independently verified by this review. This document does not reproduce or re-run any test, Ruff check, or uv command.
- No raw log files are retained in the repository.
- Placeholders in the reported command (`@tests`, `$root`) are the user's notation; the node IDs below are listed literally as reported.
- No timestamps were supplied for the E3 run beyond the reported durations. None are invented here.

## 2. Code provenance

- E3 execution commit: `8355f16` (`docs(F012): record Windows Alpha regression evidence`).
- Current HEAD at registration: `8355f16`.
- Since 8355f16 no source, test, pyproject.toml, or uv.lock change was made (verified in this registration: `git diff --stat 8355f16 HEAD -- src tests pyproject.toml uv.lock` is empty).
- The E3 and Ruff results therefore apply to the current source code at HEAD `8355f16`. They are not claims about any other commit.

## 3. Evidence F012-ALPHA-E3 (pytest)

| Field | Value |
|---|---|
| Evidence ID | F012-ALPHA-E3 |
| Classification | USER-PROVIDED WINDOWS HOST EVIDENCE |
| Reported execution environment | Windows PowerShell (user-reported) |
| Commit | 8355f16 |
| Command structure (as reported) | `python -B -m pytest @tests -p no:cacheprovider --basetemp="$root" -q` |
| Scope | 12 node IDs, all in `src/monthasdevmind/tests/test_cli.py`: 4 scan/changes/chunk tests, 6 index forbidden-mode parametrizations, 2 OUT-D6/OUT-D7 contract tests |
| Reported output | `12 passed in 0.31s` |
| Pytest exit code | 0 |
| Reported wall-clock duration | 1.1682838 seconds |
| Temporary root identifier | `mdm-alpha-e3-da2de5cb223a1c68e2661f79cddd3112` |
| Post-run (user-reported) | Git working tree clean; no pytest processes detected; no reparse points detected; temporary root removed; environment variables restored through a finally block |
| Original execution timestamp | NOT RECORDED (not supplied) |

Exact pytest node IDs (as reported):

```
src/monthasdevmind/tests/test_cli.py::test_scan_results_are_deterministic
src/monthasdevmind/tests/test_cli.py::test_changes_output_and_database_contain_no_contents_or_absolute_paths
src/monthasdevmind/tests/test_cli.py::test_state_dir_inside_repository_is_refused_without_creating_anything
src/monthasdevmind/tests/test_cli.py::test_chunk_does_not_modify_source
src/monthasdevmind/tests/test_cli.py::test_index_rejects_forbidden_modes_as_usage_errors[--previous]
src/monthasdevmind/tests/test_cli.py::test_index_rejects_forbidden_modes_as_usage_errors[--incremental]
src/monthasdevmind/tests/test_cli.py::test_index_rejects_forbidden_modes_as_usage_errors[--publish]
src/monthasdevmind/tests/test_cli.py::test_index_rejects_forbidden_modes_as_usage_errors[--recover]
src/monthasdevmind/tests/test_cli.py::test_index_rejects_forbidden_modes_as_usage_errors[--enroll]
src/monthasdevmind/tests/test_cli.py::test_index_rejects_forbidden_modes_as_usage_errors[--apply]
src/monthasdevmind/tests/test_cli.py::test_keyboard_interrupt_is_not_mapped_to_cancelled
src/monthasdevmind/tests/test_cli.py::test_completed_then_ordinary_exception_is_exit_1_with_single_document
```

Coverage note: E3 covers scan determinism, changes privacy, changes state-directory isolation, chunk source non-mutation, index forbidden modes (six parametrizations), the OUT-D6 native KeyboardInterrupt contract (not mapped to exit 12), and the OUT-D7 completed-output contract (complete JSON followed by an exit-1 failure). The IDs above are the complete reported set.

## 4. Ruff evidence (static checks)

| Field | Value |
|---|---|
| Evidence class | USER-PROVIDED STATIC CHECK EVIDENCE |
| Ruff version | 0.17.6 |
| Ruff executable SHA256 | F93CF7147C90453D1C037238526DFA10A92ACFE81F8A5A92E1745F60B73A2771 |
| Lint command (as reported) | `ruff check src --no-cache` |
| Lint output (reported) | `All checks passed!` |
| Lint exit code | 0 |
| Format command (as reported) | `ruff format --check src --no-cache` |
| Format output (reported) | `116 files already formatted` |
| Format exit code | 0 |
| Source modification | Both checks reported as executed without automatic source modification |
| Git working tree | Reported clean after the checks |

Scope note: the reported Ruff checks covered the entire `src` tree, including `src/monthasdevmind/tests`. No separate root-level `tests` directory exists in this repository. The checks covered existing source and test files within `src`, without claiming additional pytest execution. CI (`.github/workflows/ci.yml:56–59`) runs the same Ruff commands against `src`.

## 5. Evidence totals

| Evidence record | Distinct node IDs | Reported batch executions |
|---|---:|---:|
| F012-ALPHA-E1 (Evidence-01) | 8 | 1 |
| F012-ALPHA-E2 (Evidence-01) | 6 | 1, plus 2 reruns |
| F012-ALPHA-E3 (this record) | 12 | 1 |
| **Total** | **26 distinct selected pytest nodes** | **5 reported pytest executions** (E1 ×1, E2 ×3 including reruns, E3 ×1) |

- Reruns are not counted as new tests. The 26 is the count of distinct selected node IDs.
- Ruff: 2 reported static checks (lint, format), not counted as pytest nodes.
- The total does not imply that the complete test suite was executed.

## 6. Provenance and limitations

- The results are based on user-provided PowerShell outputs. No independent verification by this review.
- No complete current-suite pass is claimed. E1, E2, and E3 together are 26 selected nodes, not the full suite.
- No CI qualification. The CI workflow has not run on this branch.
- No full native qualification.
- No Windows Broker qualification.
- No production qualification and no production indexing.
- No Alpha Stable declaration.
- No real Ctrl+C timing test. The OUT-D6 test is injected and does not send a real signal.
- No Windows console or pipe transport qualification.
- No timestamps invented. The original E3 execution timestamp is not recorded.
- Ruff checks covered the entire `src` tree, including `src/monthasdevmind/tests`; no separate root-level `tests` directory exists.
- No raw logs retained. Transcript excerpts were supplied by the user.

## 7. Security invariants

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

## 8. Summary

Reported: E3 — 12 distinct pytest node IDs passed (exit 0) on commit 8355f16; Ruff lint and format checks on the entire `src` tree, including `src/monthasdevmind/tests`, passed (exit 0). Both classified as user-provided evidence, not independently verified. Combined with Evidence-01: 26 distinct selected pytest nodes. Not a complete suite run, not CI, not native qualification, not production qualification.
