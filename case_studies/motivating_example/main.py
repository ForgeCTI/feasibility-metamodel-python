"""Motivating example of the paper: variants A and B, validation, and export to every format."""

from pathlib import Path

from metamodel.io import loadModel, saveModel
from metamodel.io.variants import loadVariant

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"


def main() -> None:
    model_a = loadModel(BASE_DIR / "scenario.yaml")
    model_b = loadVariant(BASE_DIR / "scenario.yaml", BASE_DIR / "variant.yaml")
    for name, model in (("A", model_a), ("B", model_b)):
        print(f"Variant {name}: {len(model.entities)} entities, {len(model.relationships)} relationships, "
              f"valid: {model.validate().is_valid}")

    OUTPUT_DIR.mkdir(exist_ok=True)
    for name in ("variant_b.json", "variant_b.yaml", "variant_b.graphml", "variant_b.cypher", "variant_b_csv"):
        saveModel(model_b, OUTPUT_DIR / name, "csv" if name.endswith("_csv") else None)
        print("wrote", OUTPUT_DIR / name)


if __name__ == "__main__":
    main()
