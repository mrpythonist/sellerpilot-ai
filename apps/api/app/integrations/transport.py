"""Provider transport.

An adapter talks to its provider through a transport with one method,
request(). In production the transport is an httpx client pointed at
the official API base URL. In tests it is a fake transport that
returns fixture payloads and records every call, so the same adapter
code is exercised in both cases. See docs/decisions/0003.
"""

from typing import Any, Protocol


class TransportResponse:
    def __init__(self, status_code: int, payload: Any, headers: dict | None = None, text: str | None = None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.text = text if text is not None else str(payload)

    def json(self) -> Any:
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class Transport(Protocol):
    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict | None = None,
        params: dict | None = None,
        json_body: Any = None,
        data: dict | None = None,
        timeout_seconds: float = 30.0,
    ) -> TransportResponse: ...


class HttpxTransport:
    """Production transport backed by httpx.

    trust_env is False on purpose: httpx reads proxy settings from
    the environment, and a malformed proxy variable (for example a
    no_proxy entry it cannot parse) would crash adapter construction
    before any request is made. A deployment that needs a proxy must
    configure it explicitly; that is not a Phase 2 item.
    """

    def __init__(self):
        import httpx

        self._client = httpx.Client(timeout=30.0, follow_redirects=False, trust_env=False)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict | None = None,
        params: dict | None = None,
        json_body: Any = None,
        data: dict | None = None,
        timeout_seconds: float = 30.0,
    ) -> TransportResponse:
        response = self._client.request(
            method, url, headers=headers, params=params, json=json_body, data=data, timeout=timeout_seconds
        )
        try:
            payload: Any = response.json()
        except Exception:
            payload = response.text
        return TransportResponse(response.status_code, payload, dict(response.headers), response.text)

    def close(self) -> None:
        self._client.close()
