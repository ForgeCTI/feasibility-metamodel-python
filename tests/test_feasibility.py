"""Feasibility evaluation with Cypher queries (metamodel.feasibility)."""
from pathlib import Path

import pytest

from metamodel.core.Exceptions import ParseError
from metamodel.feasibility import Outcome, evaluateFeasibility, loadPatterns, patterns_from_data
from metamodel.feasibility.cypher import match_query
from metamodel.feasibility.evaluator import _combine, _type_complete
from metamodel.io.variants import loadVariant
from metamodel.io.yamlParser import loadYamlScenario

CASES = Path(__file__).resolve().parents[1] / "case_studies"
NAMES = ["motivating_example", "cs1", "cs2", "cs3", "cs4", "cs5"]

def test_every_case_has_patterns_for_its_steps():
    for name in NAMES:
        patterns = loadPatterns(CASES / name / "feasibility.yaml")
        steps = {e.id for e in loadYamlScenario(CASES / name / "scenario.yaml").entities if e.type == "ThreatStep"}
        assert set(patterns) == steps, name


def test_match_query_is_typed_and_restricted():
    p = loadPatterns(CASES / "cs1" / "feasibility.yaml")["ts3"]
    query = match_query(p, restricted=["n"])
    assert "(s:Entity:ThreatStep {id: $step})-[:implements]->(t:Entity:TTP {external_id: $ttp})" in query
    assert "(n)-[:runsApp]->(x)" in query and "n.id IN $allowed_n" in query
    assert query.endswith("RETURN DISTINCT n.id AS n, x.id AS x")


def test_pattern_errors():
    with pytest.raises(ParseError):
        patterns_from_data({"steps": {"ts1": {"ttp": "T1", "variables": {"n": "Node"}, "edges": [["runsApp", "n", "x"]]}}})
    with pytest.raises(ParseError):
        patterns_from_data({"steps": {"ts1": {"ttp": "T1", "variables": {"v": "SoftwareVulnerability"}, "bound": ["v"]}}})
    with pytest.raises(ParseError):
        patterns_from_data({"steps": {"ts1": {"ttp": "T1", "bogus": 1}}})


def test_completeness_of_types_and_kleene_combination():
    assert _type_complete("ApplicationInstance", {"Code"})
    assert not _type_complete("Code", {"ApplicationInstance"})
    assert _type_complete("Code", {"ApplicationInstance", "OSInstance"})
    u, f, n = Outcome.UNDETERMINED, Outcome.FEASIBLE, Outcome.NOT_FEASIBLE
    assert _combine([f, u], "AND") == u and _combine([n, u], "OR") == u and _combine([], None) == f


@pytest.fixture(scope="module")
def falkordb(tmp_path_factory):
    pytest.importorskip("redislite.falkordb_client")
    from redislite.falkordb_client import FalkorDB
    return FalkorDB(str(tmp_path_factory.mktemp("falkordb") / "db"))


@pytest.mark.parametrize("variant", [False, True])
@pytest.mark.parametrize("name", NAMES)
def test_outcomes_match_the_paper(falkordb, name, variant):
    import yaml

    from metamodel.feasibility.backends import FalkorRunner, loadModel, withoutInferred

    folder = CASES / name
    model = loadVariant(folder / "scenario.yaml", folder / "variant.yaml") if variant else loadYamlScenario(folder / "scenario.yaml")
    patterns = loadPatterns(folder / "feasibility.yaml")
    removed = withoutInferred(model, patterns)
    runner = FalkorRunner(falkordb.select_graph(f"{name}_{variant}"))
    loadModel(runner, model)
    results = evaluateFeasibility(runner, patterns, model.metadata.get("completeness") or [], write=True)
    expected = yaml.safe_load((folder / "feasibility.yaml").read_text())["expected"]["variant" if variant else "scenario"]
    assert {r.step: r.outcome.label for r in results} == expected
    if not variant:
        # the evaluation infers again the edges drawn in the instance figures
        written = runner.run("MATCH (s:ThreatStep)-[r]->(x) WHERE r.inferred = true RETURN s.id AS s, type(r) AS l, x.id AS x")
        assert {(r.source_entity.id, r.get_label(), r.target_entity.id) for r in removed} <= {(w["s"], w["l"], w["x"]) for w in written}


