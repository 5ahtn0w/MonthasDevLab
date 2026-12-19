# F012 2B-ALPHA-EVIDENCE-04 — Durable Windows Alpha E6 Evidence Registration

> **Classification:** DIRECTLY OBSERVED IN ORIGINAL SESSION LOG (E6-R7, E6-R10); NOT INDEPENDENTLY RE-EXECUTED.
> **Status:** Documentation record only. Produced by a documentation-only increment (R12). No test was executed by R12. Not CI VERIFIED. Not FULL SUITE VERIFIED. Not NATIVE QUALIFIED. Not PRODUCTION QUALIFIED. Alpha Stable NOT DECLARED.

## 1. Document purpose and scope

- Purpose: preserve a minimal, auditable, privacy-safe record of two Windows-native Alpha test executions, E6-R7 and E6-R10, and reconcile their counts against Evidence-01, -02 and -03.
- In scope: the two E6 node IDs, their single-invocation execution records, provenance, environment and cleanup observations, and aggregate count reconciliation.
- Out of scope: any re-execution, any source, test, dependency or workflow change, any change to the F012 specification or the specification manifest, any gate reclassification, and any raw transcript or full session-log export.

## 2. Provenance statement

- E6-R7 and E6-R10 were executed in an earlier session. Their command text, tool results and timestamps were read by this documentation task from the original session event log, at the event ranges listed in section 4.
- The original session event log is mutable, is not independently signed, and is not tamper-evident.
- This document is a curated record, not cryptographic proof of execution.
- No raw log content is reproduced here. Temporary-root identifiers and user-profile paths are replaced with placeholders.

## 3. Preflight state at R12

| Item | Observed at R12 |
|---|---|
| Branch | `feature/F012-incremental-indexing` |
| HEAD | `742988045f0cbad83d74bd80cf3478ff1df86496` (`7429880`, `docs(F012): record Windows Alpha E4 evidence`) |
| Upstream | `origin/feature/F012-incremental-indexing` at the same commit (synchronized) |
| Working tree | Clean before R12 modifications |
| Staged files | None |

## 4. E6-R7 evidence record

| Field | Value |
|---|---|
| Evidence ID | F012-ALPHA-E6-R7 |
| Exact pytest node ID | `src/monthasdevmind/tests/test_incremental_indexing_alpha_pipeline.py::test_strict_source_denial_is_terminal` |
| Original event range | 4706–4711 |
| Commit at execution | `742988045f0cbad83d74bd80cf3478ff1df86496` (recorded as `HEAD-before` in the original log) |
| Command structure (as recorded) | `& <REPO>\.venv\Scripts\python.exe -B -m pytest '<node>' -p no:cacheprovider --basetemp=<TEMP>\mdm-alpha-e6r7-<random>\basetemp -q` |
| Number of invocations | 1 |
| Execution start | 2026-12-18 14:50:43.993 (+01:00), from the original log |
| Execution end | 2026-12-18 14:50:50.951 (+01:00), from the original log |
| Wall-clock (PowerShell-measured, includes wrapper overhead) | ≈ 6.96 s (derived from start and end) |
| Pytest-reported duration | `1 passed in 0.48s` |
| Pytest summary | `1 passed` (output line `.  [100%]`) |
| Pytest exit code | 0 |
| Tool-call exit code | 0 |

## 5. E6-R10 evidence record

| Field | Value |
|---|---|
| Evidence ID | F012-ALPHA-E6-R10 |
| Exact pytest node ID | `src/monthasdevmind/tests/test_incremental_indexing_alpha_pipeline.py::test_incremental_dry_run_classifies_modified_deleted_and_added` |
| Original event range | 4950–4955 |
| Commit at execution | `742988045f0cbad83d74bd80cf3478ff1df86496` (recorded as `HEAD-before` in the original log) |
| Command structure (as recorded) | `& <REPO>\.venv\Scripts\python.exe -B -m pytest $node -p no:cacheprovider --basetemp=<TEMP>\mdm-alpha-e6r10-<random>\basetemp -q`, where `$node` is the node ID above |
| Number of invocations | 1 |
| Execution start | 2026-12-18 15:09:31.318 (+01:00), from the original log |
| Execution end | 2026-12-18 15:09:33.004 (+01:00), from the original log |
| Wall-clock (PowerShell-measured, includes wrapper overhead) | ≈ 1.69 s (derived from start and end) |
| Pytest-reported duration | `1 passed in 0.33s` |
| Pytest summary | `1 passed` (output line `.  [100%]`) |
| Pytest exit code | 0 |
| Tool-call exit code | 0 |

