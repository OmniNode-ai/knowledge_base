import pytest
from acme_status.adapters.adapter_status_source_http import AdapterStatusSourceHttp
from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)
from acme_status.protocols.protocol_status_source import ProtocolStatusSource
from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError

KNOWN = ModelStatusReport(service="billing", state="up")


@pytest.fixture(params=["memory", "http"])
def source(request: pytest.FixtureRequest) -> ProtocolStatusSource:
    if request.param == "memory":
        return AdapterStatusSourceMemory({"billing": KNOWN})
    return request.getfixturevalue("http_source")


def test_satisfies_the_protocol(source: ProtocolStatusSource) -> None:
    assert isinstance(source, ProtocolStatusSource)


def test_known_service_returns_its_report(source: ProtocolStatusSource) -> None:
    assert source.get_status("billing") == KNOWN


def test_unknown_service_raises_not_found(source: ProtocolStatusSource) -> None:
    with pytest.raises(ModelOnexError) as raised:
        source.get_status("nope")
    assert raised.value.error_code == EnumCoreErrorCode.NOT_FOUND


def test_a_base_address_with_a_path_is_accepted() -> None:
    AdapterStatusSourceHttp("https://status.example/api/")


def test_unreachable_source_raises_network_error() -> None:
    dead = AdapterStatusSourceHttp("http://127.0.0.1:9", timeout_seconds=0.5)
    with pytest.raises(ModelOnexError) as raised:
        dead.get_status("billing")
    assert raised.value.error_code == EnumCoreErrorCode.NETWORK_ERROR


def test_an_interrupted_answer_raises_network_error(
    truncated_source: AdapterStatusSourceHttp,
) -> None:
    with pytest.raises(ModelOnexError) as raised:
        truncated_source.get_status("billing")
    assert raised.value.error_code == EnumCoreErrorCode.NETWORK_ERROR


def test_a_report_about_another_service_is_refused_by_the_handler(
    mislabeled_source: ProtocolStatusSource,
) -> None:
    handler = HandlerStatusCheck(source=mislabeled_source)
    with pytest.raises(ModelOnexError) as raised:
        handler.handle(ModelStatusCheckInput(service="checkout"))
    assert raised.value.error_code == EnumCoreErrorCode.OPERATION_FAILED
