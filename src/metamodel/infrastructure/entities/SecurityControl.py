from __future__ import annotations

from metamodel.core.BaseEntity import BaseEntity
from metamodel.core.ValidationUtils import (
    require_allowed,
    require_optional_list_str,
    require_optional_str,
)


class SecurityControl(BaseEntity):
    """Deployed defensive measure, e.g. the MFA enforced on the mailbox accounts.

    ``settings`` optionally records how the control is configured (e.g. ``block-mounted-image-execution``);
    a ``counters`` relation with required settings prevents a step only through controls that record all of them.
    """

    _domain_attributes = ('status', 'settings')
    knowledge_class = 'system'

    def __init__(
        self,
        name: str,
        description: str | None = None,
        status: str | None = None,
        settings: list[str] | None = None,
        source: str | None = None,
    ) -> None:
        super().__init__(name=name, description=description, source=source)
        self._status: str | None
        self._settings: list[str]
        self.status = status
        self.settings = settings


    @property
    def status(self) -> str | None:
        return self._status

    @status.setter
    def status(self, value: str | None) -> None:
        self._status = require_allowed(
            require_optional_str(value, "status"),
            "status",
            {None, 'enforced', 'audit', 'disabled', 'unknown'},
        )

    @property
    def settings(self) -> list[str]:
        return list(self._settings)

    @settings.setter
    def settings(self, value: list[str] | None) -> None:
        self._settings = require_optional_list_str(value, "settings")
