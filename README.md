# CTI Feasibility Metamodel

A Python package for modelling interactions among organization, infrastructure, and cyber-threat concepts.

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
pip install cti-feasibility-metamodel[networkx]
pip install cti-feasibility-metamodel[neo4j]
pip install cti-feasibility-metamodel[yaml]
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
| `src/metamodel/` | the package |
| `examples/` | small didactic scripts, one feature each |
| `tutorials/` | five synthetic scenarios that exercise most metamodel types (Python and YAML) |
| `case_studies/` | the instances of the paper (motivating example, CS1–CS5) with their variants, preconditions, and the Neo4j loading and feasibility scripts |
| `docs/` | documentation (MkDocs) |