## 6. Original evidence provenance and verification classifications

| Item | E6-R7 | E6-R10 | Classification |
|---|---|---|---|
| Exact node ID | Recorded in command text | Recorded in command text | DIRECTLY VERIFIED (original log) |
| Node exists in source | Confirmed at `test_incremental_indexing_alpha_pipeline.py:169` | Confirmed at `test_incremental_indexing_alpha_pipeline.py:109` | DIRECTLY VERIFIED (R12 read-only grep) |
| Commit SHA | `742988045f…` | `742988045f…` | DIRECTLY VERIFIED (original log, `HEAD-before`); matches R12 preflight HEAD |
| Execution timestamps | Recorded | Recorded | DIRECTLY VERIFIED (original log, mutable) |
| Windows build | Not recorded | Not recorded | NOT AVAILABLE |
| Python version | Not recorded | Not recorded | NOT AVAILABLE |
| pytest version | Not recorded | Not recorded | NOT AVAILABLE |
| Command structure | Recorded | Recorded | DIRECTLY VERIFIED (original log) |
| Number of invocations | 1 | 1 | DIRECTLY VERIFIED (original log) |
| Exit code | 0 | 0 | DIRECTLY VERIFIED (original log) |
| Pytest summary | `1 passed in 0.48s` | `1 passed in 0.33s` | DIRECTLY VERIFIED (original log) |
| Environment restoration | All five variables restored, `APPDATA` unchanged | Same | DIRECTLY VERIFIED (original log, user-run script output) |
| Temporary-root cleanup | Removed; no reparse points; no escaped descendants | Same | DIRECTLY VERIFIED (original log, script output) |
| Process observations | No pytest process lines printed | Same | DIRECTLY VERIFIED (original log, script output) |
| Post-execution repository status | Staged count 0; HEAD unchanged; working-tree cleanliness not recorded | Same | PARTIALLY AVAILABLE (see section 8) |
| Any prior review of these runs | None found in repository records | None found in repository records | NOT AVAILABLE |

Versions note: the Windows build, Python 3.15.2 and pytest 9.2.0 values recorded in Evidence-01 §6 were observed after E1 and E2, at HEAD `88b6d06`. They are not evidence of the E6 environment and are not applied here.

## 7. Execution environment

- The E6 runs used the repository virtual environment at `<REPO>\.venv\Scripts\python.exe` on the executing host, with `PYTHONPATH` set to `<REPO>\src` for the run.
- Windows build, Python version and pytest version for E6 are NOT AVAILABLE.

## 8. Test results

| Evidence | Nodes | Invocations | Pytest result | Exit code |
|---|---:|---:|---|---:|
| E6-R7 | 1 | 1 | `1 passed in 0.48s` | 0 |
| E6-R10 | 1 | 1 | `1 passed in 0.33s` | 0 |

- Both nodes are distinct from the 27 distinct nodes recorded in Evidence-01, -02 and -03. The node lists in those documents were compared directly and do not contain either E6 node.

## 9. Isolation and cleanup observations

- Each run used a fresh container directory under the user TEMP location, created with a random 16-byte identifier and an absent `basetemp` path, and refused if the container already existed, if its parent was not TEMP, or if it was inside the repository.
- Isolated environment variables for the run: `HOME`, `USERPROFILE`, `LOCALAPPDATA`, `XDG_STATE_HOME`, `PYTHONPATH`. All were restored through a `finally` block (recorded as restored for both runs). `APPDATA` was recorded as unchanged.
- E6-R7 cleanup: container directory present, not a reparse point, 9 descendants, 0 reparse descendants, 0 escaped descendants, removed.
- E6-R10 cleanup: container directory present, not a reparse point, 10 descendants, 0 reparse descendants, 0 escaped descendants, removed.
- Process observations: Two pre-existing Python processes were listed before and after both executions and were not attributed to the E6 runs. No pytest process lines were printed in either run.
- These observations are not exhaustive process or handle isolation proof.

## 10. Aggregate count reconciliation

| Record | Distinct nodes | Reported pytest executions | Source |
|---|---:|---:|---|
| Evidence-01 (E1 8 nodes ×1; E2 6 nodes ×3) | 14 | 4 | Documented |
| Evidence-02 (E3) | 12 | 1 | Documented |
| Evidence-03 (E4) | 1 | 1 | Documented |
| **Documented cumulative (through E4)** | **27** | **6** | Evidence-01, -02, -03 |
| E6-R7 | 1 | 1 | Directly observed in original log (this document) |
| E6-R10 | 1 | 1 | Directly observed in original log (this document) |
| **Arithmetic total with E6 (PROVISIONAL)** | **29** | **8** | Arithmetic total from documented records. PROVISIONAL: not exhaustive, not independently verified, excludes the 2026-12-18 13:31 UTC launcher-stage attempt |

