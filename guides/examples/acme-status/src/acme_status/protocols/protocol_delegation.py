from typing import Protocol, runtime_checkable

from acme_status.models.model_delegation_answer import ModelDelegationAnswer

__all__ = ["ProtocolDelegation"]


@runtime_checkable
class ProtocolDelegation(Protocol):
    """Hand one task to the existing delegation workflow and wait for its answer.

    An implementation returns the answer, or raises ModelOnexError when the
    delegation does not complete.
    """

    async def delegate(self, prompt: str) -> ModelDelegationAnswer:
        """Run ``prompt`` through delegation."""
        ...
