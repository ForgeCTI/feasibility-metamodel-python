"""Preconditions of threat steps as typed graph patterns (paper, Section 3.7).

A pattern file (YAML or JSON) lists, for each threat step of an instance, the pattern
P_t = (V_P, E_P, tau_P, phi_P, D_P) of the TTP it implements and its negative patterns N_t:

.. code-block:: yaml

    steps:
      ts2:                                   # id of the ThreatStep entity
        ttp: T1190                           # external id of the TTP (t.id)
        variables: {v: SoftwareVulnerability, x: ApplicationInstance, n: Node}   # V_P and tau_P
        edges:                               # E_P; s is the step, t the TTP
        - [exploits, s, v]
        - [runsApp, n, x]
        constraints:                         # phi_P, as Cypher boolean expressions
        - x.version IN v.affected_versions
        bound: [v]                           # variables bound by the step (reached from s by an edge of E_P)
        requires: [[ts1, n]]                 # D_P: feasible(ts1, n)
        negatives: [n, x]                    # N(x): a control whose type counters t protects x
        inferred: [[targetsResource, s, x]]  # edges written from each match (a-posteriori knowledge)
        adversary_side: false                # true: no precondition on the defended environment

The implicit part of every pattern, i.e. s:ThreatStep, t:TTP, implements(s,t), and
t.id = ttp, is not written in the file.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from metamodel.core.Exceptions import ParseError

_TOKEN = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\b")
_ATTRIBUTE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\b")
_STRING = re.compile(r"'[^']*'|\"[^\"]*\"")
_STEP_KEYS = {"ttp", "variables", "edges", "constraints", "bound", "requires", "negatives", "inferred",
              "adversary_side", "notes"}


@dataclass
class Pattern:
    """Precondition of one threat step."""

    step: str
    ttp: str
    variables: dict[str, str] = field(default_factory=dict)
    edges: list[tuple[str, str, str]] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    bound: list[str] = field(default_factory=list)
    requires: list[tuple[str, str]] = field(default_factory=list)
    negatives: list[str] = field(default_factory=list)
    inferred: list[tuple[str, str, str]] = field(default_factory=list)
    adversary_side: bool = False
    notes: str | None = None

    def constraint_variables(self, constraint: str) -> set[str]:
        """Pattern variables used by a constraint (quoted literals excluded)."""
        text = _STRING.sub("''", constraint)
        return {name for name in _TOKEN.findall(text) if name in self.variables}

    def attribute_references(self, constraint: str) -> set[tuple[str, str]]:
        """Attributes ``variable.attribute`` of pattern variables read by a constraint."""
        text = _STRING.sub("''", constraint)
        return {(v, a) for v, a in _ATTRIBUTE.findall(text) if v in self.variables}

    def check(self) -> None:
        known = set(self.variables) | {"s", "t"}
        for label, source, target in self.edges + self.inferred:
            for name in (source, target):
                if name not in known:
                    raise ParseError(f"pattern {self.step}: edge {label}({source},{target}) uses unknown variable {name!r}.")
        for name in self.bound + self.negatives + [x for _, x in self.requires]:
            if name not in self.variables:
                raise ParseError(f"pattern {self.step}: unknown variable {name!r}.")
        for name in self.bound:
            if not any(source == "s" and target == name for _, source, target in self.edges):
                raise ParseError(f"pattern {self.step}: bound variable {name!r} is not reached from s by an edge.")


def _pairs(items, size, what, step):
    out = []
    for item in items or []:
        if not isinstance(item, (list, tuple)) or len(item) != size:
            raise ParseError(f"pattern {step}: {what} entries must be lists of {size} elements.")
        out.append(tuple(str(x) for x in item))
    return out


def patterns_from_data(data: dict) -> dict[str, Pattern]:
    """Build the patterns of a pattern file, keyed by threat-step id."""
    steps = (data or {}).get("steps")
    if not isinstance(steps, dict):
        raise ParseError("pattern file: 'steps' must be a mapping from threat-step ids to patterns.")
    patterns = {}
    for step, spec in steps.items():
        unknown = set(spec) - _STEP_KEYS
        if unknown:
            raise ParseError(f"pattern {step}: unknown key(s) {', '.join(sorted(unknown))}.")
        pattern = Pattern(
            step=str(step), ttp=str(spec["ttp"]),
            variables={str(k): str(v) for k, v in (spec.get("variables") or {}).items()},
            edges=_pairs(spec.get("edges"), 3, "edges", step),
            constraints=[str(c) for c in spec.get("constraints") or []],
            bound=[str(x) for x in spec.get("bound") or []],
            requires=_pairs(spec.get("requires"), 2, "requires", step),
            negatives=[str(x) for x in spec.get("negatives") or []],
            inferred=_pairs(spec.get("inferred"), 3, "inferred", step),
            adversary_side=bool(spec.get("adversary_side", False)),
            notes=spec.get("notes"),
        )
        pattern.check()
        patterns[pattern.step] = pattern
    return patterns


def loadPatterns(path: str | Path) -> dict[str, Pattern]:
    """Load a pattern file (YAML or JSON)."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        from metamodel.io.yamlParser import _yaml
        data = _yaml().safe_load(text)
    else:
        data = json.loads(text)
    return patterns_from_data(data)