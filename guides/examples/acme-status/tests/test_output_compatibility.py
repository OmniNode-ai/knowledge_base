from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from acme_status.adapters.adapter_status_source_memory import AdapterStatusSourceMemory
from acme_status.models.model_status_report import ModelStatusReport
from acme_status.nodes.status_check.handlers.handler_status_check import (
    HandlerStatusCheck,
)
from acme_status.nodes.status_check.models.model_status_check_input import (
    ModelStatusCheckInput,
)


class ModelOutputAsTheOldConsumerReadsIt(BaseModel):
    """The 0.1.0 output model, as a consumer that has not upgraded still holds it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str
    state: Literal["up", "degraded", "down"]
    healthy: bool
    detail: str = ""


def _current_output() -> dict[str, object]:
    source = AdapterStatusSourceMemory({"billing": ModelStatusReport(service="billing", state="up")})
    out = HandlerStatusCheck(source=source).handle(ModelStatusCheckInput(service="billing"))
    return out.model_dump()


def test_the_current_output_is_readable_by_the_old_consumer() -> None:
    ModelOutputAsTheOldConsumerReadsIt.model_validate(_current_output())


def test_an_added_output_field_is_refused_by_the_old_consumer() -> None:
    with pytest.raises(ValidationError):
        ModelOutputAsTheOldConsumerReadsIt.model_validate({**_current_output(), "checked_at": "2026-12-07T00:00:00Z"})
