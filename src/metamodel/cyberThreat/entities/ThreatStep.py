from __future__ import annotations

from metamodel.core.BaseEntity import BaseEntity
from metamodel.core.ValidationUtils import require_allowed, require_optional_list_str, require_optional_str


class ThreatStep(BaseEntity):
    """Atomic action of a threat: the implementation of a TTP by a specific threat actor.

    The precondition of a step is not stored on the step: it is the graph pattern of the
    TTP the step implements, evaluated over the instance (Section 3.7 of the paper), and
    the progress of the adversary follows from the feasible steps and their matches.
    ``notes`` keeps free-text remarks, e.g. the informal precondition reported by CTI.
    ``procedure`` optionally names how the step implements its TTP (e.g. ``adversary-in-the-middle``
    for T1539); a ``counters`` relation restricted to some procedures prevents the step only if it
    names one of them.
    """

    _domain_attributes = ('phase', 'objective', 'notes', 'join', 'procedure')
    knowledge_class = 'posteriori'

    def __init__(
        self,
        name: str,
        description: str | None = None,
        phase: str | None = None,
        objective: str | None = None,
        notes: list[str] | None = None,
        join: str = 'AND',
        procedure: str | None = None,
        source: str | None = None,
    ) -> None:
        super().__init__(name=name, description=description, source=source)
        self._phase: str | None
        self._objective: str | None
        self._notes: list[str]
        self._join: str
        self.phase = phase
        self.objective = objective
        self.notes = notes
        self.join = join
        self._procedure: str | None
        self.procedure = procedure

    @property
    def phase(self) -> str | None:
        return self._phase

    @phase.setter
    def phase(self, value: str | None) -> None:
        self._phase = require_optional_str(value, "phase")

    @property
    def objective(self) -> str | None:
        return self._objective

    @objective.setter
    def objective(self, value: str | None) -> None:
        self._objective = require_optional_str(value, "objective")

    @property
    def notes(self) -> list[str]:
        return list(self._notes)

    @notes.setter
    def notes(self, value: list[str] | None) -> None:
        self._notes = require_optional_list_str(value, "notes")

    @property
    def join(self) -> str:
        """How the outcomes of several predecessors are combined: ``AND`` (default) or ``OR``."""
        return self._join

    @join.setter
    def join(self, value: str) -> None:
        self._join = require_allowed(value, "join", {'AND', 'OR'})

    @property
    def procedure(self) -> str | None:
        return self._procedure

    @procedure.setter
    def procedure(self, value: str | None) -> None:
        self._procedure = require_optional_str(value, "procedure")
