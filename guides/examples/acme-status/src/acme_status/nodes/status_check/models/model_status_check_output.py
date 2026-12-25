from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelStatusCheckOutput"]


class ModelStatusCheckOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1)
    state: Literal["up", "degraded", "down"]
    healthy: bool = Field(description="True only when the state is up")
    detail: str = ""
