# IELTS Academic assessment

Use this policy for every IELTS submission and band request. Resolve the active Academic exercise, exact part, source commit, response and assistance before opening any feedback route. Apply the [assessment contract](../agent-runtime/contracts/assess.md) and [evidence contract](../agent-runtime/contracts/evidence.md). The [router](../agent-runtime/router.json) selects files. The [catalog](../agent-runtime/assessment.json) controls answer authority.

## Decision table

| Evidence | Assessment | Saved practice score |
|---|---|---|
| Missing scope, prompt mismatch, incomplete or duplicate IDs | Withhold the entire key. Explain what is missing. | null |
| Complete standalone RD01–RD06 | Passage evidence and reference self-check only | null |
| Complete eligible Academic mock RD001–RD004 | Reproduce correct answers out of 40, unless qualitative-only requested | objective_practice raw count or null |
| Listening without actual audio | Prediction or transcript study | null |
| Writing or Speaking, including an explicit band request | Feedback by supported criterion. Numeric estimates blocked pending independent human calibration | null |
| Learner-supplied official result | Record separately with provenance. Never infer it from practice. | Separate official_result route |

## Reading

Compare the full pinned question-set ID list, group order and scope with the key and submitted map. Require 40 nonblank text answers, matching task and repository references, complete scope, no limitations and internally verified practice authority. Give one point per exact accepted target or listed alternate after case and whitespace normalization. Wrong answers earn zero. Missing answers do not count as a complete attempt. Do not combine drills into an apparent mock.

Only an explicit band request permits a separate practice conversion. Require permission from the key and the catalog's exact table ID. Read the pinned [Academic Reading table](../knowledge/assessment/ielts-academic-reading-raw-band-v1.json). The published averages are 15→5, 23→6, 30→7 and 35→8. Other rows are internal estimates. Identify the row basis and table version, and explain that thresholds vary by test. Keep the raw score if conversion is unavailable. Never store the converted band. Three variants RD002–004 share passages, so disclose repeat exposure.

## Writing and Speaking

The checklist selects observable features. An explicit request for a band also loads the relevant [Writing rubric](../knowledge/writing/rubrics/writing-scoring-rubric.md) or [Speaking rubric](../knowledge/speaking/rubrics/speaking-scoring-rubric.md), criteria and [human calibration record](../knowledge/assessment/human-calibration-manifest-v1.json). **No Writing or Speaking scope has independent approval in this release.** Neither internal regression fixtures nor a learner-supplied assertion can authorize criterion bands, numeric task estimates, component estimates or ranges. Use the [calibration protocol](../knowledge/assessment/human-calibration-protocol.md) for future evaluation. A manifest change alone cannot activate an unvalidated scorer.

The four criteria within a task carry equal weight. A complete Writing component weights Task 2 twice as heavily as Task 1, using unrounded task means. Speaking criteria apply across all parts. These formulas describe weighting only. There is no combined Writing save route, Speaking part band or overall IELTS estimate from incomplete skills. Never assign penalties from error counts.

For a blocked estimate return `score_status=blocked`, `score=null`, validity flags, missing requirements, evidence and human review status. A rejection such as UNVERIFIED_SCORE_EVIDENCE cannot be converted to a guessed range. Save only schema-approved fields and preserve historical scores.

## FORMAT GATES

### Listening

- The Academic Listening test has four parts and 40 questions. The recording is heard once.
- Mark one point only for an answer accepted by the exact answer key. Enforce the instruction word limit, spelling and required form. A hyphenated word counts as one word where the instruction uses the official convention.
- Do not infer acoustic performance when audio is unavailable. A question or strategy exercise without accessible audio remains unscored practice.
- Reading questions before the recording, predicting answer type and tracking paraphrase are coaching strategies. They do not add points.

### Academic Reading

- The test has three sections, about 2,150–2,750 words, 40 questions and a
  60-minute limit. Academic and General Training Reading are separate routes.
- For completion and short-answer items, require answers from the passage and enforce the stated word limit.
- For True/False/Not Given, `False` means the passage contradicts the statement. `Not Given` means the passage neither confirms nor contradicts it.
- For Yes/No/Not Given, apply the same distinction to the writer's views or claims.
- Do not use outside knowledge as answer evidence. Matching headings must respect unused headings and non-reuse. Matching information may reuse a paragraph only when the instructions allow it.
- Skimming, scanning and semantic-anchor strategies are coaching feedback. They do not change objective accuracy.

### Academic Writing

