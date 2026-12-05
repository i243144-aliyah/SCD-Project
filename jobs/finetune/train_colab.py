"""Generate training notebook for Colab/Kaggle (P28).

Usage:
    python -m jobs.finetune.train_colab
"""

from __future__ import annotations

import json
from pathlib import Path

import nbformat
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PATH = REPO_ROOT / "jobs" / "finetune" / "settings.yaml"
NOTEBOOK_PATH = REPO_ROOT / "jobs" / "finetune" / "train_colab.ipynb"


def load_settings() -> dict:
    with SETTINGS_PATH.open() as f:
        return yaml.safe_load(f)


def make_cell(source: str, cell_type: str = "code") -> nbformat.NotebookNode:
    if cell_type == "markdown":
        return nbformat.v4.new_markdown_cell(source)
    return nbformat.v4.new_code_cell(source)


def generate_notebook(settings: dict | None = None) -> nbformat.NotebookNode:
    if settings is None:
        settings = load_settings()

    nb = nbformat.v4.new_notebook()
    nb.metadata["kernelspec"] = {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3",
    }

    model_cfg = settings["model"]
    lora_cfg = settings["lora"]
    train_cfg = settings["training"]
    output_cfg = settings["output"]

    cells = []

    cells.append(make_cell(
        "# Scorer Model Fine-tuning\n"
        f"Base model: `{model_cfg['base']}`\n\n"
        "Upload `train.jsonl` and `val.jsonl` to the runtime before running.",
        "markdown",
    ))

    cells.append(make_cell(
        "# Install dependencies\n"
        "!pip install -q transformers>=4.44 peft>=0.12 trl>=0.9 "
        "datasets accelerate bitsandbytes sentencepiece pyyaml\n"
        "# GGUF export\n"
        "!pip install -q llama-cpp-python"
    ))

    cells.append(make_cell(
        "import json, yaml, os, time\n"
        "from pathlib import Path\n"
        "import torch\n"
        "from transformers import (\n"
        "    AutoModelForCausalLM, AutoTokenizer,\n"
        "    BitsAndBytesConfig, TrainingArguments,\n"
        ")\n"
        "from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training\n"
        "from trl import SFTTrainer\n"
        "from datasets import load_dataset"
    ))

    settings_json = json.dumps(settings, indent=2)
    cells.append(make_cell(
        f"# Settings (from settings.yaml)\n"
        f"settings = json.loads('''{settings_json}''')\n"
        f"MODEL_NAME = settings['model']['base']\n"
        f"OUTPUT_NAME = settings['model']['output_name']\n"
        f"GGUF_QUANT = settings['model']['gguf_quant']"
    ))

    cells.append(make_cell(
        "# Load dataset\n"
        "train_ds = load_dataset('json', data_files='train.jsonl', split='train')\n"
        "val_ds = load_dataset('json', data_files='val.jsonl', split='train')\n"
        "print(f'Train: {len(train_ds)}, Val: {len(val_ds)}')"
    ))

    cells.append(make_cell(
        "# Load model in 4-bit (QLoRA)\n"
        "bnb_config = BitsAndBytesConfig(\n"
        "    load_in_4bit=True,\n"
        "    bnb_4bit_quant_type='nf4',\n"
        "    bnb_4bit_compute_dtype=torch.bfloat16,\n"
        "    bnb_4bit_use_double_quant=True,\n"
        ")\n"
        "\n"
        "tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, trust_remote_code=True)\n"
        "if tokenizer.pad_token is None:\n"
        "    tokenizer.pad_token = tokenizer.eos_token\n"
        "\n"
        "model = AutoModelForCausalLM.from_pretrained(\n"
        "    MODEL_NAME,\n"
        "    quantization_config=bnb_config,\n"
        "    device_map='auto',\n"
        "    trust_remote_code=True,\n"
        ")\n"
        "model = prepare_model_for_kbit_training(model)"
    ))

    target_modules_str = json.dumps(lora_cfg["target_modules"])
    cells.append(make_cell(
        f"# LoRA config\n"
        f"lora_config = LoraConfig(\n"
        f"    r={lora_cfg['rank']},\n"
        f"    lora_alpha={lora_cfg['alpha']},\n"
        f"    lora_dropout={lora_cfg['dropout']},\n"
        f"    target_modules={target_modules_str},\n"
        f"    bias='none',\n"
        f"    task_type='CAUSAL_LM',\n"
        f")\n"
        f"model = get_peft_model(model, lora_config)\n"
        f"model.print_trainable_parameters()"
    ))

    cells.append(make_cell(
        "# Format messages for training\n"
        "def format_chat(example):\n"
        "    messages = example['messages']\n"
        "    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)\n"
        "    return {'text': text}\n"
        "\n"
        "train_formatted = train_ds.map(format_chat)\n"
        "val_formatted = val_ds.map(format_chat)"
    ))

    cells.append(make_cell(
        f"# Training arguments\n"
        f"training_args = TrainingArguments(\n"
        f"    output_dir='./results',\n"
        f"    num_train_epochs={train_cfg['epochs']},\n"
        f"    per_device_train_batch_size={train_cfg['per_device_batch_size']},\n"
        f"    per_device_eval_batch_size={train_cfg['per_device_batch_size']},\n"
        f"    gradient_accumulation_steps={train_cfg['gradient_accumulation_steps']},\n"
        f"    learning_rate={train_cfg['learning_rate']},\n"
        f"    lr_scheduler_type='{train_cfg['lr_scheduler_type']}',\n"
        f"    warmup_ratio={train_cfg['warmup_ratio']},\n"
        f"    weight_decay={train_cfg['weight_decay']},\n"
        f"    bf16={str(train_cfg['bf16']).lower()},\n"
        f"    eval_strategy='epoch',\n"
        f"    save_strategy='epoch',\n"
        f"    logging_steps=10,\n"
        f"    report_to='none',\n"
        f"    max_grad_norm=1.0,\n"
        f")\n"
        f"\n"
        f"trainer = SFTTrainer(\n"
        f"    model=model,\n"
        f"    args=training_args,\n"
        f"    train_dataset=train_formatted,\n"
        f"    eval_dataset=val_formatted,\n"
        f"    max_seq_length={train_cfg['max_seq_length']},\n"
        f")\n"
        f"\n"
        f"start_time = time.time()\n"
        f"result = trainer.train()\n"
        f"elapsed = time.time() - start_time\n"
        f"print(f'Training took {{elapsed/60:.1f}} minutes')"
    ))

    cells.append(make_cell(
        "# Save training log\n"
        "log = {\n"
        "    'model': MODEL_NAME,\n"
        "    'train_samples': len(train_ds),\n"
        "    'val_samples': len(val_ds),\n"
        "    'epochs': training_args.num_train_epochs,\n"
        "    'train_loss': result.training_loss,\n"
        "    'train_runtime_seconds': elapsed,\n"
        "    'metrics': {k: v for k, v in result.metrics.items()},\n"
        "}\n"
        "\n"
        "# Evaluate on val\n"
        "eval_result = trainer.evaluate()\n"
        "log['eval_loss'] = eval_result.get('eval_loss')\n"
        "log['eval_metrics'] = eval_result\n"
        "\n"
        f"with open('{output_cfg['training_log']}', 'w') as f:\n"
        "    json.dump(log, f, indent=2)\n"
        "print(json.dumps(log, indent=2))"
    ))

    cells.append(make_cell(
        "# Merge adapter and save full model\n"
        "from peft import PeftModel\n"
        "import gc\n"
        "\n"
        "# Save adapter first\n"
        "trainer.save_model('./adapter')\n"
        "\n"
        "# Reload base model in fp16 for merging\n"
        "del model, trainer\n"
        "gc.collect()\n"
        "torch.cuda.empty_cache()\n"
        "\n"
        "base_model = AutoModelForCausalLM.from_pretrained(\n"
        "    MODEL_NAME,\n"
        "    torch_dtype=torch.float16,\n"
        "    device_map='auto',\n"
        "    trust_remote_code=True,\n"
        ")\n"
        "merged = PeftModel.from_pretrained(base_model, './adapter')\n"
        "merged = merged.merge_and_unload()\n"
        "merged.save_pretrained('./merged')\n"
        "tokenizer.save_pretrained('./merged')\n"
        "print('Merged model saved to ./merged')"
    ))

    gguf_filename = output_cfg["gguf_filename"]
    gguf_quant = model_cfg["gguf_quant"]
    gguf_cell = (
        "# Export to GGUF\n"
        "# This uses llama.cpp's convert script\n"
        "import subprocess\n"
        "import shutil\n"
        "\n"
        "# Try using the convert script from llama-cpp-python\n"
        "try:\n"
        "    result = subprocess.run(\n"
        "        ['python', '-m', 'llama_cpp.convert', './merged',\n"
        f"         '--outfile', '{gguf_filename}',\n"
        f"         '--outtype', '{gguf_quant}'],\n"
        "        capture_output=True, text=True, timeout=600\n"
        "    )\n"
        "    if result.returncode != 0:\n"
        "        print('Convert failed, trying alternative...')\n"
        "        print(result.stderr)\n"
        "        # Alternative: clone llama.cpp and use its convert script\n"
        "        !git clone --depth 1 https://github.com/ggerganov/llama.cpp /tmp/llama_cpp\n"
        "        !pip install -q -r /tmp/llama_cpp/requirements.txt\n"
        "        !python /tmp/llama_cpp/convert_hf_to_gguf.py ./merged --outfile merged.gguf --outtype f16\n"
        f"        !/tmp/llama_cpp/build/bin/llama-quantize merged.gguf {gguf_filename} {gguf_quant}\n"
        "except Exception as e:\n"
        "    print(f'GGUF export error: {e}')\n"
        "    print('You may need to export manually.')\n"
        "\n"
        f"if Path('{gguf_filename}').exists():\n"
        f"    size_mb = Path('{gguf_filename}').stat().st_size / 1024 / 1024\n"
        f"    print(f'GGUF exported: {gguf_filename} ({{size_mb:.0f}} MB)')\n"
        "else:\n"
        "    print('GGUF file not found — check errors above')"
    )
    cells.append(make_cell(gguf_cell))

    training_log = output_cfg["training_log"]
    cells.append(make_cell(
        f"# Package for download\n"
        f"import shutil\n"
        f"output_files = ['{gguf_filename}', '{training_log}', 'settings.yaml']\n"
        f"os.makedirs('output', exist_ok=True)\n"
        f"for f in output_files:\n"
        f"    if Path(f).exists():\n"
        f"        shutil.copy(f, 'output/')\n"
        f"shutil.make_archive('scorer-output', 'zip', 'output')\n"
        f"print('Download scorer-output.zip')\n"
        f"\n"
        f"# In Colab, trigger download\n"
        f"try:\n"
        f"    from google.colab import files\n"
        f"    files.download('scorer-output.zip')\n"
        f"except ImportError:\n"
        f"    print('Not in Colab — download scorer-output.zip manually')"
    ))

    nb.cells = cells
    return nb


def main() -> None:
    settings = load_settings()
    nb = generate_notebook(settings)
    nbformat.validate(nb)

    NOTEBOOK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with NOTEBOOK_PATH.open("w") as f:
        nbformat.write(nb, f)

    print(f"Notebook written -> {NOTEBOOK_PATH}")
    print(f"Cells: {len(nb.cells)}")


if __name__ == "__main__":
    main()
