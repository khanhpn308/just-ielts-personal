# Free learning source registry

This directory records high-quality free or openly licensed resources that can
support the JUST IELTS curriculum.

The registry separates access from redistribution rights. A resource can be
free to use on its own website while still prohibiting a public mirror of its
PDFs, audio, questions, transcripts or answer keys. Official IELTS, British
Council, IDP and Cambridge resources are therefore recorded as links unless a
specific redistribution licence is confirmed.

## Integration rules

1. Read the source licence and acknowledgements before downloading anything.
2. Use `repo_action = "link_only"` for official materials without a clear
   redistribution grant.
3. Use `repo_action = "candidate_with_attribution"` only for resources with an
   explicit open licence. Keep the attribution, licence and change history with
   every imported file.
4. Put original exercises and explanations in `knowledge/` with
   `origin_type = "tutor_created"` or `origin_type = "authorized_original"`.
5. Keep purchased books, licensed audio and learner-specific extracts outside
   the public template unless the licence explicitly permits redistribution.

The registry is a curriculum input. It is not a copy of any third-party test
bank.

## Assessment source tiers

For IELTS band-assessment rules, keep source authority separate from learner
success stories.

- **Tier A** official IELTS, British Council, IDP or Cambridge format,
  scoring, criteria and descriptor sources. Only Tier A can create a hard
  validation or scoring rule.
- **Tier B** official-hosted candidate stories with an explicitly reported
  score. They may support a clearly labelled practice recommendation, but they
  do not establish causation or replace a descriptor.
- **Tier C** teacher or candidate stories with a scorecard or detailed score
  breakdown. Treat them as self-reported case studies and keep the module,
  date and evidence status.
- **Tier D** anonymous posts, unsupported claims, estimated scores or stories
  that mix Academic and General Training. Do not use them in the harness.

If a personal recommendation conflicts with an official source, the official
source wins. Store the provenance and confidence of any soft recommendation.
