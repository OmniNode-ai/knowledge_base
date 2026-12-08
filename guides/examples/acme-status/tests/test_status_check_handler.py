import pytest
from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

SOURCE = AdapterStatusSourceMemory(
    {
        "billing": ModelStatusReport(service="billing", state="up"),
        "checkout": ModelStatusReport(service="checkout", state="down", detail="database unreachable"),
    }
)


def test_billing_up_is_healthy() -> None:
    out = HandlerStatusCheck(source=SOURCE).handle(ModelStatusCheckInput(service="billing"))
    assert (out.state, out.healthy) == ("up", True)


def test_a_service_that_is_down_is_a_successful_check_with_a_negative_answer() -> None:
    out = HandlerStatusCheck(source=SOURCE).handle(ModelStatusCheckInput(service="checkout"))
    assert (out.state, out.healthy) == ("down", False)


def test_an_unknown_service_is_a_failed_check() -> None:
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck(source=SOURCE).handle(ModelStatusCheckInput(service="nope"))
    assert raised.value.error_code == EnumCoreErrorCode.NOT_FOUND


def test_an_unreachable_status_service_is_a_failed_check(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACME_STATUS_URL", "http://127.0.0.1:9")
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck().handle(ModelStatusCheckInput(service="billing"))
    assert raised.value.error_code == EnumCoreErrorCode.NETWORK_ERROR


def test_a_missing_address_is_a_configuration_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ACME_STATUS_URL", raising=False)
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck()
    assert raised.value.error_code == EnumCoreErrorCode.CONFIGURATION_ERROR


MALFORMED_ADDRESSES = [
    "status.internal",
    "http://:8765",
    "http://[::1",
    "http://status.internal:port",
    "http://status.internal/api?region=west",
    "http://status.internal/api#top",
]


@pytest.mark.parametrize("address", MALFORMED_ADDRESSES)
def test_a_malformed_address_is_a_configuration_error(monkeypatch: pytest.MonkeyPatch, address: str) -> None:
    monkeypatch.setenv("ACME_STATUS_URL", address)
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck()
    assert raised.value.error_code == EnumCoreErrorCode.CONFIGURATION_ERROR


def test_a_malformed_address_is_not_repeated_in_the_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACME_STATUS_URL", "http://user:made-up-token@:8765")
    with pytest.raises(ModelOnexError) as raised:
        HandlerStatusCheck()
    assert "made-up-token" not in str(raised.value)
    assert "made-up-token" not in str(raised.value.context)


def test_an_empty_service_name_is_rejected_by_the_model() -> None:
    with pytest.raises(ValueError):
        ModelStatusCheckInput(service="")
