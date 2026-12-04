"""Export public shared Pydantic contracts to deterministic JSON Schema files."""

import argparse
import json
from pathlib import Path

from ideacommon import errors, gateway, schemas, scouts, sources, store
from pydantic import BaseModel

DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "schemas"


def export_schemas(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for module in (schemas, errors, store, gateway, sources, scouts):
        for name, model in vars(module).items():
            if (
                isinstance(model, type) and issubclass(model, BaseModel)
                and model.__module__ == module.__name__
            ):
                data = json.dumps(model.model_json_schema(), indent=2, sort_keys=True)
                (output_dir / f"{name}.json").write_text(data + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    export_schemas(parser.parse_args().output_dir)


if __name__ == "__main__":
    main()