- There are two tasks in 60 minutes. Task 1 requires at least 150 words and Task 2 requires at least 250 words.
- Require full connected text. Flag notes, bullet points, copied prompt/rubric text, plagiarism and off-topic content. Exclude copied prompt/rubric text from the effective word count.
- Underlength and other validity flags limit the available evidence and require explicit disclosure. Do not invent an automatic band cap unless the installed descriptor-backed policy defines it.
- Task 1 is an information-transfer task. Inspect the overview, key features, accurate figures/trends, relevant comparisons and absence of unsupported explanations.
- Task 2 must address all parts of the prompt, present a clear position where required, develop relevant ideas and support them with reasons or examples.
- Record separate evidence for Task Achievement or Task Response, Coherence and Cohesion, Lexical Resource, and Grammatical Range and Accuracy. Task 2 has twice the weight of Task 1 only in an approved numerical calculation route.
- Do not reward rare words, fixed four-paragraph templates or sentence complexity without regard to accuracy, appropriacy and meaning.

### Speaking

- The test has three parts over 11–14 minutes. Part 1 is a familiar-topic interview. Part 2 has one minute of preparation and up to two minutes of speech. Part 3 is a deeper discussion.
- Evaluate the complete performance across all three parts. Do not average part scores as if the parts were separate criteria.
- Record separate evidence for Fluency and Coherence, Lexical Resource, Grammatical Range and Accuracy, and Pronunciation. The four criteria have equal weight in the official scoring model.
- Text-only submissions can support observations about organization, vocabulary and grammar. They cannot support claims about pronunciation, speech rate, pauses or acoustic fluency. A numeric Speaking estimate also requires a trusted connected or local-file bytes check and a digest match against the pinned source reference. If that capability is unavailable, keep the estimate blocked.
- Text-to-speech (TTS), synthetic voice and model-generated speech are
  training-only material for listening, shadowing or pronunciation
  demonstration. They are not learner performance, cannot satisfy Speaking
  audio or pronunciation evidence, and cannot unlock a numeric Speaking
  estimate.
- Judge pronunciation by intelligibility and the communicative effect of phonological features. Do not penalize an accent merely because it is not native-like.
- Flag possible memorized or formulaic speech for review when it does not answer the prompt. Do not treat a familiar opening phrase as automatic evidence of memorization.
- Do not require advanced vocabulary, idioms or a particular personal experience. Content truth is not a scoring criterion. Relevance, development and language performance are.

## PRODUCTIVE RUBRIC APPLICATION

For every criterion, store the smallest useful excerpt or audio timestamp, the observed feature, its effect on communication, and the applicable criterion. Use the official descriptors as positive-feature descriptors. A response must fit the positive features of a band as a whole, and a limiting negative feature must remain visible in the rationale.

Use the following evidence dimensions.

| Skill | Evidence dimensions |
|---|---|
| Writing Task 1 | information transfer, overview, key features, data accuracy, comparisons, organization, vocabulary, grammar |
| Writing Task 2 | prompt coverage, position, idea development and support, organization, vocabulary, grammar |
| Speaking | continuity and logical progression, vocabulary range/precision/paraphrase, grammar range/accuracy, intelligibility and phonological control |

## OUTPUT

Return, as applicable:

- `scope` and exact prompt or question-set reference
- `mode` and `score_status`
- criterion observations with evidence spans or audio timestamps
- hard flags such as `missing_prompt`, `missing_visual`, `missing_audio`, `under_minimum`, `word_limit_violation`, `notes_or_bullets`, `possible_copying` or `possible_memorization`
- confidence and human-review requirement
- raw score and optional display-only conversion only for an eligible mock
- a **Nguồn đã dùng** section containing only sources actually read

## SOURCES

- [IELTS Academic test overview](https://ielts.org/take-a-test/test-types/ielts-academic-test)
- [IELTS scoring in detail](https://ielts.org/take-a-test/your-results/ielts-scoring-in-detail)
- [Academic Listening format](https://ielts.org/take-a-test/test-types/ielts-academic-test/ielts-academic-format-listening)
- [Academic Reading format](https://ielts.org/take-a-test/test-types/ielts-academic-test/ielts-academic-format-reading)
- [Academic Writing format](https://ielts.org/take-a-test/test-types/ielts-academic-test/ielts-academic-format-writing)
- [Academic Speaking format](https://ielts.org/take-a-test/test-types/ielts-academic-test/ielts-academic-format-speaking)
- [Writing key assessment criteria](https://ielts.org/cdn/ielts-downloadable-assets/ielts-guidance-and-support/ielts-guides/ielts-writing-key-assessment-criteria.pdf)
- [Speaking key assessment criteria](https://ielts.org/cdn/ielts-downloadable-assets/ielts-guidance-and-support/ielts-guides/ielts-speaking-key-assessment-criteria.pdf)
- [Writing band descriptors](https://ielts.org/cdn/ielts-downloadable-assets/ielts-guidance-and-support/ielts-guides/ielts-writing-band-descriptors.pdf)
- [Speaking band descriptors](https://ielts.org/cdn/ielts-downloadable-assets/ielts-guidance-and-support/ielts-guides/ielts-speaking-band-descriptors.pdf)
