from acme_status.adapters.adapter_delegation_onex import AdapterDelegationOnex
from acme_status.nodes.gated_delegate.models.model_gated_delegate_input import (
    ModelGatedDelegateInput,
)
from acme_status.nodes.gated_delegate.models.model_gated_delegate_output import (
    ModelGatedDelegateOutput,
)
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)
from acme_status.protocols.protocol_delegation import ProtocolDelegation

__all__ = ["HandlerGatedDelegate"]


class HandlerGatedDelegate:
    def __init__(
        self,
        event_bus: object | None = None,
        status: HandlerStatusCheck | None = None,
        delegation: ProtocolDelegation | None = None,
    ) -> None:
        self._status = status or HandlerStatusCheck()
        self._delegation = delegation or AdapterDelegationOnex(event_bus)

    async def handle(self, request: ModelGatedDelegateInput) -> ModelGatedDelegateOutput:
        # A failed check raises here and the run fails. Delegation never starts.
        check = self._status.handle(ModelStatusCheckInput(service=request.service))
        if not check.healthy:
            # A negative answer: the check worked, so the run completes without delegating.
            return ModelGatedDelegateOutput(
                service=check.service, healthy=False, detail=check.detail, delegated=False
            )
        result = await self._delegation.delegate(request.prompt)
        return ModelGatedDelegateOutput(
            service=check.service,
            healthy=True,
            delegated=True,
            answer=result.answer,
            model=result.model,
        )
