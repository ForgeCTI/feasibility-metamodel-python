"""Cypher queries of a pattern, for the graph layout of the Neo4j adapter.

Nodes carry the label ``Entity`` plus one label per class of their hierarchy and the
property ``id``; relationships have the paper label as type. For each step, the evaluator
runs three kinds of query: the match of the pattern in G, the match of its relaxation
for an extension G+ (undetermined outcome), and the negative patterns.
"""
from __future__ import annotations

import re

from metamodel.adapters.neo4jAdapter import ENTITY_LABEL
from metamodel.feasibility.patterns import Pattern

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _ident(name: str) -> str:
    return name if _IDENT.match(name) else "`" + name.replace("`", "``") + "`"


UNKNOWN_PREFIX = "unknown__"


def unknown_column(variable: str, attribute: str) -> str:
    return f"{UNKNOWN_PREFIX}{variable}__{attribute}"


def restriction_param(variable: str) -> str:
    return f"allowed_{variable}"


def match_query(pattern: Pattern, *, existing=None, edges=None, constraints=None, restricted=(), unknown=()) -> str:
    """MATCH query returning one row per match of (a part of) the pattern.

    ``existing``: variables matched to nodes of G (default: all); ``edges`` and ``constraints``:
    subsets of E_P and phi_P to enforce (default: all); ``restricted``: variables whose node id
    must belong to the list parameter ``allowed_<variable>`` (dependencies D_P); ``unknown``:
    attributes ``(variable, attribute)`` for which the query also returns whether they have no value.
    """
    existing = list(pattern.variables) if existing is None else list(existing)
    edges = pattern.edges if edges is None else edges
    constraints = pattern.constraints if constraints is None else constraints
    parts = [f"(s:{ENTITY_LABEL}:ThreatStep {{id: $step}})-[:implements]->(t:{ENTITY_LABEL}:TTP {{external_id: $ttp}})"]
    parts += [f"({v}:{ENTITY_LABEL}:{_ident(pattern.variables[v])})" for v in existing]
    parts += [f"({a})-[:{_ident(label)}]->({b})" for label, a, b in edges]
    lines = ["MATCH " + ",\n      ".join(parts)]
    where = [f"({c})" for c in constraints] + [f"{v}.id IN ${restriction_param(v)}" for v in restricted if v in existing]
    if where:
        lines.append("WHERE " + "\n  AND ".join(where))
    returned = [f"{v}.id AS {v}" for v in existing] or ["s.id AS s"]
    returned += [f"{v}.{_ident(a)} IS NULL AS {unknown_column(v, a)}" for v, a in unknown if v in existing]
    lines.append("RETURN DISTINCT " + ", ".join(returned))
    return "\n".join(lines)


NEGATIVE_QUERY = (
    f"MATCH (s:{ENTITY_LABEL}:ThreatStep {{id: $step}}),\n"
    f"      (c:{ENTITY_LABEL}:SecurityControl)-[:instanceOf]->(k:{ENTITY_LABEL}:SecurityControlType)"
    f"-[r:counters]->(:{ENTITY_LABEL}:TTP {{external_id: $ttp}}),\n"
    f"      (c)-[:protects]->(x:{ENTITY_LABEL})\n"
    "WHERE x.id IN $ids\n"
    "  AND (r.procedure IS NULL OR (s.procedure IS NOT NULL AND s.procedure IN r.procedure))\n"
    "  AND (r.required_settings IS NULL OR (c.settings IS NOT NULL\n"
    "       AND all(v IN r.required_settings WHERE v IN c.settings)))\n"
    "RETURN DISTINCT x.id AS protected, c.id AS control, k.id AS control_type"
)
"""Negative pattern N(x) = {c:SecurityControl, k:SecurityControlType | instanceOf(c,k), counters(k,t),
protects(c,x)}, evaluated at once for every candidate entity x (parameter ``ids``). When the
``counters`` link names procedures or required settings, the control prevents the step only if the
step names one of these procedures and the control records all these settings; missing information
never makes a control prevent a step."""

STEPS_QUERY = (
    f"MATCH (s:{ENTITY_LABEL}:ThreatStep) "
    f"OPTIONAL MATCH (p:{ENTITY_LABEL}:ThreatStep)-[:followedBy]->(s) "
    "RETURN s.id AS step, s.name AS name, s.join AS join, collect(p.id) AS predecessors"
)


def inferred_edge_query(label: str) -> str:
    """MERGE an inferred edge (a-posteriori knowledge) written from a match."""
    return (f"MATCH (a:{ENTITY_LABEL} {{id: $source}}), (b:{ENTITY_LABEL} {{id: $target}}) "
            f"MERGE (a)-[r:{_ident(label)}]->(b) SET r.inferred = true")


OUTCOME_QUERY = f"MATCH (s:{ENTITY_LABEL}:ThreatStep {{id: $step}}) SET s.feasibility = $outcome"