@pytest.mark.parametrize("join, p2_has_node, expected", [
    ("OR", False, "undetermined"),   # paper example: two matches, each only undetermined
    ("AND", False, "undetermined"),  # p2 may run on a new node of G+, which agrees with any node
    ("OR", True, "feasible"),
])
def test_outcome_is_the_best_match_of_min_pattern_and_dependencies(falkordb, join, p2_has_node, expected):
    """o(s) = max over matches m of min(o(m), d(m)) (paper, Section 3.7).

    p1 is feasible on node A; p2 is undetermined on node B (its application instance is unknown).
    s requires an application instance on a node shared with p1 or p2: on A it is only in G+, on B
    it is in G but p2 is undetermined, so no match is better than undetermined.
    """
    from metamodel.feasibility.backends import FalkorRunner

    runner = FalkorRunner(falkordb.select_graph(f"join_{join}_{p2_has_node}"))
    runner.run("MATCH (n) DETACH DELETE n")
    runner.run(
        "CREATE (a:Entity:Node {id: 'A', name: 'A'}), (b:Entity:Node {id: 'B', name: 'B'}),"
        " (x:Entity:ApplicationInstance:Code:Resource {id: 'x', name: 'x'}), (b)-[:runsApp]->(x),"
        " (p1:Entity:ThreatStep {id: 'p1', name: 'p1'}), (p2:Entity:ThreatStep {id: 'p2', name: 'p2'}),"
        " (s:Entity:ThreatStep {id: 's', name: 's', join: $join}),"
        " (p1)-[:followedBy]->(s), (p2)-[:followedBy]->(s),"
        " (p1)-[:implements]->(:Entity:TTP {id: 't1', external_id: 'T1'}),"
        " (p2)-[:implements]->(:Entity:TTP {id: 't2', external_id: 'T2'}),"
        " (s)-[:implements]->(:Entity:TTP {id: 't3', external_id: 'T3'})", {"join": join})
    if p2_has_node:
        runner.run("MATCH (b:Node {id: 'B'}) CREATE (b)-[:runsApp]->(:Entity:ApplicationInstance:Code:Resource {id: 'y', name: 'y', role: 'db'})")
    patterns = patterns_from_data({"steps": {
        "p1": {"ttp": "T1", "variables": {"n": "Node"}, "constraints": ["n.name = 'A'"]},
        "p2": {"ttp": "T2", "variables": {"n": "Node", "y": "ApplicationInstance"},
               "edges": [["runsApp", "n", "y"]], "constraints": ["n.name = 'B'", "y.role = 'db'"]},
        "s": {"ttp": "T3", "variables": {"n": "Node", "x": "ApplicationInstance"},
              "edges": [["runsApp", "n", "x"]], "requires": [["p1", "n"], ["p2", "n"]]},
    }})
    results = {r.step: r for r in evaluateFeasibility(runner, patterns, completeness=[])}
    assert results["p1"].outcome == Outcome.FEASIBLE
    assert results["p2"].outcome == (Outcome.FEASIBLE if p2_has_node else Outcome.UNDETERMINED)
    assert results["s"].outcome.label == expected


