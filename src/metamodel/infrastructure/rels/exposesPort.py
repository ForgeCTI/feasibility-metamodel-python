from __future__ import annotations

from metamodel.core.BaseRelationship import BaseRelationship
from metamodel.infrastructure.entities.Node import Node
from metamodel.infrastructure.entities.Port import Port


class exposesPort(BaseRelationship):
    """Node --exposesPort--> Port."""

    label = 'exposesPort'
    source_type = Node
    target_type = Port
    source_cardinality = '0..1'
    target_cardinality = '0..*'
