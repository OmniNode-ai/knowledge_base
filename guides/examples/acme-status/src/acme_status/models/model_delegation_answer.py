from pydantic import BaseModel, ConfigDict

__all__ = ["ModelDelegationAnswer"]


class ModelDelegationAnswer(BaseModel):
    """What delegation gives back: the answer text and the model that wrote it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    answer: str
    model: str
