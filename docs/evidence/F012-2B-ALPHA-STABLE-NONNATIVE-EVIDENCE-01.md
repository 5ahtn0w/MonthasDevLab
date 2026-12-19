# F012 2B-ALPHA-STABLE-NONNATIVE-EVIDENCE-01 — Non-Native Alpha Test Execution Record

> **Classification:** IN-SESSION NON-NATIVE PYTEST EXECUTION (single run, not independently re-executed). Execution result: 90 passed, exit code 0. Authorization classification: COLLECTION MISMATCH (authorized expected count 88; observed 90). The authorized batch is not classified as PASS.
> **Status:** Documentation record only. Not CI VERIFIED. Not FULL SUITE VERIFIED. Not NATIVE QUALIFIED. Not PRODUCTION QUALIFIED. Alpha Stable NOT DECLARED.

## 1. Purpose and scope

- Purpose: record one non-native pytest execution of 34 authorized `index` contract test functions, the expected and observed counts, the static reconciliation of the difference, and the isolation and cleanup results.
- In scope: the 34 functions, the single invocation, the observed summary, the static count, the environment, and the cleanup.
- Out of scope: any native test, any re-execution, any source or test change, any change to the F012 or F038 specifications, any aggregate count update, any gate change.

## 2. Provenance statement

- The execution output was observed in the session in which the run was performed (checkpoint AS3-R3). Its command, exit code, summary, and cleanup results are recorded here from that output.
- The reconciliation in section 8 was performed by reading the source file. It was not performed by pytest collection.
- The session log is not reproduced. No raw transcript is included.
- No independent re-execution has occurred. No cryptographic attestation exists.

## 3. Checkpoint and execution metadata

| Item | Value | Category |
|---|---|---|
| Checkpoint | F012 2B-ALPHA-STABLE-NONNATIVE-TEST-R3-EXEC | OBSERVED (authorization record) |
| Execution commit (HEAD) | `43463339a48c3b26ffd431e71e7e6a7020271092` | OBSERVED |
| Upstream at execution | `43463339a48c3b26ffd431e71e7e6a7020271092` (local ref) | OBSERVED |
| Start timestamp | 2026-12-19T20:51:16.125 +01:00 | OBSERVED |
| End timestamp | 2026-12-19T20:51:18.780 +01:00 | OBSERVED |
| Pytest reported duration | 1.12 s | OBSERVED |
| Pytest invocations | 1 | OBSERVED |
| Retries | 0 | OBSERVED |
| Separate pytest collection | None performed | OBSERVED (authorization and command) |

## 4. Environment

| Item | Value | Category |
|---|---|---|
| Host | Windows 10.0.26200 (Windows build 26200) | OBSERVED |
| Elevation | Not elevated | OBSERVED |
| TEMP volume | Fixed local volume, format NTFS | OBSERVED |
| Interpreter | Repository virtual environment, `<REPO>\.venv\Scripts\python.exe` (invoked by absolute path) | OBSERVED |
| Interpreter SHA-256 | `8E6E4375E8FED48EC4B50D4E73A08CB4B9A5A78DE45F1D21E261136D809860CF` | OBSERVED (before run) |
| Interpreter implementation | CPython 3.13 (from `pyvenv.cfg`) | OBSERVED (configuration) |
| Pytest version | 9.2.0 (from installation metadata) | OBSERVED (before run) |
| Repository requirement | `requires-python >=3.13`; `pytest>=9.2.0` | OBSERVED (pyproject) |

Not used in this run: WindowsApps Python aliases, Python Install Manager, `py.exe`, `uv run`, `pytest.exe`.

## 5. Selected test functions (34)

Node-ID form: `src/monthasdevmind/tests/test_cli.py::<function>`. Selection is by base function name; each function's parametrizations are included.

1. test_index_help_identifies_experimental_non_authoritative_command
2. test_index_requires_dry_run_flag
3. test_index_rejects_forbidden_modes_as_usage_errors
4. test_index_invalid_repository_is_usage_error
5. test_text_usage_error_keeps_exit_code_2
6. test_text_error_with_broken_stderr_keeps_exit_code_without_traceback
7. test_index_unsupported_platform_fails_closed_before_any_access
8. test_index_invokes_only_initial_pipeline_with_alpha_profile
9. test_base_exception_from_pipeline_is_not_caught
10. test_keyboard_interrupt_is_not_mapped_to_cancelled
11. test_system_exit_from_command_propagates_unchanged
12. test_index_direct_failures_map_to_fixed_exit_codes
13. test_index_configuration_failure_maps_to_exit_4
14. test_index_planning_failures_map_to_exit_14_with_specific_kind
15. test_index_unexpected_domain_categories_fail_closed_as_internal
16. test_index_unknown_future_category_fails_closed_without_disclosure
17. test_index_unexpected_python_exception_is_internal_without_traceback
18. test_pre_emission_failure_keeps_exit_code_and_single_envelope
19. test_exit_code_values_match_f038_contract
20. test_malformed_pipeline_result_is_internal_without_partial_output
21. test_injected_valid_pipeline_result_is_accepted
22. test_result_without_to_dict_is_internal
23. test_malformed_result_human_output_is_fixed_and_privacy_safe
24. test_malformed_result_json_hides_hostile_path_and_absolute_root
25. test_transport_normal_emission_is_one_complete_json_line
26. test_transport_state_is_emitting_during_write_and_flush_then_completed
27. test_transport_failure_after_emission_is_exit_1_without_second_document
28. test_text_mode_transport_failure_is_exit_1_with_fixed_stderr
29. test_transport_failure_with_broken_stderr_is_exit_1_without_second_document
30. test_completed_then_ordinary_exception_is_exit_1_with_single_document
31. test_transport_contract_does_not_mutate_repository
32. test_sequential_invocations_use_independent_state
33. test_nested_invocation_restores_outer_tracker
34. test_index_adds_no_public_indexing_exports

