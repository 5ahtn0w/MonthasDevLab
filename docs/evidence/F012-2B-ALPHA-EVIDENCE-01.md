# F012 2B-ALPHA-EVIDENCE-01 — Durable Windows Alpha Evidence Registration

> **Classification:** USER-PROVIDED WINDOWS HOST EVIDENCE.
> **Status:** Documentation record only. Not a test run by this review. Not CI VERIFIED. Not FULL SUITE VERIFIED. Not NATIVE QUALIFIED. Not PRODUCTION QUALIFIED. Alpha Stable NOT DECLARED.

## 1. Provenance statement

- The execution results below were supplied by the user through Windows PowerShell output (transcript excerpts).
- They were not independently verified by this review. This document does not reproduce or re-run any test.
- No raw log files are retained in the repository.
- Command structure and temporary root identifiers are as reported by the user. Placeholders (`@tests`, `$root`) are the user's notation and were not supplied as literal text.

## 2. Code provenance

- Original execution commit: `09fe36f` (`fix(F012): contain Alpha CLI JSON transport failures`).
- Reviewed commit at time of registration: `88b6d06` (`docs(F012): accept Alpha CLI interruption contracts`).
- `git diff --stat 09fe36f 88b6d06`: only `docs/specifications/E02-knowledge-engine/F012-incremental-indexing.md` changed (16 insertions, 10 deletions). No source, test, pyproject.toml, or uv.lock change.
- Conclusion: the reported test evidence remains relevant to the current source code.
- This document does NOT claim that the original tests were executed at `88b6d06`. The additional E2 runs in section 5 were reported as executed at `88b6d06`; the original E1 and E2 runs were at `09fe36f`.

## 3. Evidence F012-ALPHA-E1

| Field | Value |
|---|---|
| Evidence ID | F012-ALPHA-E1 |
| Classification | USER-PROVIDED WINDOWS HOST EVIDENCE |
| Reported execution environment | Windows PowerShell (user-reported) |
| Original code commit | 09fe36f |
| Command structure (as reported) | `python -B -m pytest @tests -p no:cacheprovider --basetemp="$root" -q` |
| Scope | 8 node IDs: 5 `test_cli.py` index tests, 1 pipeline test, 2 `test_cli.py` scan tests |
| Reported output | `8 passed in 0.54s` |
| Pytest exit code | 0 |
| Reported wall-clock duration | 1.8347483 seconds |
| Temporary root identifier | `mdm-alpha-453b41e467ac494d111ecc4d47e3a4e3` |
| Post-run (user-reported) | Git working tree clean; no pytest process detected; no reparse points detected; temporary root removed |
| Original execution timestamp | NOT RECORDED (not supplied) |

Exact pytest node IDs:

```
src/monthasdevmind/tests/test_cli.py::test_index_valid_initial_dry_run_has_exact_json_schema
src/monthasdevmind/tests/test_cli.py::test_index_output_is_deterministic_and_repository_relative
src/monthasdevmind/tests/test_cli.py::test_index_dry_run_leaves_repository_byte_identical
src/monthasdevmind/tests/test_cli.py::test_index_source_denied_maps_to_exit_8_without_native_detail
src/monthasdevmind/tests/test_cli.py::test_index_writes_no_database_state_or_sqlite_and_no_f008_mutation
src/monthasdevmind/tests/test_incremental_indexing_alpha_pipeline.py::test_repeated_runs_are_deterministic
src/monthasdevmind/tests/test_cli.py::test_scan_explicit_repository_reports_eligible_files
src/monthasdevmind/tests/test_cli.py::test_scan_does_not_modify_the_repository
```

Scope note: this batch covers the index/pipeline tests and the scan tests in the batch. It does not cover the other `@_NATIVE` index tests (human output, budget over 24 targets, source changed).

## 4. Evidence F012-ALPHA-E2

