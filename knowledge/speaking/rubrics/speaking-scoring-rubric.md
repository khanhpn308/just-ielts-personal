---
id: SP-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001
title: IELTS Academic Speaking descriptor-backed scoring rubric
type: rubric
skill: speaking
module: academic
status: blocked_pending_human_calibration
score_mode_default: qualitative_only
estimate_evidence_schema: ielts-descriptor-estimate-v1
descriptor_version: IELTS-SPEAKING-DESCRIPTORS-PUBLIC-SNAPSHOT-V1
scorer_version: JUST-IELTS-SPEAKING-DESCRIPTOR-SCORER-V1
calibration_set_id: IELTS-DESCRIPTOR-SPEAKING-CALIBRATION-V1
score_mode_opt_in: blocked
save_contract: agent-runtime/contracts/evidence.md#practice-attempt
source_refs:
  - https://ielts.org/take-a-test/test-types/ielts-academic-test/ielts-academic-format-speaking
  - https://ielts.org/cdn/ielts-downloadable-assets/ielts-guidance-and-support/ielts-guides/ielts-speaking-key-assessment-criteria.pdf
  - https://ielts.org/cdn/ielts-downloadable-assets/ielts-guidance-and-support/ielts-guides/ielts-speaking-band-descriptors.pdf
---

# IELTS Academic Speaking descriptor-backed scoring rubric

Use this teaching rubric to identify evidence for each criterion. Numeric estimates are blocked pending independent human calibration. The version and calibration_set_id identify internal regression fixtures only. See the [human calibration record](../../assessment/human-calibration-manifest-v1.json). Annotated exemplars are teaching examples. Never infer a learner band from resemblance to one.

## Preconditions

1. Resolve the exact Speaking set and identify Part 1, Part 2 and Part 3.
2. A full score estimate requires accessible audio from all three parts. A
   transcript alone can support observable organisation, vocabulary and grammar
   feedback, but cannot support pronunciation, rate, pauses or acoustic
   fluency.
3. The audio gate requires a trusted connected or local file tool to verify the
   accessible candidate-audio bytes. The evidence envelope must record
   `status = accessible_verified`, `verification_method` as
   `connected_tool_bytes` or `local_file_bytes`, `bytes_verified = true` and a
   SHA-256 digest that matches the pinned audio source reference. A hash string
   or caller assertion without a bytes-level check is not sufficient.
4. Text-to-speech (TTS), synthetic voice and model-generated speech are
   training-only material. They may support listening, shadowing or
   pronunciation demonstration, but they are not candidate performance, cannot
   satisfy this audio gate and cannot unlock a numeric Speaking estimate.
5. Store time ranges or transcript spans for every criterion. Low ASR
   confidence, missing audio or truncated turns require human review.
6. Flag suspected memorised responses when they are irrelevant, repeated
   without adaptation or prevent natural topic development. Do not apply a
   fixed automatic deduction.

## Criterion evidence contract

| Criterion | Required evidence |
|---|---|
| Fluency and Coherence | Part/time range showing continuity, meaningful hesitation, repetition/self-correction, logical sequencing, relevance, topic development and discourse markers |
| Lexical Resource | Representative utterances showing range, precision, appropriacy, collocation, paraphrase and effect on intended meaning |
| Grammatical Range and Accuracy | Representative sentence structures, complexity, recurring error patterns and communicative effect |
| Pronunciation | Accessible audio time range showing chunking, rhythm, stress, linking, intonation, phoneme production and intelligibility |

## Band anchors

Apply the descriptor whose positive features the whole performance fits. Do not
score isolated impressive phrases, word counts, accent similarity or silence
counts. Accent itself is not a defect when the speech remains intelligible.

| Band | Fluency and development anchor | Language and pronunciation anchor |
|---|---|---|
| 9 | Fluent with only rare hesitation or repetition. Ideas are fully coherent and appropriately extended. | Vocabulary and grammar are precise and flexible. A full range of pronunciation features is sustained and speech is effortless to understand. |
| 8 | Fluent with very occasional repetition or self-correction. Topic development is coherent, relevant and appropriate. | Wide vocabulary, effective paraphrase and wide structures. Most sentences are error-free. Speech is easily understood. |
| 7 | Long turns are produced readily. Hesitation or repetition does not affect coherence. Discourse markers and topic development are flexible. | Vocabulary and grammar support a range of topics, including some less common language. Errors occur but frequent error-free sentences remain. Pronunciation is generally clear. |
| 6 | The candidate can keep going, though hesitation, repetition or self-correction sometimes reduces coherence. | Vocabulary is sufficient and paraphrase is generally possible. A mix of simple and complex forms is used. Errors rarely impede communication. Pronunciation is generally understood with variable control. |
| 5 | The candidate usually keeps going but relies on repetition, self-correction or slow speech. Complex speech causes disfluency. | Vocabulary and structures are limited and less flexible. Errors and mispronunciations can cause difficulty for the listener. |
| 4 and below | Turns, topic development and comprehension break down frequently. | Use the official descriptor level only when the available full-performance evidence supports it. Do not extrapolate from one short answer. |

The anchor table is a routing aid. Criterion decisions must cite the applicable
official descriptor and the candidate's audio or transcript evidence.

## Feedback and save

Report the supported scope and a short excerpt or timestamp for each observable criterion. Explain its effect and propose one change to try independently. Mark missing evidence as unresolved. Give measurable observations only when verifiable. Never turn counts into a penalty, band, range or confidence percentage.

For a band request return `score_status=blocked`, `score=null`, the missing human calibration and any additional limitations. Save actual work with `score=null` under the [evidence contract](../../../agent-runtime/contracts/evidence.md). Do not save a synthetic model score, example score or internal fixture.