Reconciliation results:

1. The proposed R11 candidate of 29 distinct nodes and 8 invocations is arithmetically consistent with the documented cumulative total of 27 nodes and 6 executions plus the two E6 executions.
2. E6-R7 and E6-R10 are new distinct nodes; neither appears in the earlier node lists.
3. The E2 reruns are counted as invocations only, not as distinct nodes, consistent with Evidence-01 §5.
4. Reported and directly observed categories are kept separate here: the 27/6 documented total is USER-PROVIDED WINDOWS HOST EVIDENCE; the E6 entries are DIRECTLY OBSERVED IN ORIGINAL SESSION LOG.
5. Count discrepancy A (historical 26/5 wording): F012 v1.48 and F038 v1.10 contain the documentation updates prepared in R17. The historical 26/5 wording at F012 line 24 and F038 §8 line 176 is preserved as historical evidence; the v1.48 and v1.10 changelog rows and the F038 §8 addendum record 27/6 through E4 and the provisional 29/8. These changes remain uncommitted. 29/8 remains PROVISIONAL.
6. Unresolved discrepancy B: Evidence-03 refers to "E5-R1". No execution record establishes its identity, and no E5 test execution record exists in `docs/evidence`. A read-only repository observation is a leading hypothesis, not a verified classification; E5-R1 remains UNRESOLVED. The 29/8 total therefore cannot be fully verified against a complete execution inventory. Whether any undocumented E5 pytest invocation occurred is NOT AVAILABLE in repository records.
7. Consequence: the 29-distinct and 8-invocation totals are a candidate reconciliation, not a verified total. They are not published as verified in the specification or manifest by this increment.

### Addendum (2026-12-19, documentation decision)

- **Unrecorded launcher-stage attempt.** On 2026-12-18 at 13:31 UTC (original session event range 4492-4505), PowerShell executed and the Python launcher executed. Pytest start is UNRESOLVED: no pytest result, summary, or exit code was recorded. The attempt adds no distinct node and is not counted as a verified pytest invocation. This note does not claim that pytest definitely did not start.
- **Evidence-01 supersession.** Evidence-01 identified three uncovered CLI `@_NATIVE` index tests. The budget-over-24-targets test was subsequently covered by E4 (Evidence-03). Two CLI index tests remain without recorded execution: `test_index_human_output_is_labelled_non_authoritative` and `test_index_source_changed_maps_to_exit_9`. Evidence-01 is not modified.

## 11. Evidence integrity limitations

- The E6 facts are taken from a mutable, unsigned, non-tamper-evident session log.
- No raw log file is retained in the repository; this document is a curated extract.
- The Windows build, Python version and pytest version for E6 are not recorded.
- The working-tree cleanliness after E6 is not recorded.
- No independent re-execution was performed in R12 or by this document.
- The R12 grep confirmed that both node IDs exist in source, but does not show that their assertions passed at any particular commit beyond the original log record.

## 12. Residual risks

- R17 applied the authorized F012 v1.48 and F038 v1.10 documentation changes. No staging or commit has occurred.
- Manifest regeneration remains HOLD.
- E5-R1 remains UNRESOLVED.
- The launcher-attempt pytest start remains UNRESOLVED.
- Count discrepancy B (undocumented E5 execution status) may change the invocation total.
- Native behaviour is not qualified by these two tests; they cover single-node pipeline contracts only.
- Missing version and working-tree records limit reproducibility of the environment.
- The original session log can be altered; this document cannot prove execution.
- Complete suite behaviour is not covered.

## 13. Unchanged gate classifications

- G4/G5/G6 OPEN. G9 BLOCKED.
- N6P-D3 OPEN. N6 NOT NATIVE QUALIFIED.
- IPC-D8 OPEN. IPC-D9 OPEN.
- P4-D3 OPEN. P4-D5 OPEN.
- C3 global incomplete. N1–N15 NOT NATIVE QUALIFIED.
- OUT-D6 ACCEPTED Option A. OUT-D7 ACCEPTED Option B. JOB-D3 unchanged.
- Windows Broker HOLD. Production BLOCKED.
- Alpha Stable NOT DECLARED.

## 14. Explicit statement

No tests were executed during R12. No pytest, pytest collection, Python execution, uv, Ruff, native experiment, dependency installation or broker execution was performed. The E6 facts above were read from the original session log and from read-only repository inspection only.
