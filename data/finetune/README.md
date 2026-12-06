# Fine-tuning Dataset

## Counts
- Train: 658
- Val: 134
- Test: 144
- Total: 936

## By dimension
- demand_pain: 161
- competition: 154
- differentiation: 153
- feasibility: 156
- risk: 156
- learning: 156

## By score level
- 0.5: 35
- 1.0: 104
- 1.5: 104
- 2.0: 104
- 2.5: 115
- 3.0: 68
- 3.5: 73
- 4.0: 137
- 4.5: 72
- 5.0: 124

## How it was built
1. Pseudo-ideas generated from templates (build_dataset.py)
2. Draft labels from synthetic scoring with augmentations
3. Human review via label_ui.py --review-examples
4. Split by idea (70/15/15) with test from checked examples only
5. Leakage guard against evaluation set fingerprints
