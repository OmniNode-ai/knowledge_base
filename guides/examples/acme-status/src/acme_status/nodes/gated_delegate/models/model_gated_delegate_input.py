from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelGatedDelegateInput"]


class ModelGatedDelegateInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1, description="Service that must be healthy first")
    prompt: str = Field(min_length=1, description="The task to delegate")
