# Historical scoring harness arithmetic audit

> Archived observations about an earlier implementation. The numbers below
> describe deterministic fixtures with supplied ratings. They do not measure
> model agreement with human examiners or authorize a learner band. In the
> current release the productive APIs block numeric results, even for complete
> synthetic inputs. Refer to [the calibration protocol](human-calibration-protocol.md)
> and the current tests for the active behaviour.

Audit target: `file_learning/scoring.py` and its scoring/descriptor tests.
The report includes the final audio/provenance gates and regression tests run
with Python 3.12 in the repository root.

## Overall test run

| Run | Expected | Actual | Result |
|---|---:|---:|---|
| `python3 -m unittest discover -s file_learning -p 'test*.py' -v` | 153 tests, with one hosted-fixture skip | 152 passed, 0 failed, 1 skipped | **PASS** |
| `file_learning.test_scoring_harness` | 11 passed | 11 passed, 0 failed | **PASS** |

The skipped test is `test_frozen_f10_due_and_read_only_rollover`, which requires a
hosted F10 fixture and is unrelated to scoring.

## Reading raw-score conversion

The expected Academic Reading table is the 41-entry 0–40 map in
`ACADEMIC_READING_RAW_TO_BAND`. Every raw value was converted through
`score_reading_official` and compared with the expected value.

| Check | Expected | Actual | Result |
|---|---:|---:|---|
| Raw-score domain coverage | 41 entries, 0 through 40 | 41 entries, 0 through 40 | **PASS** |
| Raw-to-band comparisons | 41 exact matches | 41 exact matches, 0 mismatches | **PASS** |
| Invalid raw values (`-1`, `41`, `2.5`, `True`, `"20"`) | 5 `ValueError`s | 5 `ValueError`s with `RAW_SCORE_OUT_OF_RANGE` | **PASS** |
| Unsupported score mode | 1 `ValueError` | 1 `ValueError` with `UNSUPPORTED_SCORE_MODE` | **PASS** |
| Reference conversion with unverified table ID | 1 `ValueError` | 1 `ValueError` with `UNSUPPORTED_READING_TABLE` | **PASS** |

The practice and reference routes both reject a non-pinned `table_id` with
`UNSUPPORTED_READING_TABLE`. No unverified table metadata is accepted.

## Writing integer bands and calculation

For each band 0 through 9, all four Task 1 criteria and all four Task 2 criteria
were set to that integer. Each result was expected to be an unblocked,
unofficial practice estimate with the same reported band.

| Check | Expected | Actual | Result |
|---|---:|---:|---|
| Integer band fixtures | 10/10 bands | 10/10 exact bands, 0 failures | **PASS** |
| Task 2 double weighting (`T1=9`, `T2=6`) | 7.0 | 7.0 | **PASS** |
| Half-band task mean (`[6,6,7,7]`) | 6.5 | 6.5 | **PASS** |
| Missing response (`response_complete=False`) | blocked, `response_incomplete`, null band | blocked, flag present, null band | **PASS** |
| Copied prompt supplied as `validity_flags=["copied_prompt"]` | blocked, null band | blocked, null band | **PASS** |
| Underlength and missing visual flags | blocked, null band | blocked, null band | **PASS** |

The final repository includes the Academic Writing visual assets
`knowledge/writing/assets/WR-AUTH-T1-003-glass-recycling.svg` and
`knowledge/writing/assets/WR-AUTH-T1-004-courtyard-plans.svg`. Missing-visual
validation remains fail-closed for Task 1 evidence.

The low-level scorer has no response text or prompt argument, so it cannot detect
copied prompt text by itself. It blocks correctly when the caller supplies the
flag. Automatic copied-prompt detection therefore remains outside this harness.

`score_writing_component` now returns a structured blocked result when criterion
evidence spans are missing. A valid component requires one non-empty linked span
per criterion and emits `component_task` for schema validation.

## Speaking integer bands and audio gates

Each of the four Speaking criteria was set to every integer from 0 through 9,
with all three parts, `audio_complete=True`, and a non-empty audio source ID.

| Check | Expected | Actual | Result |
|---|---:|---:|---|
| Integer band fixtures | 10/10 bands | 10/10 exact bands, 0 failures | **PASS** |
| Missing audio (default `audio_complete=False`) | blocked, `audio_incomplete`, null band | blocked, flag present, null band | **PASS** |
| Complete flag with missing source ID | blocked, `audio_source_missing`, null band | blocked, flag present, null band | **PASS** |
| Incomplete part scope (`("part-1",)`) | blocked, `incomplete_parts`, null band | blocked, flag present, null band | **PASS** |
| Copied prompt supplied as a validity flag | blocked, null band | blocked, null band | **PASS** |
| Audio `verification_method`, `bytes_verified`, source SHA match | all required and matching | each tamper case rejected | **PASS** |

`verify_audio_bytes` reads an accessible local file, computes SHA-256 and byte
count, and rejects empty, unavailable or mismatched files. The validator also
requires the evidence source SHA to match the verified envelope SHA.

Malformed `parts=None` and malformed string `parts="part-1"` both raise
`SPEAKING_PARTS_INVALID`.

## Quarter-band boundary checks

The expected behavior is a `half_band_boundary` flag, `score_status="blocked"`,
and `reported_band=null` at an exact quarter-band tie.

| Check | Expected | Actual | Result |
|---|---:|---:|---|
| Writing task vectors with criterion mean at `.25`/`.75` | 5,000 flagged of 10,000 | 5,000 flagged, 0 misses | **PASS** |
| Speaking vectors with criterion mean at `.25`/`.75` | 5,000 flagged of 10,000 | 5,000 flagged, 0 misses | **PASS** |
| Combined Writing weighted sum pairs | 222 flagged ties among 1,369 feasible sum pairs | 222 flagged, 0 misses | **PASS** |

Combined Writing now propagates a quarter tie in either task to the blocked
result. With Task 1 criteria `[6,6,6,7]` and all Task 2 criteria at 6, the
result has `half_band_boundary` and a null reported band.

## Invalid-input error checks

The following malformed paths all produced the expected `ValueError` and error
code: incomplete Writing criteria, out-of-range criterion score, invalid
validity flag, non-boolean `response_complete`, invalid word-count type,
non-boolean `visual_present`, incomplete Speaking criteria, out-of-range
Speaking score, non-boolean `audio_complete`, `parts=None`, malformed string
parts, and unverified practice/reference table IDs. This is 13/13 invalid-path
checks passing.

TTS training assets are rejected as candidate Speaking audio evidence and remain
training-only. Their manifest hashes and pronunciation-scoring prohibition are
covered by the authored Speaking regression tests.

The scoring-result JSON Schema validates strict Writing Task 1/Task 2 criterion
objects, Speaking criteria, blocked results, Overall arithmetic results and
Reading reference conversions. `score_overall` records all four skill inputs,
the unrounded mean and the half-band result in separate arithmetic metadata.

## Audit conclusion

Core conversion and integer-band fixtures are green. Missing-response,
missing-audio, copied-prompt markers and exact copied prompt text, and
quarter-boundary blocking paths are green at both scorer and save-validator
levels. All identified audit gaps were fixed and covered by regression tests.

## Post-audit regression run

The full suite was rerun after the fixes with 153 discovered tests, 152 passes,
zero failures and one unrelated hosted-fixture skip. The rerun included the
`verification_method`, `bytes_verified` and source-SHA matching gates for
Speaking audio, exact copied-prompt rejection, all 41 Reading raw values,
Writing/Speaking bands 0–9 and invalid-input paths.
