from __future__ import annotations

from typing import Any

from metamodel.core.BaseRelationship import BaseRelationship
from metamodel.core.ValidationUtils import require_optional_list_str
from metamodel.infrastructure.entities.SecurityControlType import SecurityControlType
from metamodel.cyberThreat.entities.TTP import TTP


class counters(BaseRelationship):
    """SecurityControlType --counters--> TTP.

    Asserted only when the control type prevents the technique by design (curated). It is an
    association class with two optional, multi-valued attributes:

    * ``procedure``: the procedures of the TTP that the type prevents; when given, a step is
      prevented only if it names one of them (``ThreatStep.procedure``);
    * ``required_settings``: the settings that a deployed control must record
      (``SecurityControl.settings``) to prevent the step.

    Missing information never makes a control prevent a step (Section 3.7 of the paper)."""

    label = 'counters'
    source_type = SecurityControlType
    target_type = TTP
    source_cardinality = '0..*'
    target_cardinality = '0..*'
    _domain_attributes = ('procedure', 'required_settings')

    def _validate_attribute(self, name: str, value: Any) -> Any:
        values = require_optional_list_str(value, name)
        return values or None
