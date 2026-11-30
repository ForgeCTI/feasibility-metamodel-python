"""Feasibility of the threat steps of an instance loaded in a graph database (paper, Section 3.7).

A step implementing TTP t is *feasible* if its pattern P_t has a match in G that satisfies its
dependencies D_P and cannot be extended to a negative pattern; *undetermined* if no such match
exists in G but one exists in an extension G+ of G with nodes and edges whose types are not in
the completeness set C; *not feasible* otherwise. Outcomes are combined in Kleene's three-valued
logic: the outcome of a step is the minimum of the outcome of its pattern and of its
dependencies, combined by AND (minimum) or OR (maximum) according to the join of the step.

Relaxation for G+. A match in G+ maps a variable either to a node of G or, if its type is not
complete, to a new node; an edge of E_P either exists in G or, if its type is not complete, is
added. Since a new node satisfies its constraints and no recorded control protects it, the
relaxed query keeps as variables of G only those that cannot be new: bound variables, variables
of complete types, variables incident to an edge of a complete type, and variables of a
dependency feasible(s', x) on a feasible predecessor. It enforces only the edges of complete
types (and the edges from s to bound variables), and the constraints over variables of G.
Negative patterns are evaluated on the facts of G only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum

from metamodel.core.Registry import Registry
from metamodel.feasibility.cypher import (NEGATIVE_QUERY, OUTCOME_QUERY, STEPS_QUERY, inferred_edge_query,
                                          match_query, restriction_param)
from metamodel.feasibility.patterns import Pattern


class Outcome(IntEnum):
    NOT_FEASIBLE = 0
    UNDETERMINED = 1
    FEASIBLE = 2

    @property
    def label(self) -> str:
        return self.name.lower().replace("_", " ")


@dataclass
class StepResult:
    step: str
    name: str | None
    ttp: str | None
    outcome: Outcome | None                 # None: the step has no pattern
    own: Outcome | None = None              # outcome of the pattern alone
    dependencies: Outcome | None = None     # combined outcome of the steps in D_P
    matches: list[dict] = field(default_factory=list)   # matches in G (feasible) or in G+ (None: new node)
    blocked: list[dict] = field(default_factory=list)   # controls that prevent matches in G
    missing: list[str] = field(default_factory=list)    # facts that G+ adds (undetermined)
    queries: list[tuple[str, str, dict]] = field(default_factory=list)  # (purpose, query, parameters)
    reason: str = ""


class CypherRunner:
    """Run Cypher on a Neo4j session-like object (``run(query, params)`` with ``data()`` results)."""

    def __init__(self, session):
        self.session = session

    def run(self, query: str, params: dict | None = None) -> list[dict]:
        return self.session.run(query, params or {}).data()


def _completeness(types) -> tuple[set[str], set[str]]:
    """Split C into complete entity types (with subclasses) and relationship labels."""
    registry = Registry.load_default()
    entity_names = {c.__name__ for c in registry.get_entity_classes()}
    complete_types = {t for t in types if t in entity_names}
    labels = {t for t in types if t not in entity_names}
    return complete_types, labels


def _type_complete(type_name: str, complete_types: set[str]) -> bool:
    registry = Registry.load_default()
    try:
        cls = registry.get_entity_class(type_name)
    except Exception:
        return type_name in complete_types
    if any(c.__name__ in complete_types for c in cls.__mro__ if isinstance(c, type)):
        return True
    subclasses = [c for c in registry.get_entity_classes() if c is not cls and issubclass(c, cls)]
    direct = [c for c in subclasses if c.__mro__[1] is cls]
    return bool(direct) and all(_type_complete(c.__name__, complete_types) for c in direct)


def _order(steps: list[dict]) -> list[str]:
    preds = {s["step"]: [p for p in s["predecessors"] if p] for s in steps}
    order, seen = [], set()

    def visit(step, path=()):
        if step in seen:
            return
        if step in path:
            raise ValueError(f"followedBy contains a cycle through {step!r}.")
        for p in preds.get(step, []):
            visit(p, path + (step,))
        seen.add(step)
        order.append(step)

    for step in sorted(preds):
        visit(step)
    return order


def _combine(outcomes: list[Outcome], join: str | None) -> Outcome:
    if not outcomes:
        return Outcome.FEASIBLE
    return max(outcomes) if (join or "AND").upper() == "OR" else min(outcomes)


def _entity_ids(matches: list[dict]) -> set[str]:
    return {v for m in matches for v in m.values() if v is not None}


def evaluateFeasibility(runner, patterns: dict[str, Pattern], completeness=(), *, write: bool = False) -> list[StepResult]:
    """Evaluate every threat step of the graph in a topological order of followedBy.

    ``runner.run(query, params)`` returns a list of dicts; ``completeness`` is the set C of entity
    types and relationship labels declared complete; ``write`` records the inferred edges of
    feasible steps and the outcome of each step (property ``feasibility``) in the graph.
    """
    complete_types, complete_labels = _completeness(set(completeness))
    steps = runner.run(STEPS_QUERY)
    info = {s["step"]: s for s in steps}
    results: dict[str, StepResult] = {}

    for step in _order(steps):
        pattern = patterns.get(step)
        result = StepResult(step, info[step].get("name"), pattern.ttp if pattern else None, None)
        results[step] = result
        if pattern is None:
            result.reason = "no pattern for this step"
            continue
        if pattern.adversary_side:
            result.outcome = result.own = Outcome.FEASIBLE
            result.reason = "adversary-side step: no precondition on the defended environment"
            continue

        dependencies = [results.get(p) for p, _ in pattern.requires]
        if any(d is None or d.outcome is None for d in dependencies):
            result.reason = "a step in D_P has no outcome"
            continue
        result.dependencies = _combine([d.outcome for d in dependencies], info[step].get("join"))
        if result.dependencies == Outcome.NOT_FEASIBLE:
            result.outcome = Outcome.NOT_FEASIBLE
            result.reason = f"inherits the outcome of {', '.join(p for p, _ in pattern.requires)}"
            if write:
                runner.run(OUTCOME_QUERY, {"step": step, "outcome": result.outcome.label})
            continue
        params = {"step": step, "ttp": pattern.ttp}
        restricted = {}
        for (pred, variable), dep in zip(pattern.requires, dependencies):
            restricted.setdefault(variable, set()).update(_entity_ids(dep.matches))
        for variable, ids in restricted.items():
            params[restriction_param(variable)] = sorted(ids)

        # 1. match in G, then negative patterns on the entities of each match
        query = match_query(pattern, restricted=restricted)
        rows = runner.run(query, params)
        result.queries.append(("match in G", query, params))
        unblocked, blocked = _negatives(runner, pattern, rows, result)
        if unblocked:
            result.own, result.matches = Outcome.FEASIBLE, unblocked
        else:
            # 2. match in an extension G+ (relaxed pattern), then, to report which facts are
            #    missing, the largest part of the pattern that G already contains
            relaxed, existing = _relaxed(pattern, restricted, dependencies, complete_types, complete_labels)
            r_unblocked = _run_part(runner, pattern, params, restricted, existing, relaxed["edges"],
                                    relaxed["constraints"], result, "match in G+")
            if r_unblocked:
                edges = list(relaxed["edges"])
                for variable in [v for v in pattern.variables if v not in existing]:
                    trial = existing + [variable]
                    t_edges = [e for e in pattern.edges if all(x in trial or x in ("s", "t") for x in e[1:])]
                    t_constraints = [c for c in pattern.constraints if pattern.constraint_variables(c) <= set(trial)]
                    rows = _run_part(runner, pattern, params, restricted, trial, t_edges, t_constraints, result,
                                     f"G+ with {variable} in G")
                    if rows:
                        existing, edges, r_unblocked = trial, t_edges, rows
                fresh = [v for v in pattern.variables if v not in existing]
                result.own = Outcome.UNDETERMINED
                result.matches = [{**{v: None for v in fresh}, **m} for m in r_unblocked]
                result.missing = ([f"{pattern.variables[v]} {v}" for v in fresh]
                                  + [f"{l}({a},{b})" for l, a, b in pattern.edges if (l, a, b) not in edges])
            else:
                result.own = Outcome.NOT_FEASIBLE
                result.reason = ("prevented by a security control" if blocked else
                                 "no match, also when adding facts of types not declared complete")
        result.outcome = min(result.own, result.dependencies)
        if result.outcome < result.own:
            result.reason = f"inherits the outcome of {', '.join(p for p, _ in pattern.requires)}"

        if write:
            runner.run(OUTCOME_QUERY, {"step": step, "outcome": result.outcome.label})
            if result.outcome == Outcome.FEASIBLE:
                for match in result.matches:
                    for label, a, b in pattern.inferred:
                        ids = {"s": step, **match}
                        runner.run(inferred_edge_query(label), {"source": ids[a], "target": ids[b]})
    return list(results.values())


def _run_part(runner, pattern, params, restricted, existing, edges, constraints, result, purpose):
    """Match a part of the pattern and return its matches that no negative pattern blocks."""
    p = {k: v for k, v in params.items() if not k.startswith("allowed_") or k[len("allowed_"):] in existing}
    query = match_query(pattern, existing=existing, edges=edges, constraints=constraints,
                        restricted=[v for v in restricted if v in existing])
    rows = runner.run(query, p)
    result.queries.append((purpose, query, p))
    unblocked, _ = _negatives(runner, pattern, rows, result, record=False)
    return unblocked


def _negatives(runner, pattern: Pattern, rows: list[dict], result: StepResult, record: bool = True):
    """Split matches into unblocked ones and those that extend to a negative pattern N(x)."""
    if not rows or not pattern.negatives:
        return rows, []
    ids = sorted({row[x] for row in rows for x in pattern.negatives if row.get(x) is not None})
    params = {"ttp": pattern.ttp, "ids": ids}
    protections = runner.run(NEGATIVE_QUERY, params)
    result.queries.append(("negative patterns", NEGATIVE_QUERY, params))
    protected = {p["protected"] for p in protections}
    unblocked = [r for r in rows if not any(r.get(x) in protected for x in pattern.negatives)]
    if record:
        result.blocked = protections
    return unblocked, protections


def _relaxed(pattern: Pattern, restricted: dict, dependencies, complete_types, complete_labels):
    anchored = set(pattern.bound)
    for (pred, variable), dep in zip(pattern.requires, dependencies):
        # a variable shared with a feasible predecessor must be one of its entities; with an
        # undetermined predecessor, it may also be a new node of that predecessor's match in G+
        if dep.outcome == Outcome.FEASIBLE or not any(None in m.values() for m in dep.matches):
            anchored.add(variable)
    required = [e for e in pattern.edges
                if e[0] in complete_labels or (e[1] == "s" and e[2] in pattern.bound)]
    for _, a, b in required:
        anchored.update(x for x in (a, b) if x in pattern.variables)
    existing = [v for v, t in pattern.variables.items() if v in anchored or _type_complete(t, complete_types)]
    for _, a, b in required:
        if (a in pattern.variables and a not in existing) or (b in pattern.variables and b not in existing):
            raise AssertionError("an edge of a complete type must join variables of G")
    constraints = [c for c in pattern.constraints if pattern.constraint_variables(c) <= set(existing)]
    return {"edges": required, "constraints": constraints}, existing
