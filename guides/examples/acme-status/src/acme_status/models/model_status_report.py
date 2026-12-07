from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelStatusReport"]


class ModelStatusReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1)
    state: Literal["up", "degraded", "down"]
    detail: str = ""
