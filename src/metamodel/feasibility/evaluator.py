"""Feasibility of the threat steps of an instance loaded in a graph database (paper, Section 3.7).

A step implementing TTP t is *feasible* if its pattern P_t has a match in G that satisfies its
dependencies D_P and cannot be extended to a negative pattern; *undetermined* if no such match
exists in G but one exists in an extension G+ of G with nodes and edges whose types are not in
the completeness set C; *not feasible* otherwise. Outcomes are combined in Kleene's three-valued
logic: the outcome of a step is the best outcome over its candidate matches m of the minimum of
the outcome of m (feasible in G, undetermined in G+) and of its dependencies D_P, combined by AND
(minimum) or OR (maximum) according to the join of the step. Each step has its own extension G+;
a new node of G+ in a match of an undetermined step is shared, through D_P, only with a new node.

Relaxation for G+. A match in G+ maps a variable either to a node of G or, if its type is not
complete, to a new node; an edge of E_P either exists in G or, if its type is not complete, is
added; an attribute without value in G may take any value, unless it is declared complete
(``Type.attribute`` in C). Since a new node satisfies its constraints and no recorded control protects it, the
relaxed query keeps as variables of G only those that cannot be new: bound variables, variables
of complete types, variables incident to an edge of a complete type, and variables of a
dependency feasible(s', x) on a feasible predecessor. It enforces only the edges of complete
types (and the edges from s to bound variables), and the constraints over variables of G, which
also hold when an attribute they read has no value and is not declared complete.
Negative patterns are evaluated on the facts of G only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum

from metamodel.core.Registry import Registry
from metamodel.feasibility.cypher import (NEGATIVE_QUERY, OUTCOME_QUERY, STEPS_QUERY, UNKNOWN_PREFIX,
                                          inferred_edge_query, match_query, restriction_param)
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


def _completeness(types) -> tuple[set[str], set[str], set[tuple[str, str]]]:
    """Split C into complete entity types (with subclasses), relationship labels, and attributes
    written as ``Type.attribute`` (with subclasses)."""
    registry = Registry.load_default()
    entity_names = {c.__name__ for c in registry.get_entity_classes()}
    attributes = {tuple(t.split(".", 1)) for t in types if "." in t}
    complete_types = {t for t in types if t in entity_names}
    labels = {t for t in types if t not in entity_names and "." not in t}
    return complete_types, labels, attributes


def _attribute_complete(type_name: str, attribute: str, complete_attributes: set) -> bool:
    try:
        cls = Registry.load_default().get_entity_class(type_name)
        names = [c.__name__ for c in cls.__mro__]
    except Exception:
        names = [type_name]
    return any((name, attribute) in complete_attributes for name in names)


def _relax_constraints(pattern: Pattern, existing, complete_attributes):
    """Constraints of phi_P over variables of G, holding in G+ also when an attribute they read has
    no value in G and is not declared complete (G+ may assign it). Returns the constraints and the
    attributes that may be unknown."""
    constraints, unknown = [], []
    for c in pattern.constraints:
        if not pattern.constraint_variables(c) <= set(existing):
            continue
        open_attrs = sorted((v, a) for v, a in pattern.attribute_references(c)
                            if not _attribute_complete(pattern.variables[v], a, complete_attributes))
        constraints.append(" OR ".join([f"({c})"] + [f"{v}.{a} IS NULL" for v, a in open_attrs]))
        unknown += [x for x in open_attrs if x not in unknown]
    return constraints, unknown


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


def evaluateFeasibility(runner, patterns: dict[str, Pattern], completeness=(), *, write: bool = False) -> list[StepResult]:
    """Evaluate every threat step of the graph in a topological order of followedBy.

    ``runner.run(query, params)`` returns a list of dicts; ``completeness`` is the set C of entity
    types and relationship labels declared complete; ``write`` records the inferred edges of
    feasible steps and the outcome of each step (property ``feasibility``) in the graph.

    The outcome of a step is the best outcome over its candidate matches m (paper, Section 3.7):
    o(s) = max_m min(o(m), d(m)), where o(m) is feasible for a match in G and undetermined for a
    match only in some G+, and d(m) combines, by the join of the step (AND: minimum, OR: maximum),
    the outcome of each predecessor s' in D_P whose recorded matches include one that agrees with m
    on every atom feasible(s', x), and not feasible for the other predecessors.
    """
    complete_types, complete_labels, complete_attributes = _completeness(set(completeness))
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

        atoms = _atoms_by_predecessor(pattern, patterns)
        if any(results.get(p) is None or results[p].outcome is None for p in atoms):
            result.reason = "a step in D_P has no outcome"
            continue
        join = (info[step].get("join") or "AND").upper()
        result.dependencies = _combine([results[p].outcome for p in atoms], join)

        def value(match: dict, own: Outcome) -> Outcome:
            # min(o(m), d(m)) for a candidate match m
            if not atoms:
                return own
            per_pred = [results[p].outcome if _agrees(match, results[p].matches, xs) else Outcome.NOT_FEASIBLE
                        for p, xs in atoms.items()]
            return min(own, _combine(per_pred, join))

        if result.dependencies == Outcome.NOT_FEASIBLE:
            result.outcome = Outcome.NOT_FEASIBLE
            result.reason = f"inherits the outcome of {', '.join(atoms)}"
            _record(runner, write, step, pattern, result)
            continue

        # Under AND, every variable of D_P must be an entity of a match of its predecessor: the
        # query is restricted to those entities (an optimization; d(m) is checked on each match).
        params = {"step": step, "ttp": pattern.ttp}
        restricted = {}
        if join == "AND":
            for pred, xs in atoms.items():
                for x in xs:
                    ids = {m.get(x) for m in results[pred].matches}
                    if None not in ids:  # a placeholder of an undetermined predecessor
                        restricted[x] = restricted[x] & ids if x in restricted else ids
            for variable, ids in restricted.items():
                params[restriction_param(variable)] = sorted(ids)

        # 1. candidate matches in G, then negative patterns on the entities of each match
        query = match_query(pattern, restricted=restricted)
        rows = runner.run(query, params)
        result.queries.append(("match in G", query, params))
        unblocked, blocked = _negatives(runner, pattern, rows, result)
        scored = [(value(m, Outcome.FEASIBLE), m) for m in unblocked]
        best = max((v for v, _ in scored), default=Outcome.NOT_FEASIBLE)
        result.own = Outcome.FEASIBLE if unblocked else Outcome.NOT_FEASIBLE

        if best < Outcome.UNDETERMINED:
            # 2. candidate matches in an extension G+ (relaxed pattern); then, to report which facts
            #    are missing, the largest part of the pattern that G already contains
            relaxed, existing = _relaxed(pattern, atoms, results, complete_types, complete_labels)

            def keep(rows, fresh):
                # matches in G+ (new nodes as None) whose dependencies allow an undetermined outcome,
                # and the attributes without value that they rely on
                matches, unknown = [], set()
                for r in rows:
                    m = {**{v: None for v in fresh}, **{k: x for k, x in r.items() if not k.startswith(UNKNOWN_PREFIX)}}
                    if value(m, Outcome.UNDETERMINED) == Outcome.UNDETERMINED:
                        matches.append(m)
                        unknown |= {k[len(UNKNOWN_PREFIX):].replace("__", ".", 1) for k, x in r.items()
                                    if k.startswith(UNKNOWN_PREFIX) and x}
                return matches, unknown

            def part(existing_vars, part_edges, purpose):
                constraints, unknown = _relax_constraints(pattern, existing_vars, complete_attributes)
                rows = _run_part(runner, pattern, params, restricted, existing_vars, part_edges, constraints,
                                 result, purpose, unknown)
                return keep(rows, [v for v in pattern.variables if v not in existing_vars])

            fresh = [v for v in pattern.variables if v not in existing]
            r_rows, unknown = part(existing, relaxed["edges"], "match in G+")
            if r_rows:
                edges = list(relaxed["edges"])
                for variable in fresh:
                    trial = existing + [variable]
                    t_edges = [e for e in pattern.edges if all(x in trial or x in ("s", "t") for x in e[1:])]
                    rows, t_unknown = part(trial, t_edges, f"G+ with {variable} in G")
                    if rows:
                        existing, edges, r_rows, unknown = trial, t_edges, rows, t_unknown
                fresh = [v for v in pattern.variables if v not in existing]
                result.own = max(result.own, Outcome.UNDETERMINED)
                best = Outcome.UNDETERMINED
                scored = [(best, m) for m in r_rows]
                result.missing = ([f"{pattern.variables[v]} {v}" for v in fresh]
                                  + [f"{label}({a},{b})" for label, a, b in pattern.edges if (label, a, b) not in edges]
                                  + sorted(unknown))

        result.outcome = best
        result.matches = [m for v, m in scored if v == best] if best > Outcome.NOT_FEASIBLE else []
        if best == Outcome.NOT_FEASIBLE:
            result.reason = ("prevented by a security control" if blocked and not unblocked else
                             f"no match that agrees with a match of {', '.join(atoms)}" if unblocked else
                             "no match, also when adding facts of types not declared complete")
        elif atoms and best < result.own:
            result.reason = f"inherits the outcome of {', '.join(atoms)}"
        _record(runner, write, step, pattern, result)
    return list(results.values())


def _atoms_by_predecessor(pattern: Pattern, patterns: dict[str, Pattern]) -> dict[str, list[str]]:
    """Variables of the atoms feasible(s', x) of D_P, grouped by predecessor s'."""
    atoms: dict[str, list[str]] = {}
    for pred, variable in pattern.requires:
        other = patterns.get(pred)
        if other is not None and not other.adversary_side and other.variables.get(variable) != pattern.variables[variable]:
            raise ValueError(f"pattern {pattern.step}: feasible({pred}, {variable}) needs a variable {variable!r} "
                             f"of type {pattern.variables[variable]} in the pattern of {pred}.")
        atoms.setdefault(pred, []).append(variable)
    return atoms


def _agrees(match: dict, recorded: list[dict], variables: list[str]) -> bool:
    """Some recorded match m' of a predecessor has m'(x) = m(x) for every atom variable x
    (a placeholder, i.e. a new node of G+, is shared only with a new node)."""
    return any(all(m.get(x) == match.get(x) for x in variables) for m in recorded)


def _record(runner, write: bool, step: str, pattern: Pattern, result: StepResult) -> None:
    if not write:
        return
    runner.run(OUTCOME_QUERY, {"step": step, "outcome": result.outcome.label})
    if result.outcome == Outcome.FEASIBLE:
        for match in result.matches:
            for label, a, b in pattern.inferred:
                ids = {"s": step, **match}
                runner.run(inferred_edge_query(label), {"source": ids[a], "target": ids[b]})


def _run_part(runner, pattern, params, restricted, existing, edges, constraints, result, purpose, unknown=()):
    """Match a part of the pattern and return its matches that no negative pattern blocks."""
    p = {k: v for k, v in params.items() if not k.startswith("allowed_") or k[len("allowed_"):] in existing}
    query = match_query(pattern, existing=existing, edges=edges, constraints=constraints,
                        restricted=[v for v in restricted if v in existing], unknown=unknown)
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


def _relaxed(pattern: Pattern, atoms: dict, results: dict, complete_types, complete_labels):
    anchored = set(pattern.bound)
    for pred, variables in atoms.items():
        # a variable shared with a predecessor is one of its entities, unless some recorded match of
        # the predecessor (undetermined) maps it to a new node of G+
        for x in variables:
            if not any(m.get(x) is None for m in results[pred].matches):
                anchored.add(x)
    required = [e for e in pattern.edges
                if e[0] in complete_labels or (e[1] == "s" and e[2] in pattern.bound)]
    for _, a, b in required:
        anchored.update(x for x in (a, b) if x in pattern.variables)
    existing = [v for v, t in pattern.variables.items() if v in anchored or _type_complete(t, complete_types)]
    return {"edges": required}, existing