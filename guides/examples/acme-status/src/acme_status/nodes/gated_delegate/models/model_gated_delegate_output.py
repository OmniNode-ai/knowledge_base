from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelGatedDelegateOutput"]


class ModelGatedDelegateOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1)
    healthy: bool = Field(description="The status check's answer")
    detail: str = ""
    delegated: bool = Field(description="True only when delegation ran")
    answer: str = ""
    model: str = ""
