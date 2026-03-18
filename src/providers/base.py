"""Base provider class for all data providers."""

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_USER_AGENT = "FinanceTracker/0.1"

# Module-level shared client — created lazily on first use.
# Reusing a single AsyncClient enables connection pooling across all providers.
_shared_client: httpx.AsyncClient | None = None


def _get_shared_client() -> httpx.AsyncClient:
    """Return the module-level shared httpx.AsyncClient, creating it lazily.

    Returns:
        The shared AsyncClient instance.
    """
    global _shared_client  # noqa: PLW0603
    if _shared_client is None or _shared_client.is_closed:
        _shared_client = httpx.AsyncClient(
            timeout=15.0,
            follow_redirects=True,
            headers={"User-Agent": _USER_AGENT},
        )
    return _shared_client


class BaseProvider:
    """Base class for all data providers.

    Subclasses define BASE_URL and SOURCE_NAME, then call _get() for
    all outbound HTTP requests. All failures are caught and logged —
    callers receive None rather than exceptions.
    """

    BASE_URL: str = ""
    SOURCE_NAME: str = ""

    async def _get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 15.0,
    ) -> dict[str, Any] | list[Any] | None:
        """Make a GET request with error handling and a default User-Agent.

        Uses the module-level shared client for connection pooling. Response
        processing happens inside the request context so the response body is
        always available before the connection is reused.

        Args:
            url: Absolute URL to fetch.
            params: Optional query parameters.
            headers: Optional extra HTTP headers. User-Agent is always injected.
            timeout: Request timeout in seconds. Defaults to 15.

        Returns:
            Parsed JSON body (dict or list) on HTTP 200, otherwise None.
        """
        merged_headers: dict[str, str] = {"User-Agent": _USER_AGENT}
        if headers:
            merged_headers.update(headers)

        client = _get_shared_client()

        try:
            response = await client.get(
                url,
                params=params,
                headers=merged_headers,
                timeout=timeout,
            )

            if response.status_code == 429:
                logger.warning(
                    "[%s] Rate limited (429) fetching %s",
                    self.SOURCE_NAME or self.__class__.__name__,
                    url,
                )
                return None

            if response.status_code != 200:
                logger.warning(
                    "[%s] Non-200 response %s from %s",
                    self.SOURCE_NAME or self.__class__.__name__,
                    response.status_code,
                    url,
                )
                return None

            result: dict[str, Any] | list[Any] = response.json()
            return result

        except httpx.TimeoutException:
            logger.warning(
                "[%s] Timeout fetching %s",
                self.SOURCE_NAME or self.__class__.__name__,
                url,
            )
            return None
        except httpx.RequestError as exc:
            logger.warning(
                "[%s] Request error fetching %s: %s",
                self.SOURCE_NAME or self.__class__.__name__,
                url,
                exc,
            )
            return None
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "[%s] Unexpected error fetching %s: %s",
                self.SOURCE_NAME or self.__class__.__name__,
                url,
                exc,
            )
            return None

    async def _get_text(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 15.0,
    ) -> str | None:
        """Make a GET request and return the raw response text.

        Useful for CSV or plain-text endpoints. Follows the same error
        handling contract as _get().

        Args:
            url: Absolute URL to fetch.
            params: Optional query parameters.
            headers: Optional extra HTTP headers.
            timeout: Request timeout in seconds.

        Returns:
            Response text on HTTP 200, otherwise None.
        """
        merged_headers: dict[str, str] = {"User-Agent": _USER_AGENT}
        if headers:
            merged_headers.update(headers)

        client = _get_shared_client()

        try:
            response = await client.get(
                url,
                params=params,
                headers=merged_headers,
                timeout=timeout,
            )

            if response.status_code == 429:
                logger.warning(
                    "[%s] Rate limited (429) fetching %s",
                    self.SOURCE_NAME or self.__class__.__name__,
                    url,
                )
                return None

            if response.status_code != 200:
                logger.warning(
                    "[%s] Non-200 response %s from %s",
                    self.SOURCE_NAME or self.__class__.__name__,
                    response.status_code,
                    url,
                )
                return None

            return response.text

        except httpx.TimeoutException:
            logger.warning(
                "[%s] Timeout fetching %s",
                self.SOURCE_NAME or self.__class__.__name__,
                url,
            )
            return None
        except httpx.RequestError as exc:
            logger.warning(
                "[%s] Request error fetching %s: %s",
                self.SOURCE_NAME or self.__class__.__name__,
                url,
                exc,
            )
            return None
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "[%s] Unexpected error fetching %s: %s",
                self.SOURCE_NAME or self.__class__.__name__,
                url,
                exc,
            )
            return None
