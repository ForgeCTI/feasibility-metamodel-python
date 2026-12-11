# Feasibility

`metamodel.feasibility` evaluates the feasibility of the threat steps of an instance loaded in a graph
database, with Cypher queries, following Section 3.7 of the paper. The instance is loaded with the layout of the
[Neo4j adapter](adapters.md): nodes carry the label `Entity` plus one label per class of their hierarchy, and
relationships have the paper label as type.

## Semantics

The precondition of a TTP *t* is a typed graph pattern *P<sub>t</sub>* with attribute constraints and
dependencies on preceding steps (*D<sub>P</sub>*), plus negative patterns *N<sub>t</sub>*. Given the set *C* of
entity types, relationship labels, and attributes (written `Type.attribute`, e.g.
`ApplicationInstance.version`) declared complete, a step is:

* **feasible** if the pattern has a match in the instance graph *G* that satisfies its dependencies and that no
  negative pattern extends, i.e. no security control whose type counters *t* protects an entity of the match;
  `counters` is an association class with two optional, multi-valued attributes: when it names `procedure`s, the
  control prevents only steps whose `ThreatStep.procedure` is one of them; when it names `required_settings`, it
  prevents them only through controls whose `SecurityControl.settings` include all of them. Missing information never
  makes a control prevent a step (e.g. a step that names no procedure, or a control whose settings are not recorded);
* **undetermined** if no such match exists in *G*, but one exists in an extension *G<sup>+</sup>* of *G* with nodes
  and edges whose types are not in *C*, and with values for the attributes that have no value in *G*, unless the
  attribute is in *C*; values recorded in *G* are never changed. The facts that *G<sup>+</sup>* adds, including the
  attributes without value, are reported as facts to collect;
* **not feasible** otherwise.

Steps are evaluated in a topological order of `followedBy`. All the candidate matches of each step, in *G* and in
*G<sup>+</sup>* (a new node of *G<sup>+</sup>* recorded as `None`), are recorded with their value. For a candidate
match *m*, let *o(m)* be feasible if *m* lies in *G* and undetermined if it lies only in *G<sup>+</sup>*. For each
predecessor *s'* of the dependencies *D<sub>P</sub>*, *m* takes the best value of the candidate matches of *s'* that
agree with *m* on every atom `feasible(s', x)`, and not feasible if there is none; a new node agrees with any
entity, since another extension may map it to that entity. These values are combined into *d(m)* by
`ThreatStep.join` (AND: minimum, OR: maximum). The value of *m* is min(*o(m)*, *d(m)*), and the outcome of the step is
the best value over its candidate matches. Each step has its own extension *G<sup>+</sup>*.

As a result, incomplete knowledge never makes a step that the reported threat can execute *not feasible*,
provided that the facts in *G* are correct and current, the types and attributes in *C* are complete, and the
preconditions and `counters` relations are correct, and the steps of the threat do not modify facts that later
steps use (e.g., a disabled control or a created account): the actual environment is then one of the extensions
*G<sup>+</sup>*, and the execution of each step is one of its candidate matches.

Adversary-side steps, which have no precondition on the defended environment, are assumed feasible.

For each step the evaluator runs several queries: the match of the pattern in *G*, the negative patterns on the
entities of the matches, and, when no unblocked match exists, the match of the pattern relaxed for *G<sup>+</sup>*.
In the relaxation, a variable can be a new node unless it is bound by the step, its type is complete, it is
incident to an edge of a complete type, or it is shared with a feasible predecessor; only edges of complete types
and constraints over existing nodes are enforced. Negative patterns are evaluated on the facts of *G* only.
The matches of feasible steps can be written back as inferred edges (e.g. `targetsResource`), together with the
outcome of each step (property `feasibility` of the `ThreatStep` node).

## Pattern files

```yaml
steps:
  ts2:                                   # id of the ThreatStep entity
    ttp: T1190                           # external id of the TTP (t.id)
    variables: {v: SoftwareVulnerability, y: Application, x: ApplicationInstance, n: Node, p: Port, k: Connection}
    edges:                               # E_P; s is the step, t the TTP
    - [exploits, s, v]
    - [affects, v, y]
    - [instanceOf, x, y]
    - [runsApp, n, x]
    - [uses, x, p]
    - [isDestination, n, k]
    - [hasDestinationPort, k, p]
    constraints: [x.version IN v.affected_versions, "k.scope = 'inbound'"]   # phi_P, in Cypher
    bound: [v]                           # variables bound by the step (the CVE named by the report)
    requires: [[ts1, n]]                 # D_P: feasible(ts1, n)
    negatives: [n, x]                    # N(x)
    inferred: [[targetsResource, s, x]]  # written from each match
```

The implicit part of every pattern, `s:ThreatStep`, `t:TTP`, `implements(s,t)` and `t.id = ttp`, is not written.
Each case study of the paper has its pattern file, `case_studies/<case>/feasibility.yaml`.

## Running the case studies

```bash
pip install -e ".[yaml,neo4j]"
python case_studies/load_neo4j.py cs1 --uri bolt://localhost:7687 --user neo4j --password secret
python case_studies/check_feasibility.py cs1 --password secret --show-queries
python case_studies/check_feasibility.py cs1 --variant --load --password secret --write
```

Without a Neo4j server, the same queries run on the embedded FalkorDB Lite (`pip install -e ".[yaml,falkordb]"`):

```bash
python case_studies/check_feasibility.py all --load --backend falkordb
```

## Python API

```python
from metamodel.feasibility import evaluateFeasibility, loadPatterns
from metamodel.feasibility.backends import loadModel, neo4jRunner, withoutInferred
from metamodel.io import loadModel as loadScenario

model = loadScenario("case_studies/cs4/scenario.yaml")
patterns = loadPatterns("case_studies/cs4/feasibility.yaml")
withoutInferred(model, patterns)          # the evaluation infers these edges again

with neo4jRunner("bolt://localhost:7687", "neo4j", "secret") as runner:
    loadModel(runner, model)
    for result in evaluateFeasibility(runner, patterns, completeness=["Connection"]):
        print(result.step, result.outcome.label, result.missing)
```

## Run-times

`scripts/benchmark_feasibility.py` times the evaluation on synthetic instances that replicate k times the
defended environment of each case study (organization, infrastructure, nodes, users, accounts, local
vulnerabilities, and their relationships), with a single threat:

```bash
python scripts/benchmark_feasibility.py --backend neo4j --password <pw> --sizes 1 10 100 500 -o times.csv
python scripts/benchmark_feasibility.py --backend falkordb --sizes 1 10 100
```

Each step is evaluated with a fixed number of queries (match in *G*, negative patterns, match in *G<sup>+</sup>*,
and, for an undetermined step, the queries that find the facts to collect). All the candidate matches of a step
are recorded, so a permissive pattern, whose variables are linked by few edges, can produce many matches on large
instances.