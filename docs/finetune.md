# Fine-tuning Dataset: Labelling and Checking Rules

## Overview

The fine-tuning dataset trains a 1.5B scorer model to score ideas on six dimensions
(demand_pain, competition, differentiation, feasibility, risk, learning).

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

The draft dataset is generated synthetically. Each team member reviews examples:

1. Run: `python -m jobs.evaluation.label_ui --review-examples --labeller <your-name>`
2. For each example, check:
   - Is the score reasonable for the evidence shown?
   - Is the confidence appropriate (low evidence → low confidence)?
   - Is the reasoning coherent and grounded in evidence?
3. Click **Accept** if correct, **Edit** to adjust score/confidence, **Reject** if unusable
4. Minimum 60 checked examples required before finalizing

## Dataset Finalization

After checking: `python -m jobs.finetune.finalize_dataset`

This validates: >= 300 usable, >= 60 checked, idea-level 70/15/15 split,
no leakage with evaluation set, valid JSON, correct chat format.
