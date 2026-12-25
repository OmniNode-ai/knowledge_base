import os

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from acme_status.adapters.adapter_status_source_http import AdapterStatusSourceHttp
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)
from acme_status.nodes.status_check.models.model_status_check_output import (
    ModelStatusCheckOutput,
)
from acme_status.protocols.protocol_status_source import ProtocolStatusSource

__all__ = ["HandlerStatusCheck"]

STATUS_URL_ENV = "ACME_STATUS_URL"


class HandlerStatusCheck:
    def __init__(self, source: ProtocolStatusSource | None = None) -> None:
        if source is None:
            url = os.environ.get(STATUS_URL_ENV, "")
            if not url:
                raise ModelOnexError(
                    error_code=EnumCoreErrorCode.CONFIGURATION_ERROR,
                    message=f"{STATUS_URL_ENV} is not set",
                )
            source = AdapterStatusSourceHttp(url)
        self._source = source

    def handle(self, request: ModelStatusCheckInput) -> ModelStatusCheckOutput:
        status = self._source.get_status(request.service)
        if status.service != request.service:
            # A well-formed answer can still answer the wrong question, whichever adapter gave it.
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.OPERATION_FAILED,
                message="the status source answered about a different service",
                service=request.service,
                answered_service=status.service,
            )
        return ModelStatusCheckOutput(
            service=status.service,
            state=status.state,
            healthy=status.state == "up",
            detail=status.detail,
        )
