"""Download only the files needed for the pinned public BGE model at image build."""

from pathlib import Path
from shutil import copyfileobj
from urllib.request import urlopen

MODEL = "BAAI/bge-small-en-v1.5"
REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
FILES = (
    "1_Pooling/config.json",
    "config.json",
    "config_sentence_transformers.json",
    "model.safetensors",
    "modules.json",
    "sentence_bert_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
)


if __name__ == "__main__":
    root = Path("/opt/models/bge-small-en-v1.5")
    for filename in FILES:
        path = root / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{filename}"
        with urlopen(url, timeout=45) as source, path.open("wb") as target:
            copyfileobj(source, target)
