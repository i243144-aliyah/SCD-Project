# Training the Scorer Model

## Prerequisites

- `data/finetune/train.jsonl` and `data/finetune/val.jsonl` (from `finalize_dataset.py`)
- Google account (Colab) or Kaggle account
- ~30 minutes on a free T4 GPU

## Option A: Google Colab (Recommended)

1. Open [Google Colab](https://colab.research.google.com/)
2. Upload `jobs/finetune/train_colab.ipynb`
3. Set runtime type: **GPU** (T4 is sufficient)
4. Upload `data/finetune/train.jsonl` and `data/finetune/val.jsonl` to the Colab file browser
5. Run all cells (Runtime → Run all)
6. Wait ~25-30 minutes for training to complete
7. Download `scorer-output.zip` when prompted
8. Extract and place `scorer-lora-v1.gguf` into `models/` in the project

## Option B: Kaggle

1. Create a new Kaggle notebook
2. Add a GPU accelerator (Settings → Accelerator → GPU T4 x2)
3. Upload `train.jsonl` and `val.jsonl` as dataset files
4. Copy cells from `train_colab.ipynb` into the notebook
5. Update file paths to point to `/kaggle/input/...`
6. Run all cells
7. Download the output zip from the Output tab
8. Extract and place `scorer-lora-v1.gguf` into `models/`

## Expected Output

- `scorer-lora-v1.gguf` (~1.0-1.2 GB): quantized fine-tuned model
- `training_log.json`: training metrics and loss curves
- `settings.yaml`: copy of training configuration

## Common Errors

| Error | Fix |
|-------|-----|
| `OutOfMemoryError` | Reduce `per_device_batch_size` to 2 in settings.yaml |
| `CUDA not available` | Ensure GPU runtime is selected |
| `Module not found: trl` | Re-run the first cell (pip install) |
| GGUF export fails | Use the alternative llama.cpp method (cell handles this automatically) |
| `tokenizer.pad_token is None` | Already handled in the notebook |

## After Training

1. Place the GGUF file: `cp scorer-lora-v1.gguf models/`
2. Run evaluation: `python -m jobs.finetune.evaluate`
3. Check results in `eval/results/finetune-compare.json`
