# CTI Feasibility Metamodel

A Python package for modelling the interactions among organization, infrastructure, and cyber-threat
knowledge, and for evaluating whether the threat steps reported by CTI are feasible in an organization's
infrastructure.

The package implements the metamodel of the paper *A CTI Metamodel for Intelligence-driven and
Infrastructure-aware Feasibility Evaluation*: 43 entity types and 65 relationship types across three
sub-metamodels (`organization`, `infrastructure`, and `cyberThreat`). It provides:

- **model construction and validation**: one class for each entity and relationship, with cardinality checks;
- **import and export**: JSON, YAML, CSV, NetworkX, GraphML, and Neo4j;
- **feasibility evaluation**: the preconditions of threat steps, written as typed graph patterns, are translated
  into Cypher queries and evaluated on Neo4j or on the embedded FalkorDB Lite (Section 3.7 of the paper);
- **the case studies of the paper**: the motivating example and CS1–CS5, with their negative variants and
  preconditions, and a script that regenerates every outcome reported in the paper.

The package follows these conventions:

- one file for each entity;
- one file for each relationship;
- entity file names and class names match the exact metamodel entity names;
- relationship names are concise lower-camel-case names;
- entity identifiers are internal and automatically generated;
- relationships do not carry traceability metadata;
- optional taxonomies can be used for controlled vocabularies such as attack tools, TTPs, sectors, platforms, and vulnerability classes.

## Installation

```bash
pip install cti-feasibility-metamodel
```

For optional integrations:

```bash
pip install cti-feasibility-metamodel[yaml]       # YAML scenarios, preconditions, and variants
pip install cti-feasibility-metamodel[networkx]   # NetworkX and GraphML export
pip install cti-feasibility-metamodel[neo4j]      # Neo4j export and feasibility evaluation
pip install cti-feasibility-metamodel[falkordb]   # embedded FalkorDB Lite (Linux and macOS)
```

To run the case studies and the tests, clone the repository and install it in editable mode:

```bash
pip install -e ".[all]"
```

## Minimal example

```python
from metamodel.core.Model import Model
from metamodel.organization.entities.Organization import Organization
from metamodel.organization.entities.Sector import Sector
from metamodel.organization.rels.operatesIn import operatesIn

model = Model()
org = model.add(Organization(name="ExampleBank"))
sector = model.add(Sector(name="Finance"))
model.add(operatesIn(org, sector))

report = model.validate()
print(report.is_valid)
```

## Feasibility evaluation

The precondition of a TTP is a typed graph pattern over the metamodel types, with attribute constraints,
dependencies on preceding threat steps, and negative patterns (a security control whose type `counters` the
TTP protects an entity of the match). Given the set of entity types, relationship types, and attributes
that the organization declares complete, each step is:

- **feasible** if the pattern has a match in the instance graph *G* that satisfies its dependencies and that no
  security control blocks;
- **undetermined** if no such match exists in *G*, but one exists in an extension *G<sup>+</sup>* of *G* with facts
  that are not declared complete; the facts that *G<sup>+</sup>* adds are reported as facts to collect;
- **not feasible** otherwise.

Steps are evaluated in a topological order of `followedBy`, and outcomes are combined in three-valued (Kleene)
logic. Every decision comes with its rationale: the matched entities, the controls that block a match, or the
missing facts. The edges inferred from the matches of feasible steps (e.g. `targetsResource`) and the outcome
of each step can be written back to the graph.

```python
from metamodel.feasibility import evaluateFeasibility, loadPatterns
from metamodel.feasibility.backends import neo4jRunner, loadModel
from metamodel.io import loadModel as readModel

model = readModel("case_studies/motivating_example/scenario.yaml")
patterns = loadPatterns("case_studies/motivating_example/feasibility.yaml")
with neo4jRunner("bolt://localhost:7687", "neo4j", "<password>") as runner:
    loadModel(runner, model, clear=True)
    for result in evaluateFeasibility(runner, patterns, completeness=["Account", "hasAccount"]):
        print(result.step, result.outcome.label, result.blocked, result.missing)
```

See [Feasibility](docs/feasibility.md) for the full semantics, the pattern format, the Python API, and the
run-times.

## Reproducing the results of the paper

The instances of the paper are in `case_studies/<case>/` (`scenario.yaml`), together with their negative
variant (`variant.yaml`), the preconditions of every threat step and the declared completeness
(`feasibility.yaml`), and the outcomes reported in the paper. `check_feasibility.py` loads a case study,
evaluates it, and compares each outcome with the paper:

```bash
export NEO4J_URI=bolt://localhost:7687 NEO4J_USER=neo4j NEO4J_PASSWORD=<password>

python case_studies/check_feasibility.py cs1 --load                  # original instance
python case_studies/check_feasibility.py cs1 --variant --load        # negative variant
python case_studies/check_feasibility.py cs5 --variant --load --show-queries --write
```

Without a Neo4j server, the same queries run on the embedded FalkorDB Lite (Linux and macOS):

```bash
python case_studies/check_feasibility.py all --load --backend falkordb
python case_studies/check_feasibility.py all --variant --load --backend falkordb
```

The evaluator computes every outcome reported in the paper (Tables 1 and 6) and in the supplementary
material (Section S4, including the effect of the declared completeness in Section S4.7), for the motivating
example and CS1–CS5, in both the original instances and the variants; `tests/test_feasibility.py` checks
them. The run-times of Section 5.2 are measured with `scripts/benchmark_feasibility.py`.

The coded sample of 120 MITRE ATT&CK techniques used for the external grounding (Section 4.4), with the
derived precondition, the coding rule, the constructs used, and the CAPEC mappings of each technique, is
released with the supplementary material of the paper.

## Command line

```bash
metamodel validate case_studies/motivating_example/scenario.yaml
metamodel convert case_studies/motivating_example/scenario.yaml -o scenario.graphml
metamodel schema grantsAccessTo
metamodel neo4j export case_studies/motivating_example/scenario.yaml --password password
```

Scenarios can be stored as JSON, YAML, or CSV and exported to NetworkX, GraphML, and Neo4j (see `docs/`).
The entities, relationships, and multiplicities follow the paper; see `docs/schema.md`.

## Repository layout

| Folder | Content |
|---|---|
| `src/metamodel/` | the package; `feasibility/` holds the evaluator (patterns, Cypher translation, Neo4j and FalkorDB backends) |
| `case_studies/` | the instances of the paper (motivating example, CS1–CS5) with their variants and preconditions, and the scripts to load them and evaluate their feasibility |
| `examples/` | small didactic scripts, one feature each |
| `tutorials/` | five synthetic scenarios that exercise most metamodel types (Python and YAML) |
| `notebooks/` | Jupyter notebooks |
| `scripts/` | maintenance scripts, including the run-time benchmark |
| `tests/` | the test suite (`pytest`) |
| `docs/` | documentation (MkDocs) |