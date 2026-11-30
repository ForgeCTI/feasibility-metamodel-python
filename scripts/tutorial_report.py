"""Regenerate the statistics of tutorials/README.md.

Counts, type coverage, coverage matrix, and validation results are computed from the
tutorials (both implementation.py and scenario.yaml) and written between the
``<!-- report:... -->`` markers of the README.

Run from the repository root:
    python scripts/tutorial_report.py [--check]
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from metamodel.core.Registry import Registry  # noqa: E402
from metamodel.io import loadModel  # noqa: E402

CASES_DIR = ROOT / "tutorials"
README = CASES_DIR / "README.md"
DOMAINS = (("organization", "Organization"), ("infrastructure", "Infrastructure"), ("cyberThreat", "CyberThreat"))


def build_python_model(case_dir: Path):
    spec = importlib.util.spec_from_file_location(f"case_{case_dir.name}", case_dir / "implementation.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_model()


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({100 * a / b:.1f}%)"


def tick(flag: bool) -> str:
    return "✓" if flag else "—"


def generate() -> dict[str, str]:
    registry = Registry.load_default()
    cases = sorted(p for p in CASES_DIR.iterdir() if p.is_dir() and (p / "scenario.yaml").exists())
    yaml_models = {c.name: loadModel(c / "scenario.yaml") for c in cases}
    py_models = {c.name: build_python_model(c) for c in cases}
    labels = [c.name[:2] for c in cases]
    ent_types = {n: {e.type for e in m.entities} for n, m in yaml_models.items()}
    rel_types = {n: {r.type for r in m.relationships} for n, m in yaml_models.items()}
    ents_by_domain = {d: sorted(c.__name__ for c in registry.get_entity_classes() if c.__module__.split(".")[1] == d) for d, _ in DOMAINS}
    rels_by_domain = {d: sorted(c.__name__ for c in registry.get_relationship_classes() if c.__module__.split(".")[1] == d) for d, _ in DOMAINS}
    all_ents = [t for d, _ in DOMAINS for t in ents_by_domain[d]]
    all_rels = [t for d, _ in DOMAINS for t in rels_by_domain[d]]
    used_e = set().union(*ent_types.values())
    used_r = set().union(*rel_types.values())

    out = {}
    lines = ["| Tutorial | Entities | Relationships |", "|---|---:|---:|"]
    for c in cases:
        m = yaml_models[c.name]
        lines.append(f"| [{c.name}](./{c.name}/) | {len(m.entities)} | {len(m.relationships)} |")
    lines.append(f"| **Total** | **{sum(len(m.entities) for m in yaml_models.values())}** | "
                 f"**{sum(len(m.relationships) for m in yaml_models.values())}** |")
    out["counts"] = "\n".join(lines)

    lines = ["| Submodel | Entity types covered | Relationship types covered |", "|---|---:|---:|"]
    for d, title in DOMAINS:
        lines.append(f"| {title} | {pct(len(used_e & set(ents_by_domain[d])), len(ents_by_domain[d]))} | "
                     f"{pct(len(used_r & set(rels_by_domain[d])), len(rels_by_domain[d]))} |")
    lines.append(f"| **Total** | **{pct(len(used_e & set(all_ents)), len(all_ents))}** | "
                 f"**{pct(len(used_r & set(all_rels)), len(all_rels))}** |")
    missing_e = sorted(set(all_ents) - used_e)
    missing_r = sorted(set(all_rels) - used_r)
    if missing_e or missing_r:
        lines += ["", "Types not used by any tutorial: "
                  + ", ".join(f"`{t}`" for t in missing_e + missing_r) + "."]
    out["coverage"] = "\n".join(lines)

    blocks = []
    for kind, by_domain, used in (("entity", ents_by_domain, ent_types), ("relationship", rels_by_domain, rel_types)):
        for d, title in DOMAINS:
            types = by_domain[d]
            rows = [f"<details>\n<summary>{title} — {kind} types ({len(types)})</summary>\n",
                    "| Type | " + " | ".join(f"CS{l}" for l in labels) + " |",
                    "|---|" + ":---:|" * len(labels)]
            for t in types:
                rows.append(f"| `{t}` | " + " | ".join(tick(t in used[c.name]) for c in cases) + " |")
            rows.append("\n</details>")
            blocks.append("\n".join(rows))
    out["matrix"] = "\n\n".join(blocks)

    lines = ["| Tutorial | Python model valid | YAML model valid | Errors (Python / YAML) | Warnings (Python / YAML) |",
             "|---|:---:|:---:|:---:|:---:|"]
    for c in cases:
        rp, ry = py_models[c.name].validate(), yaml_models[c.name].validate()
        lines.append(f"| {c.name[:2]} | `{rp.is_valid}` | `{ry.is_valid}` | {len(rp.errors)} / {len(ry.errors)} | "
                     f"{len(rp.warnings)} / {len(ry.warnings)} |")
    out["validation"] = "\n".join(lines)
    return out


def apply(text: str, blocks: dict[str, str]) -> str:
    for key, block in blocks.items():
        pattern = re.compile(rf"(<!-- report:{key} -->\n)(?:.*?\n)?(<!-- /report:{key} -->)", re.S)
        if not pattern.search(text):
            raise SystemExit(f"marker report:{key} not found in {README}")
        text = pattern.sub(lambda m: m.group(1) + block + "\n" + m.group(2), text)
    return text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if the README is out of date")
    args = parser.parse_args()
    current = README.read_text(encoding="utf-8")
    updated = apply(current, generate())
    if args.check:
        if updated != current:
            raise SystemExit("tutorials/README.md is out of date: run scripts/tutorial_report.py")
        print("README up to date")
        return
    README.write_text(updated, encoding="utf-8")
    print(f"updated {README.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
