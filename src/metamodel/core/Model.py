from __future__ import annotations

from metamodel.core.BaseEntity import BaseEntity
from metamodel.core.BaseRelationship import BaseRelationship
from metamodel.core.Registry import Registry
from metamodel.core.Exceptions import RegistryError


class Model:
    """Container for a metamodel scenario."""

    def __init__(self) -> None:
        self._entities: dict[str, BaseEntity] = {}
        self._relationships: list[BaseRelationship] = []
        # Indexes kept by add/remove/update_relationship, so that inserting n relationships takes
        # O(n) time instead of O(n^2): relationship ids, and directed connections (type, source, target).
        self._relationship_ids: dict[str, BaseRelationship] = {}
        self._connections: set[tuple[str, str, str]] = set()
        self._registry = Registry.load_default()
        #: Free-form scenario metadata (name, description, completeness set, ...),
        #: preserved by the JSON, YAML, and CSV serializers.
        self.metadata: dict = {}

    @property
    def entities(self) -> list[BaseEntity]:
        return list(self._entities.values())

    @property
    def relationships(self) -> list[BaseRelationship]:
        return list(self._relationships)

    def add(self, obj: BaseEntity | BaseRelationship) -> BaseEntity | BaseRelationship:
        """Add an entity or relationship to the model."""

        if isinstance(obj, BaseEntity):
            try:
                registered_class = self._registry.get_entity_class(obj.type)
            except RegistryError:
                registered_class = None

            if type(obj) is not registered_class:
                raise ValueError(
                    f"entity type {obj.type} is not registered in the metamodel."
                )
            if obj.id in self._entities:
                raise ValueError(f"entity with id {obj.id} already exists.")
            self._entities[obj.id] = obj
            return obj
        if isinstance(obj, BaseRelationship):
            try:
                registered_class = self._registry.get_relationship_class(obj.type)
            except RegistryError:
                registered_class = None

            if type(obj) is not registered_class:
                raise ValueError(
                    f"relationship type {obj.type} is not registered in the metamodel."
                )
            if obj.id in self._relationship_ids:
                raise ValueError(f"relationship with id {obj.id} already exists.")
            if obj.source_entity.id not in self._entities:
                raise ValueError("relationship source_entity is not present in the model.")
            if obj.target_entity.id not in self._entities:
                raise ValueError("relationship target_entity is not present in the model.")
            for referenced in obj.referenced_entities():
                if referenced.id not in self._entities:
                    raise ValueError(f"entity {referenced.name!r} referenced by the relationship is not present in the model.")
            connection = (obj.type, obj.source_entity.id, obj.target_entity.id)
            if connection in self._connections:
                raise ValueError("relationship already exists between these entities.")
            self._relationships.append(obj)
            self._relationship_ids[obj.id] = obj
            self._connections.add(connection)
            return obj
        raise TypeError("obj must be an instance of BaseEntity or BaseRelationship.")

    def remove(self, obj: BaseEntity | BaseRelationship) -> None:
        """Remove an entity or relationship from the model.

        Entities cannot be removed while incident relationships exist.
        """

        if isinstance(obj, BaseEntity):
            if obj.id not in self._entities:
                raise ValueError("entity does not belong to the model.")
            for rel in self._relationships:
                if rel.source_entity.id == obj.id or rel.target_entity.id == obj.id:
                    raise ValueError("entity has incident relationships.")
                if any(ref.id == obj.id for ref in rel.referenced_entities()):
                    raise ValueError("entity is referenced by a relationship attribute.")
            del self._entities[obj.id]
            return
        if isinstance(obj, BaseRelationship):
            if self._relationship_ids.get(obj.id) is not obj:
                raise ValueError("relationship does not belong to the model.")
            self._relationships.remove(obj)
            del self._relationship_ids[obj.id]
            self._connections.discard((obj.type, obj.source_entity.id, obj.target_entity.id))
            return
        raise TypeError("obj must be an instance of BaseEntity or BaseRelationship.")


    def update_relationship(
        self,
        relationship: BaseRelationship,
        source_entity: BaseEntity | None = None,
        target_entity: BaseEntity | None = None,
    ) -> None:
        """Update relationship endpoints while preserving model consistency."""

        if not isinstance(relationship, BaseRelationship):
            raise TypeError("relationship must be an instance of BaseRelationship.")
        if self._relationship_ids.get(relationship.id) is not relationship:
            raise ValueError("relationship does not belong to the model.")
        new_source = source_entity if source_entity is not None else relationship.source_entity
        new_target = target_entity if target_entity is not None else relationship.target_entity
        relationship._validate_endpoint(new_source, relationship.source_type, "source")
        relationship._validate_endpoint(new_target, relationship.target_type, "target")
        if new_source.id not in self._entities:
            raise ValueError("source_entity is not present in the model.")
        if new_target.id not in self._entities:
            raise ValueError("target_entity is not present in the model.")
        old = (relationship.type, relationship.source_entity.id, relationship.target_entity.id)
        new = (relationship.type, new_source.id, new_target.id)
        if new != old and new in self._connections:
            raise ValueError("relationship already exists between these entities.")
        relationship._update_endpoints(new_source, new_target)
        self._connections.discard(old)
        self._connections.add(new)

    def get_entity(self, entity_id: str) -> BaseEntity:
        return self._entities[entity_id]

    def has_entity(self, entity_id: str) -> bool:
        return entity_id in self._entities

    def get_relationship(self, relationship_id: str) -> BaseRelationship:
        return self._relationship_ids[relationship_id]

    def find_entities(self, entity_type: str | type | None = None, **attributes) -> list[BaseEntity]:
        """Entities of a type (subclasses included when a class is given) matching attribute values."""
        result = []
        for entity in self.entities:
            if isinstance(entity_type, type) and not isinstance(entity, entity_type):
                continue
            if isinstance(entity_type, str) and entity.type != entity_type:
                continue
            if all(getattr(entity, key, None) == value for key, value in attributes.items()):
                result.append(entity)
        return result

    def get_entities_by_type(self, entity_type: str) -> list[BaseEntity]:
        return [entity for entity in self.entities if entity.type == entity_type]

    def get_relationships_by_type(self, relationship_type: str) -> list[BaseRelationship]:
        return [rel for rel in self.relationships if rel.type == relationship_type]

    def to_dict(self) -> dict:
        return {
            "entities": [entity.to_dict() for entity in self.entities],
            "relationships": [relationship.to_dict() for relationship in self.relationships],
        }

    def validate(self):
        from metamodel.validation.modelValidator import validateModel
        return validateModel(self)