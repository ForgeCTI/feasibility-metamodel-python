## Feasibility evaluation

Besides validating instances, the package evaluates the feasibility of the threat steps of an instance,
following Section 3.7 of the paper. The precondition of each step is a typed graph pattern over the
metamodel; `metamodel.feasibility` translates it into Cypher queries run on Neo4j:

1. the match of the pattern in the instance graph G;
2. the negative patterns on the entities of each match (a security control whose type counters the TTP
   protects one of them);
3. when no unblocked match exists, the match of the pattern relaxed to an extension G+ of G with facts
   whose types are not declared complete, which also yields the facts to be collected.

A step is *feasible*, *undetermined*, or *not feasible*; outcomes are combined along `followedBy` in
three-valued (Kleene) logic, and the edges inferred from the matches of feasible steps can be written
back to the graph.

The preconditions of every threat step of the paper's case studies are in
`case_studies/<case>/feasibility.yaml`. The scripts below load a case study, optionally with its negative
variant, evaluate it, and compare each outcome with the one reported in the paper:

```bash
pip install -e ".[yaml,neo4j]"
export NEO4J_URI=bolt://localhost:7687 NEO4J_USER=neo4j NEO4J_PASSWORD=<password>

python case_studies/check_feasibility.py cs1 --load                  # original instance
python case_studies/check_feasibility.py cs1 --variant --load        # negative variant
python case_studies/check_feasibility.py cs5 --variant --load --show-queries --write
```

Without a Neo4j server, the same queries run on the embedded FalkorDB Lite (Linux and macOS):

```bash
pip install -e ".[yaml,falkordb]"
python case_studies/check_feasibility.py all --load --backend falkordb
python case_studies/check_feasibility.py all --variant --load --backend falkordb
```

The evaluator reproduces every outcome reported in the paper (Table 6) and in the supplementary
material (Section S4), for the motivating example and CS1–CS5, in both the original instances and the
variants; `tests/test_feasibility.py` checks them. See [Feasibility](docs/feasibility.md) for the
semantics, the pattern format, and the Python API.