@pytest.mark.parametrize("completeness, expected", [
    (["ApplicationInstance"], "undetermined"),                                  # G+ may assign the version
    (["ApplicationInstance", "ApplicationInstance.version"], "not feasible"),   # versions fully inventoried
])
def test_unknown_attribute_value(falkordb, completeness, expected):
    """An attribute without value in G may take any value in G+, unless it is declared complete."""
    import yaml

    from metamodel.feasibility.backends import FalkorRunner, loadModel, withoutInferred
    from metamodel.io.serialization import data_to_model
    from metamodel.io.variants import applyVariantData

    data = yaml.safe_load((CASES / "cs1" / "scenario.yaml").read_text())
    data = applyVariantData(data, {"set": {"jbi": {"version": None}}})
    model = data_to_model(data).model
    patterns = loadPatterns(CASES / "cs1" / "feasibility.yaml")
    withoutInferred(model, patterns)
    runner = FalkorRunner(falkordb.select_graph(f"unknown_{len(completeness)}"))
    loadModel(runner, model)
    results = {r.step: r for r in evaluateFeasibility(runner, patterns, completeness)}
    assert results["ts2"].outcome.label == expected
    if expected == "undetermined":
        assert results["ts2"].missing == ["x.version"]
        assert results["ts2"].matches[0]["x"] == "jbi"


def test_cs5_variant_needs_a_complete_node_inventory(falkordb):
    """Without Node in C, TS4 may give a foothold on an unrecorded node with no application control,
    so TS5 is undetermined; the paper's variant declares the node inventory complete."""
    from metamodel.feasibility.backends import FalkorRunner, loadModel, withoutInferred

    folder = CASES / "cs5"
    model = loadVariant(folder / "scenario.yaml", folder / "variant.yaml")
    patterns = loadPatterns(folder / "feasibility.yaml")
    withoutInferred(model, patterns)
    runner = FalkorRunner(falkordb.select_graph("cs5_no_node_inventory"))
    loadModel(runner, model)
    results = {r.step: r for r in evaluateFeasibility(runner, patterns, completeness=[])}
    assert results["ts4"].outcome == Outcome.FEASIBLE
    assert results["ts5"].outcome == Outcome.UNDETERMINED
    assert results["ts7"].outcome == Outcome.UNDETERMINED

def _evaluate_variant(falkordb, name, graph, change):
    from metamodel.feasibility.backends import FalkorRunner, loadModel, withoutInferred

    folder = CASES / name
    model = loadVariant(folder / "scenario.yaml", folder / "variant.yaml")
    patterns = loadPatterns(folder / "feasibility.yaml")
    withoutInferred(model, patterns)
    change({e.id: e for e in model.entities})
    runner = FalkorRunner(falkordb.select_graph(graph))
    loadModel(runner, model)
    completeness = model.metadata.get("completeness") or []
    return {r.step: r.outcome for r in evaluateFeasibility(runner, patterns, completeness)}


@pytest.mark.parametrize("procedure, expected", [
    ("adversary-in-the-middle", Outcome.NOT_FEASIBLE),   # the procedure countered by phishing-resistant MFA
    ("browser-cookie-theft", Outcome.FEASIBLE),         # another procedure of T1539, e.g. an infostealer
    (None, Outcome.FEASIBLE),                           # unknown procedure: the control does not prevent the step
])
def test_counters_restricted_to_procedures(falkordb, procedure, expected):
    def change(entities):
        entities["ts2"].procedure = procedure
    outcomes = _evaluate_variant(falkordb, "motivating_example", f"me_procedure_{procedure}", change)
    assert outcomes["ts2"] == expected


@pytest.mark.parametrize("settings, expected", [
    (["block-mounted-image-execution"], Outcome.NOT_FEASIBLE),
    (["block-mounted-image-execution", "audit-scripts"], Outcome.NOT_FEASIBLE),
    (["audit-scripts"], Outcome.FEASIBLE),   # a control of the same type with other settings
    (None, Outcome.FEASIBLE),                # settings not recorded: the control does not prevent the step
])
def test_counters_with_required_settings(falkordb, settings, expected):
    def change(entities):
        entities["appctl"].settings = settings
    outcomes = _evaluate_variant(falkordb, "cs5", f"cs5_settings_{len(settings or [])}_{(settings or ['none'])[-1]}", change)
    assert outcomes["ts5"] == expected
