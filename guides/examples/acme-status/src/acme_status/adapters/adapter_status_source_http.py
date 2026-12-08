import http.client
import json
import urllib.error
import urllib.parse
import urllib.request

from omnibase_core.enums.enum_core_error_code import EnumCoreErrorCode
from omnibase_core.errors.model_onex_error import ModelOnexError
from pydantic import ValidationError

from acme_status.models.model_status_report import ModelStatusReport

__all__ = ["AdapterStatusSourceHttp"]


def _is_http_address(base_url: str) -> bool:
    """True for http://host[:port][/path] or the https form, with no query string or fragment."""
    try:
        address = urllib.parse.urlsplit(base_url)
        has_host = address.scheme in ("http", "https") and bool(address.hostname) and address.port != 0
    except ValueError:
        # An unclosed IPv6 bracket, or a port that is not a number in range.
        return False
    # The service path is added after the base, so a query string or fragment would swallow it.
    return has_host and "?" not in base_url and "#" not in base_url


class AdapterStatusSourceHttp:
    """GET <base_url>/status/<service>"""

    def __init__(self, base_url: str, timeout_seconds: float = 5.0) -> None:
        if not _is_http_address(base_url):
            # Caught here, a mistyped address is a setup error. Left alone, urllib raises a bare ValueError.
            # The address is not repeated in the error, because an address can carry a credential.
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.CONFIGURATION_ERROR,
                message="the status URL must look like http://host[:port][/path], with no query string or fragment",
            )
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds

    def get_status(self, service: str) -> ModelStatusReport:
        url = f"{self._base_url}/status/{urllib.parse.quote(service, safe='')}"
        try:
            with urllib.request.urlopen(url, timeout=self._timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise ModelOnexError(
                    error_code=EnumCoreErrorCode.NOT_FOUND,
                    message="the status source does not know this service",
                    service=service,
                ) from exc
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.OPERATION_FAILED,
                message="the status source answered with an error",
                service=service,
                http_status=exc.code,
            ) from exc
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.NETWORK_ERROR,
                message="the status source cannot be reached",
                service=service,
            ) from exc
        try:
            report = ModelStatusReport.model_validate(json.loads(body))
        except (ValueError, ValidationError) as exc:
            raise ModelOnexError(
                error_code=EnumCoreErrorCode.OPERATION_FAILED,
                message="the status source answered with something unusable",
                service=service,
            ) from exc
        return report
