from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ModelStatusCheckInput"]


class ModelStatusCheckInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service: str = Field(min_length=1, description="Name of the service to check")
