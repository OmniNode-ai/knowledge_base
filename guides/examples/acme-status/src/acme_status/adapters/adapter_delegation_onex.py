from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError
from omnimarket.models.delegation.wire.model_delegate_skill_request import (
    ModelDelegateSkillRequest,
)
from omnimarket.nodes.node_delegate_skill_orchestrator.handlers.handler_delegate_skill import (
    HandlerDelegateSkill,
)

from acme_status.models.model_delegation_answer import ModelDelegationAnswer

__all__ = ["AdapterDelegationOnex"]


class AdapterDelegationOnex:
    """Run a task through the same delegation handler that `onex delegate` runs."""

    def __init__(self, event_bus: object | None = None) -> None:
        self._handler = HandlerDelegateSkill(event_bus)  # type: ignore[arg-type]

    async def delegate(self, prompt: str) -> ModelDelegationAnswer:
        request = ModelDelegateSkillRequest(
            prompt=prompt, task_type="document", source="external-client"
        )
        result = await self._handler.handle(request)
        if result is None or result.status != "completed":
            reason = "no answer" if result is None else result.error_message or result.status
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.OPERATION_FAILED,
                message=f"delegation did not complete: {reason}",
            )
        return ModelDelegationAnswer(answer=result.response, model=result.model_name)
