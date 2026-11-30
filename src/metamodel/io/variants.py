"""Scenario variants: a patch applied to the data of a base scenario.

A variant changes a few facts of a scenario (e.g. the negative variants of the
paper, which differ from the original instance by a single fact). Variant file:

.. code-block:: yaml

    name: CS1 negative variant
    description: The JBoss instance is updated to a version outside the affected range.
    metadata: {completeness: [Node, ApplicationInstance]}   # replaces these metadata keys
    set:                                                      # attribute values of entities
      jbi: {version: "7.1.1"}
    remove:
      entities: [cv]                 # also removes their relationships
      relationships: [r-n1-isDestination-conn]
    add:
      entities: [{id: ac, type: SecurityControl, name: Application control}]
      relationships: [{type: protects, source: ac, target: n1}]

Operations are applied in the order metadata, remove, set, add.
"""
from __future__ import annotations

import copy
from pathlib import Path

from metamodel.core.Exceptions import ParseError
from metamodel.io.serialization import data_to_model

VARIANT_KEYS = {"name", "description", "metadata", "set", "remove", "add"}


def applyVariantData(data: dict, variant: dict) -> dict:
    """Return a copy of scenario data with the variant applied."""
    unknown = set(variant) - VARIANT_KEYS
    if unknown:
        raise ParseError(f"variant: unknown key(s) {', '.join(sorted(unknown))}.")
    result = copy.deepcopy(data)
    entities = result.setdefault("entities", [])
    relationships = result.setdefault("relationships", [])
    ids = {e.get("id") for e in entities}

    metadata = dict(result.get("metadata") or {})
    metadata.update(variant.get("metadata") or {})
    if variant.get("name"):
        metadata["variant"] = variant["name"]
    result["metadata"] = metadata

    remove = variant.get("remove") or {}
    removed_entities = set(remove.get("entities") or [])
    removed_relationships = set(remove.get("relationships") or [])
    for ref in removed_entities - ids:
        raise ParseError(f"variant: cannot remove unknown entity {ref!r}.")
    rel_ids = {r.get("id") for r in relationships}
    for ref in removed_relationships - rel_ids:
        raise ParseError(f"variant: cannot remove unknown relationship {ref!r}.")
    result["entities"] = [e for e in entities if e.get("id") not in removed_entities]
    result["relationships"] = [
        r for r in relationships
        if r.get("id") not in removed_relationships
        and r.get("source") not in removed_entities
        and r.get("target") not in removed_entities
    ]

    by_id = {e.get("id"): e for e in result["entities"]}
    for ref, values in (variant.get("set") or {}).items():
        if ref not in by_id:
            raise ParseError(f"variant: cannot set attributes of unknown entity {ref!r}.")
        by_id[ref].update(values)

    add = variant.get("add") or {}
    result["entities"].extend(copy.deepcopy(add.get("entities") or []))
    result["relationships"].extend(copy.deepcopy(add.get("relationships") or []))
    return result


def _load_data(path: str | Path) -> dict:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        from metamodel.io.yamlParser import _yaml
        return _yaml().safe_load(text)
    import json
    return json.loads(text)


def loadVariant(scenario: str | Path, variant: str | Path, *, strict: bool = True):
    """Load a scenario file (JSON or YAML) with a variant file applied."""
    data = applyVariantData(_load_data(scenario), _load_data(variant))
    return data_to_model(data, strict=strict).model
