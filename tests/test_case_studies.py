"""Case studies of the paper (CS1-CS5) and their negative variants (Table 6)."""
from pathlib import Path

import pytest

from metamodel.core.Exceptions import ParseError
from metamodel.io.variants import applyVariantData, loadVariant
from metamodel.io.yamlParser import loadYamlScenario

ROOT = Path(__file__).resolve().parents[1] / "case_studies"
CASES = [f"cs{i}" for i in range(1, 6)]


def _load(case, variant=False):
    scenario = ROOT / case / "scenario.yaml"
    return loadVariant(scenario, ROOT / case / "variant.yaml") if variant else loadYamlScenario(scenario)


def _entity(model, ref):
    return model.get_entity(ref)


def _ids(model, type_name):
    return {e.id for e in model.entities if type(e).__name__ == type_name}


@pytest.mark.parametrize("case", CASES)
def test_every_threat_step_implements_a_ttp(case):
    model = _load(case)
    steps = _ids(model, "ThreatStep")
    implementing = {r.source_entity.id for r in model.relationships if r.label == "implements"}
    assert steps and steps <= implementing


def test_cs1_variant_version_outside_affected_range():
    base, variant = _load("cs1"), _load("cs1", variant=True)
    affected = _entity(base, "jv").affected_versions
    assert _entity(base, "jbi").version in affected
    assert _entity(variant, "jbi").version not in affected


@pytest.mark.parametrize("case", ["cs2", "cs3"])
def test_cs2_cs3_variant_config_vulnerability_absent_and_complete(case):
    assert _ids(_load(case), "ConfigVulnerability")
    variant = _load(case, variant=True)
    assert not _ids(variant, "ConfigVulnerability")
    assert "ConfigVulnerability" in variant.metadata["completeness"]


def test_cs4_variant_inbound_exposure_unknown():
    base, variant = _load("cs4"), _load("cs4", variant=True)
    inbound = lambda m: [c for c in m.entities if type(c).__name__ == "Connection" and c.scope == "inbound"]
    assert inbound(base) and not inbound(variant)
    assert "Connection" not in variant.metadata.get("completeness", [])


def test_motivating_example_variant_b_counters_t1539():
    base, variant = _load("motivating_example"), _load("motivating_example", variant=True)
    counters = lambda m: {(r.source_entity.id, r.target_entity.id) for r in m.relationships if r.label == "counters"}
    assert not counters(base) and counters(variant) == {("sct", "ttp2")}
    assert _entity(variant, "ttp2").external_id == "T1539"


@pytest.mark.parametrize("case", CASES + ["motivating_example"])
def test_instances_are_valid(case):
    for variant in (False, True):
        report = _load(case, variant).validate()
        assert report.is_valid, [str(e) for e in report.errors]


def test_cs5_variant_control_counters_technique_and_protects_node():
    variant = _load("cs5", variant=True)
    rels = {(r.label, r.source_entity.id, r.target_entity.id) for r in variant.relationships}
    assert ("protects", "appctl", "n1") in rels
    assert ("counters", "appctl-type", "t5") in rels
    assert _entity(variant, "t5").external_id == "T1218.011"


def test_variant_rejects_unknown_references():
    data = {"entities": [{"id": "a", "type": "Node", "name": "A"}], "relationships": []}
    for variant in ({"set": {"x": {}}}, {"remove": {"entities": ["x"]}}, {"bogus": 1}):
        with pytest.raises(ParseError):
            applyVariantData(data, variant)


def test_variant_removes_dangling_relationships_and_keeps_input():
    data = {"entities": [{"id": "a", "type": "Node", "name": "A"}, {"id": "b", "type": "NodeType", "name": "B"}],
            "relationships": [{"type": "hasNodeType", "source": "a", "target": "b"}]}
    result = applyVariantData(data, {"name": "v", "remove": {"entities": ["b"]}})
    assert result["relationships"] == [] and result["metadata"]["variant"] == "v"
    assert len(data["relationships"]) == 1
