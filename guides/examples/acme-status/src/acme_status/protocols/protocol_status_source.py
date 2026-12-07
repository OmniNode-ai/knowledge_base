from typing import Protocol, runtime_checkable

from acme_status.models.model_status_report import ModelStatusReport

__all__ = ["ProtocolStatusSource"]


@runtime_checkable
class ProtocolStatusSource(Protocol):
    """Ask a status service how one named service is doing.

    An implementation raises ModelOnexError and nothing else:
    NOT_FOUND when the source has never heard of the service,
    NETWORK_ERROR when the source cannot be reached and
    OPERATION_FAILED when it answers with something unusable, or with a report
    about a different service than the one asked about.
    """

    def get_status(self, service: str) -> ModelStatusReport:
        """Return the current status of ``service``."""
        ...
