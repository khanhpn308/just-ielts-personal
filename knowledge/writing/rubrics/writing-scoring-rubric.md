---
id: WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001
title: IELTS Academic Writing descriptor-backed scoring rubric
type: rubric
skill: writing
module: academic
status: blocked_pending_human_calibration
score_mode_default: qualitative_only
estimate_evidence_schema: ielts-descriptor-estimate-v1
descriptor_version: IELTS-WRITING-DESCRIPTORS-2023
scorer_version: JUST-IELTS-WRITING-DESCRIPTOR-SCORER-V1
calibration_set_id: IELTS-DESCRIPTOR-WRITING-CALIBRATION-V1
score_mode_opt_in: blocked
save_contract: agent-runtime/contracts/evidence.md#practice-attempt
source_refs:
  - https://ielts.org/take-a-test/test-types/ielts-academic-test/ielts-academic-format-writing
  - https://ielts.org/cdn/ielts-downloadable-assets/ielts-guidance-and-support/ielts-guides/ielts-writing-key-assessment-criteria.pdf
  - https://ielts.org/cdn/ielts-downloadable-assets/ielts-guidance-and-support/ielts-guides/ielts-writing-band-descriptors.pdf
---

# IELTS Academic Writing descriptor-backed scoring rubric

Use this teaching rubric to identify evidence for each criterion. Numeric estimates are blocked pending independent human calibration. The version and calibration_set_id identify internal regression fixtures only. See the [human calibration record](../../assessment/human-calibration-manifest-v1.json). Annotated exemplars are teaching examples. Never infer a learner band from resemblance to one.

## Preconditions

1. Resolve the exact Academic prompt and task type before scoring.
2. Receive the complete submitted response for that task. A partial response
   supports bounded feedback only.
3. Count words after removing copied prompt text. Flag fewer than 150 words in
   Task 1 or fewer than 250 words in Task 2.
4. Flag notes, bullet points, disconnected fragments, plagiarism, memorised
   text or an off-topic response for human review. Do not convert a flag into an
   invented fixed deduction.
5. Store an evidence span for every criterion. A criterion without evidence is
   `unresolved`, not zero.

## Criterion evidence contract

| Criterion | Required evidence |
|---|---|
| Task Achievement, Task 1 | Visual type, overview, selected key features, accurate data or stages, relevant comparisons and any omitted/unsupported claims |
| Task Response, Task 2 | Prompt requirement map, clear position, relevant main ideas, development, evidence/examples and conclusion consistency |
| Coherence and Cohesion | Paragraph map, progression between ideas, sequencing, reference/substitution and cohesive devices with their communicative effect |
| Lexical Resource | Representative vocabulary across the response, precision, appropriacy, collocation, paraphrase, spelling and word-formation error impact |
| Grammatical Range and Accuracy | Representative simple and complex structures, accuracy patterns, punctuation and whether errors obstruct communication |

## Band anchors

Apply the descriptor whose positive features the script fully fits. A serious
negative feature can limit the rating. Do not average keyword counts, linking
word counts, type-token ratios or rare-word counts into a band.

| Band | Task and organisation anchor | Language anchor |
|---|---|---|
| 9 | Prompt fully addressed and explored in depth. Position, ideas and support are complete. Message is effortless to follow and paragraphing is skilful. | Vocabulary is flexible and precise. Structures are wide, accurate and natural. Errors are rare slips with minimal effect. |
| 8 | Prompt is sufficiently addressed. Position and ideas are clear, relevant and well developed. Organisation is logical with only occasional lapses. | Wide vocabulary and structures are used flexibly. Most sentences are error-free. Inaccuracies are occasional. |
| 7 | Main parts are addressed. Position is clear and developed. Ideas are relevant, extended and supported, though some over-generalisation or imprecision may occur. Progression and paragraphing are effective. | Vocabulary permits flexibility and precision. A range of complex structures is used. A few errors may remain but do not impede communication. |
| 6 | Main parts are addressed, though unevenly. Position is relevant but may be unclear, repetitive or insufficiently justified. Overall progression exists but cohesion can be mechanical. | Vocabulary is adequate and meaning is generally clear. Simple and complex sentences are mixed. Errors occur but rarely impede communication. |
| 5 | The prompt is only partly addressed. Ideas are limited, repetitive or underdeveloped. Organisation is not consistently logical and paragraphing may be weak. | Vocabulary and grammar are limited. Errors are noticeable and may cause difficulty for the reader. |
| 4 and below | Important prompt requirements are missing, irrelevant or barely developed. Organisation and language frequently break down. | Use the official descriptor level only when the observed evidence supports it. Do not extrapolate from a short or incomplete submission. |

The anchor table is a routing aid. Criterion decisions must cite the applicable
official descriptor and the submitted text, not just the table row.

## Feedback and save

Report the supported scope and a short excerpt or timestamp for each observable criterion. Explain its effect and propose one change to try independently. Mark missing evidence as unresolved. Give measurable observations only when verifiable. Never turn counts into a penalty, band, range or confidence percentage.

For a band request return `score_status=blocked`, `score=null`, the missing human calibration and any additional limitations. Save actual work with `score=null` under the [evidence contract](../../../agent-runtime/contracts/evidence.md). Do not save a synthetic model score, example score or internal fixture.