Verified by source reading (no collection): all 34 names are defined in `test_cli.py`; none is preceded by `@_NATIVE`; `test_concurrent_invocation_does_not_reset_emitting_state` is not selected.

Excluded: `test_concurrent_invocation_does_not_reset_emitting_state` (HOLD); all eight `@_NATIVE` index tests.

## 6. Command structure (sanitized)

```
<REPO>\.venv\Scripts\python.exe -B -m pytest <34 explicit node IDs above, each as src/monthasdevmind/tests/test_cli.py::<function>> -p no:cacheprovider --basetemp=<ROOT>\basetemp -q
```

- No `-k`. No file-wide selection. One invocation.
- `<ROOT>` is a disposable directory under the user TEMP location, created for the run and removed after it (section 9).

## 7. Observed execution result

| Item | Result | Category |
|---|---|---|
| Exit code | 0 | OBSERVED |
| Pytest summary | `90 passed in 1.12s` | OBSERVED |
| Failures | None | OBSERVED (output) |
| Errors | None | OBSERVED (output) |
| Skips | None | OBSERVED (output) |
| Collected-item line | Not produced (the `-q` option suppresses it) | OBSERVED (absence) |
| Collected count | 90 | INFERRED from the summary (90 passed, no failures, no skips) and reconciled statically (section 8) |

## 8. Count reconciliation

Expected by the authorization: **88**. Observed: **90**.

Static reconciliation (source reading only; no pytest collection):

| Source | Items | Basis |
|---|---:|---|
| Non-parametrized functions | 27 | 34 selected − 7 parametrized |
| `test_index_rejects_forbidden_modes_as_usage_errors` | 6 | Literal list of six flags |
| `test_text_error_with_broken_stderr_keeps_exit_code_without_traceback` | 2 | `OSError`, `ValueError` |
| `test_index_direct_failures_map_to_fixed_exit_codes` | 6 | `DIRECT_SCENARIOS` |
| `test_index_planning_failures_map_to_exit_14_with_specific_kind` | 4 | `PLANNING_SCENARIOS` |
| `test_index_unexpected_domain_categories_fail_closed_as_internal` | 7 | `UNEXPECTED_SCENARIOS` |
| `test_malformed_pipeline_result_is_internal_without_partial_output` | 33 | `MALFORMED_RESULTS` |
| `test_transport_failure_after_emission_is_exit_1_without_second_document` | 5 | Literal list of five failure cases |
| **Total** | **27 + 63 = 90** | Parametrized 63; plain 27 |

Explanation of the difference: `MALFORMED_RESULTS` contains **33** entries, not 31. Two entries span several lines and were missed by a single-line pattern: `target_extra_key` (line 2177) and `more_than_24_targets` (line 2187). The earlier reports AS3-R1 and AS3-R2 counted 31 malformed entries and derived the expected total of 88. That count was incorrect. The corrected total equals the observed count.

All 90 items are parametrizations of the same 34 authorized functions. No function outside the authorized selection is part of the 90. The extra two items are not unauthorized test functions.

## 9. Environment restoration and cleanup

Environment restoration (process-local):

- Seven variables were set for the run only: HOME, USERPROFILE, LOCALAPPDATA, XDG_STATE_HOME, TEMP, TMP, PYTHONPATH.
- Original values were captured before the run and restored in a `finally` block.
- Restoration result: all seven restored (verified by comparison). APPDATA was not modified.

Cleanup of the disposable root:

| Check | Result | Category |
|---|---|---|
| Root name pattern | `mdm-alpha-stable-nonnative-<32 hex>`, random 128-bit identifier | OBSERVED |
| Root existed before run | No | OBSERVED |
| Root is a directory | Yes | OBSERVED |
| Root is a reparse point | No | OBSERVED |
| Descendants checked | 180 | OBSERVED |
| Descendant reparse points | 0 | OBSERVED |
| Descendants escaping the root | 0 | OBSERVED |
| Parent equals TEMP | Yes | OBSERVED |
| Root outside the repository | Yes | OBSERVED |
| Root removed | Yes | OBSERVED |
| Root absent after removal | Yes | OBSERVED |
| Other roots with the same prefix | None | OBSERVED |

