import asyncio

import pytest
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

from acme_status.adapters.adapter_status_source_http import AdapterStatusSourceHttp
from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_delegation_answer import ModelDelegationAnswer
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.gated_delegate.handlers.handler_gated_delegate import (
    HandlerGatedDelegate,
)
from acme_status.nodes.gated_delegate.models.model_gated_delegate_input import (
    ModelGatedDelegateInput,
)
from acme_status.nodes.gated_delegate.models.model_gated_delegate_output import (
    ModelGatedDelegateOutput,
)
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)

STATUS = HandlerStatusCheck(
    source=AdapterStatusSourceMemory(
        {
            "billing": ModelStatusReport(service="billing", state="up"),
            "checkout": ModelStatusReport(service="checkout", state="down", detail="database unreachable"),
        }
    )
)


class FakeDelegation:
    """Records the prompts it is given and answers with a fixed text."""

    def __init__(self, fails: bool = False) -> None:
        self.prompts: list[str] = []
        self._fails = fails

    async def delegate(self, prompt: str) -> ModelDelegationAnswer:
        self.prompts.append(prompt)
        if self._fails:
            raise ModelOnexError(error_code=EnumCoreErrorCode.OPERATION_FAILED, message="no answer")
        return ModelDelegationAnswer(answer="Hello", model="fake-model")


def run_gated(delegation: FakeDelegation, service: str) -> ModelGatedDelegateOutput:
    handler = HandlerGatedDelegate(status=STATUS, delegation=delegation)
    request = ModelGatedDelegateInput(service=service, prompt="say hello in one word")
    return asyncio.run(handler.handle(request))


def test_a_healthy_service_lets_delegation_run() -> None:
    delegation = FakeDelegation()
    out = run_gated(delegation, "billing")
    assert delegation.prompts == ["say hello in one word"]
    assert (out.healthy, out.delegated, out.answer, out.model) == (True, True, "Hello", "fake-model")


def test_a_service_that_is_down_stops_before_delegation_with_a_negative_answer() -> None:
    delegation = FakeDelegation()
    out = run_gated(delegation, "checkout")
    assert delegation.prompts == []
    assert (out.healthy, out.delegated, out.detail) == (False, False, "database unreachable")


def test_a_failed_check_raises_and_delegation_never_starts() -> None:
    delegation = FakeDelegation()
    with pytest.raises(ModelOnexError) as raised:
        run_gated(delegation, "nope")
    assert raised.value.error_code == EnumCoreErrorCode.NOT_FOUND
    assert delegation.prompts == []


def test_a_delegation_that_does_not_complete_fails_the_run() -> None:
    with pytest.raises(ModelOnexError) as raised:
        run_gated(FakeDelegation(fails=True), "billing")
    assert raised.value.error_code == EnumCoreErrorCode.OPERATION_FAILED


def test_an_answer_about_another_service_stops_before_delegation(
    mislabeled_source: AdapterStatusSourceHttp,
) -> None:
    delegation = FakeDelegation()
    handler = HandlerGatedDelegate(status=HandlerStatusCheck(source=mislabeled_source), delegation=delegation)
    request = ModelGatedDelegateInput(service="checkout", prompt="say hello in one word")
    with pytest.raises(ModelOnexError) as raised:
        asyncio.run(handler.handle(request))
    assert raised.value.error_code == EnumCoreErrorCode.OPERATION_FAILED
    assert delegation.prompts == []
