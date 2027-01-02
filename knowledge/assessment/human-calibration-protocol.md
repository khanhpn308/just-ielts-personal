# Human calibration protocol

This protocol defines the evidence required before a productive practice scorer
can be described as human-calibrated. The current repository has arithmetic
regression coverage. It has not completed this protocol.

## Writing set

- 40 original or licensed candidate scripts
- 10 scripts in each target band 5, 6, 7 and 8
- Two independent raters for all four Writing criteria
- One adjudicated record for every disagreement
- A held-out set that is never used to tune the scorer

Release gates are at least 85% of criterion ratings within 0.5 band, weighted
kappa of at least 0.75, mean absolute error of at most 0.5 band on the held-out
set and zero unresolved disagreements.

## Speaking set

TTS files in `knowledge/speaking/audio_training/` are training-only. They are
excluded from pronunciation calibration and cannot open a full Speaking band.
Full Speaking calibration requires human-recorded Parts 1–3, verified audio
bytes, two independent raters and the same agreement gates.

## Status semantics

`internal_regression_passed` means arithmetic, schema and fail-closed regression
tests passed. `human_calibrated` may be set only after the evidence above is
stored and independently reviewed. Neither status is an official IELTS result.

## Current release

No eligible human-rated script or candidate recording is installed. Both
Writing and Speaking return `score_status=blocked`, `score=null` and
`human_calibration_required`. Pronunciation stays unscored for TTS and text.
Synthetic ratings exercise the calculation helpers only. Changing a status,
scope list, source ID, audio hash or self-reported flag cannot authorize a
productive score. Enabling one requires a reviewed implementation that verifies
independent evidence and, for Speaking, actual candidate recordings.