The `basetemp` directory was reserved for pytest and was not created in advance.

## 10. Process verification

| Check | Result | Category |
|---|---|---|
| Pre-existing Python processes before run | UNKNOWN (count not retained) | UNKNOWN |
| Python processes after run | Not recorded as a count | UNKNOWN |
| Same process set before and after | Yes (comparison recorded in the execution record; identities not recorded) | REPORTED |
| Processes carrying the run identifier after run | 0 | OBSERVED |
| Pytest processes started by this run remaining | None | OBSERVED |

## 11. Repository verification

| Check | Result | Category |
|---|---|---|
| HEAD after run | `43463339a48c3b26ffd431e71e7e6a7020271092` (unchanged) | OBSERVED |
| Working tree after run | Clean | OBSERVED |
| Staging area after run | Empty | OBSERVED |
| Untracked files after run | None | OBSERVED |
| Manifest SHA-256 | `0A0A66B4C102537128C513E544038F610E0DFDA43FC918DE850929A16875B004` (unchanged) | OBSERVED |
| Upstream after run (local ref) | Same as HEAD | OBSERVED |

## 12. Classifications

Two conclusions are recorded separately and must not be merged.

| Conclusion | Value |
|---|---|
| **Execution result** | 90 passed; exit code 0; no failures; no skips |
| **Authorization classification** | COLLECTION MISMATCH (expected 88; observed 90) |

The authorized batch is not retroactively classified as PASS. The authorization rule treats a count other than 88 as a mismatch regardless of outcome. This record does not change that rule.

The execution result is documented as positive, with the count discrepancy explained statically in section 8.

## 13. Limitations

1. **Absolute-root assertion.** `test_malformed_result_json_hides_hostile_path_and_absolute_root` checks `str(tmp_path) not in output`. On Windows, JSON escapes backslashes, so the raw path is not present in the text and the check may pass vacuously. The 90 passes do not prove absence of absolute paths in output.
2. **Concurrency test on HOLD.** `test_concurrent_invocation_does_not_reset_emitting_state` is excluded. It uses threads and timed waits.
3. **Injected pipelines.** Tests replace `_run_alpha_dry_run` with injected callables or spies. They exercise the mapping and validation logic. They do not exercise the real Windows observer and do not qualify the native backend.
4. **SQLite and F008 non-reachability is not established by this batch.** The native test that asserts it is not part of this run.
5. **Broker and IPC are not qualified** by this batch.
6. **Single in-session run.** The evidence is one run, recorded from in-session output.
7. **No independent re-execution** has occurred.
8. **No cryptographic attestation** exists for the run or for this record.
9. **Collected-item line not produced.** The `-q` option suppresses the separate `collected N items` line.
10. **Count 90 is inferred** from the pytest summary and reconciled statically. It is not read from a collection line.
11. **Alpha Stable remains NOT DECLARED.**
12. **Production remains BLOCKED.**

## 14. Residual risks

1. The authorized expected count was 88. The earlier static analysis (AS3-R1 and AS3-R2) counted `MALFORMED_RESULTS` as 31 entries instead of 33, which produced the expected total of 88. The corrected static count is 27 + 63 = 90, which matches the observed count. This is a static-count error, not a change to the original authorization. The authorization classification remains COLLECTION MISMATCH. Future authorizations must use the corrected static method (section 8).
2. The absolute-root assertion may give a false pass on Windows (limitation 1).
3. The concurrency test remains HOLD and requires separate review before any run.
4. Non-native coverage does not exercise the real observer. Native behavior is unverified by this record.
5. SQLite/F008 access from `index` is not established as unreachable by this record.
6. Broker and IPC remain unqualified. IPC-D8 and IPC-D9 remain OPEN.
7. The evidence is single-source and not independently verified.
8. The pending Python launcher-update state could not be observed directly. The interpreter was invoked by its absolute venv path, and no launcher process was observed.

## 15. Security invariants (unchanged)

- G4/G5/G6 OPEN.
- G9 BLOCKED (globally). Individual run authorizations do not close it.
- N6P-D3 OPEN.
- IPC-D8/D9 OPEN.
- P4-D3/D5 OPEN.
- C3 global incomplete.
- N1–N15 NOT NATIVE QUALIFIED.
- Windows Broker HOLD.
- Alpha Stable NOT DECLARED.
- Production BLOCKED.
- D5, D6, D8, and D10 remain deferred.

No gate status is changed by this record.

## 16. Summary

One in-session non-native pytest invocation of 34 authorized `index` contract functions completed with exit code 0 and the summary `90 passed in 1.12s`, with no failures or skips. The authorization expected 88. The difference is explained statically: `MALFORMED_RESULTS` has 33 entries, not 31, giving 27 + 63 = 90. The extra items are parametrizations of the same authorized functions. The authorization classification remains COLLECTION MISMATCH. The environment was restored, the disposable root was removed after verification. The same process set before and after the execution was REPORTED (§10); the individual process identities were not retained. The repository state is unchanged. This record does not qualify the native backend, does not declare Alpha Stable, and does not change any gate.