| Field | Value |
|---|---|
| Evidence ID | F012-ALPHA-E2 |
| Classification | USER-PROVIDED WINDOWS HOST EVIDENCE |
| Reported execution environment | Windows PowerShell (user-reported) |
| Original code commit | 09fe36f |
| Command structure (as reported) | `python -B -m pytest @tests -p no:cacheprovider --basetemp="$root" -q` |
| Scope | 6 node IDs: 4 `test_cli.py` chunk tests, 2 `test_cli.py` changes tests |
| Reported output | `6 passed in 0.59s` |
| Pytest exit code | 0 |
| Reported wall-clock duration | 3.6491648 seconds |
| Temporary root identifier | `mdm-alpha-e2-7fb1405a941cc894798fc293bec433d9` |
| Post-run (user-reported) | Git clean; no pytest process; no reparse point; root removed |
| Original execution timestamp | NOT RECORDED (not supplied) |

Exact pytest node IDs:

```
src/monthasdevmind/tests/test_cli.py::test_chunk_json_schema_is_stable_and_has_no_content
src/monthasdevmind/tests/test_cli.py::test_chunk_output_is_deterministic
src/monthasdevmind/tests/test_cli.py::test_chunk_invalid_utf8_is_chunking_error
src/monthasdevmind/tests/test_cli.py::test_chunk_env_file_is_denied_and_content_not_exposed
src/monthasdevmind/tests/test_cli.py::test_changes_json_schema_and_key_order
src/monthasdevmind/tests/test_cli.py::test_changes_never_writes_inside_the_repository
```

## 5. Additional E2 runs

- Two additional executions of the same six E2 node IDs were reported by the user.
- Code at execution: `88b6d06` (reported as current HEAD during these runs).
- Command structure (as reported): `python -B -m pytest @tests -p no:cacheprovider --basetemp="$root" -q`.
- Run 1: `6 passed in 0.68s`. Run 2: `6 passed in 0.87s`. No wall-clock duration beyond the pytest-reported times was reported. No exit codes were reported for these two runs.
- The same temporary root identifier was reused for both runs (not recorded in this document).
- Post-run (user-reported): test list verified as six E2 nodes; Git clean; no reparse points; no pytest processes; temporary root removed.
- These runs are NOT counted as twelve distinct tests. They are re-executions of the six E2 node IDs.
- Total distinct node IDs across E1 and E2: 14. Total reported batch executions: four (E1 once; E2 three times).

## 6. Environment observation

Reported by the user for the current environment, observed AFTER the original E1 and E2 executions:

| Item | Value (user-reported) |
|---|---|
| Operating system | Windows 11 Enterprise |
| Windows build | 26200 |
| Windows PowerShell | 5.1.26100.10248 |
| Python | 3.15.2 |
| pytest | 9.2.0 |
| Git HEAD at observation | 88b6d06 |

These values are NOT retroactive proof of the tool versions used for the original E1 and E2 executions. Historical Python and pytest versions for E1 and E2 are NOT VERIFIED.

## 7. Provenance and limitations

- No independent execution verification by this review.
- No CI run on the branch.
- No complete current-suite result.
- No production qualification.
- No full native qualification.
- No real Ctrl+C timing test.
- No Windows console or pipe transport qualification.
- No Windows Broker qualification.
- No verified historical Python or pytest versions for E1 and E2.
- No exact original execution timestamps (no timestamps are invented here).
- No raw log files retained.
- Transcript excerpts supplied by the user.
- No guarantee that all Alpha requirements are satisfied.
- The 3 test_cli `@_NATIVE` index tests not in E1 (human output, budget over 24 targets, source changed) have no reported execution.
- The E2 additional runs are reported without exit codes and without a recorded wall-clock time beyond pytest's own timing.

## 8. Security invariants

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

## 9. Summary

Reported: four batch executions of 14 distinct node IDs (E1: 8 nodes, once; E2: 6 nodes, three times). All reported exit code 0 for the runs that reported one. Classified as USER-PROVIDED WINDOWS HOST EVIDENCE. Not independently verified. Not a complete suite. Not CI. Not native qualification. Not production qualification.
