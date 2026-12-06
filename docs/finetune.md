# Fine-tuning Dataset: Labelling and Checking Rules

## Overview

The fine-tuning dataset trains a 1.5B scorer model to score ideas on six dimensions
(demand_pain, competition, differentiation, feasibility, risk, learning).
Scorer prompts are versioned; P27 drafts and P28 evaluation use `scorer_prompt@v2`.

## Labelling Rules (Evaluation Set — P26)

Each team member independently labels all 42 evaluation candidates as one of:
- **GO** — strong idea, should proceed
- **PIVOT** — has potential but needs adjustment (weak dimension, moderate competition)
- **NO-GO** — fatal flaw (duplicate, infeasible, risk blockers, or very low scores)
- **INSUFFICIENT_EVIDENCE** — not enough data to judge

### How to label

1. Run: `python -m jobs.evaluation.label_ui --labeller <your-name>`
2. Read the idea title, description, and profile carefully
3. Consider: Would this idea pass the verdict engine gates?
   - Evidence gate: would there be >= 3 sources from >= 2 platforms?
   - Feasibility gate: is estimated_hours <= available_hours?
   - Risk gate: are there legal/privacy/ToS blockers?
   - Duplicate gate: is this a clone with differentiation < 3?
4. If gates pass, would the weighted score be >= 70 (GO), < 50 (NO-GO), or between (PIVOT)?
5. Click the appropriate button. Add optional notes for borderline cases.

### Resolving disagreements

After both members label: `python -m jobs.evaluation.resolve_labels`

This computes Cohen's kappa and shows disagreements for interactive resolution.
Target: kappa >= 0.6 (substantial agreement).

## Checking Rules (Fine-tuning Examples — P27)

Generate drafts from stored KB cards, validator features, ideation-service outputs,
and the configured large model:

1. Run in WSL under a bounded timeout: `timeout 7200 python -m jobs.finetune.build_dataset`
2. The job writes append-only `data/finetune/drafts_real.jsonl` and a resumable
   checkpoint, so rerun the same command after a timeout. It fails instead of
   substituting synthetic evidence or scores.
3. Check the printed counts. The target is at least 360 drafts, at least 50 per
   dimension, and at least 10 examples in each integer score level from 0 to 5
   (scores are assigned to their nearest integer level).
4. The builder reports a runtime estimate after its first measured model response.

Review the generated examples:

1. Run: `python -m jobs.evaluation.label_ui --review-examples --labeller <your-name>`
2. For each example, check:
   - Is the score reasonable for the evidence shown?
   - Is the confidence appropriate (low evidence → low confidence)?
   - Is the reasoning coherent and grounded in evidence?
   - Do the cited evidence IDs and rubric anchors support the score?
3. Click **Accept** if correct, **Edit** to adjust score/confidence, **Reject** if unusable.
4. At least 60 generated examples must be checked before finalizing. Reviews of
   earlier synthetic drafts do not count toward the new draft IDs.

## Dataset Finalization

After checking: `python -m jobs.finetune.finalize_dataset`

This validates: at least 300 usable examples, at least 60 checked examples,
similarity-based leakage exclusion, idea-level splits with checked examples only
in the test split, and every evidence ID against the live KB. It writes the
inference prompt plus scored assistant response in chat format. Existing output
files are preserved under `data/finetune/previous/` before replacement.

The Colab/Kaggle training step must use the newly finalized `train.jsonl` and
`val.jsonl`. If the source drafts change, review at least 60 of the new examples,
finalize again, and retrain; do not reuse a model trained from synthetic drafts.
Then run `python -m jobs.finetune.evaluate` on the new checked-only test split;
its results include the prompt version and it rejects test sets from older prompts.
