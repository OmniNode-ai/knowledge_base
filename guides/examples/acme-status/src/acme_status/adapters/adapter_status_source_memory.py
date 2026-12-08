from collections.abc import Mapping

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from acme_status.models.model_status_report import ModelStatusReport

__all__ = ["AdapterStatusSourceMemory"]


class AdapterStatusSourceMemory:
    def __init__(self, statuses: Mapping[str, ModelStatusReport]) -> None:
        self._statuses = dict(statuses)

    def get_status(self, service: str) -> ModelStatusReport:
        try:
            return self._statuses[service]
        except KeyError as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.NOT_FOUND,
                message="the status source does not know this service",
                service=service,
            ) from exc
