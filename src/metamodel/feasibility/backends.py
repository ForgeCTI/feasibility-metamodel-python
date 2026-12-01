"""Graph databases on which feasibility is evaluated: Neo4j, or FalkorDB Lite (embedded, no server)."""
from __future__ import annotations

from contextlib import contextmanager

from metamodel.adapters.neo4jAdapter import toCypherStatements
from metamodel.feasibility.evaluator import CypherRunner


class FalkorRunner:
    """Run Cypher on a FalkorDB graph (``graph.query``), returning a list of dicts."""

    def __init__(self, graph):
        self.graph = graph

    def run(self, query: str, params: dict | None = None) -> list[dict]:
        result = self.graph.query(query, params or {})
        columns = [h[1] if isinstance(h, (list, tuple)) else h for h in result.header]
        return [dict(zip(columns, row)) for row in result.result_set]


@contextmanager
def neo4jRunner(uri: str, user: str, password: str, database: str | None = None):
    """Runner on a Neo4j database (requires the ``neo4j`` driver)."""
    try:
        from neo4j import GraphDatabase
    except ImportError as exc:
        raise ImportError("neo4j is required. Install with: pip install cti-feasibility-metamodel[neo4j]") from exc
    driver = GraphDatabase.driver(uri, auth=(user, password))
    try:
        with driver.session(database=database) as session:
            yield CypherRunner(session)
    finally:
        driver.close()


@contextmanager
def falkordbRunner(path: str, graph: str = "cti"):
    """Runner on an embedded FalkorDB Lite database file (requires ``falkordblite``)."""
    try:
        from redislite.falkordb_client import FalkorDB
    except ImportError as exc:
        raise ImportError("falkordblite is required. Install with: pip install falkordblite") from exc
    db = FalkorDB(path)
    try:
        yield FalkorRunner(db.select_graph(graph))
    finally:
        if hasattr(db, "close"):
            db.close()


def loadModel(runner, model, *, clear: bool = True) -> dict:
    """Write a model with the layout of the Neo4j adapter through a runner (Neo4j or FalkorDB)."""
    statements = toCypherStatements(model, clear=clear)
    for query, params in statements:
        if query.startswith("CREATE CONSTRAINT") and isinstance(runner, FalkorRunner):
            # FalkorDB has its own syntax; ids are unique by construction, but MERGE needs an index
            try:
                runner.run("CREATE INDEX FOR (n:Entity) ON (n.id)")
            except Exception:  # the index already exists
                pass
            continue
        runner.run(query, params)
    return {"nodes": len(model.entities), "relationships": len(model.relationships)}


def withoutInferred(model, patterns) -> list:
    """Remove the edges that the evaluation infers (from a step to local entities) and return them.

    Instances drawn after the evaluation contain these edges; the evaluation recomputes them.
    """
    inferred = {(step, label) for step, p in patterns.items() for label, a, _ in p.inferred if a == "s"}
    removed = [r for r in model.relationships if (r.source_entity.id, r.get_label()) in inferred]
    for rel in removed:
        model.remove(rel)
    return removed