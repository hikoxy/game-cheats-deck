from __future__ import annotations

import json
import ssl
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import error, request
from urllib.parse import urljoin, urlparse

USER_AGENT = "Game-Cheats-Deck/0.1.1 (+SteamOS Decky)"
DEFAULT_CA_BUNDLE_PATHS = (
    Path("/etc/ssl/cert.pem"),
    Path("/etc/ssl/certs/ca-certificates.crt"),
    Path("/etc/ca-certificates/extracted/tls-ca-bundle.pem"),
    Path("/etc/pki/tls/certs/ca-bundle.crt"),
)


@dataclass(frozen=True)
class MirrorConfig:
    base_url: str
    timeout_seconds: int = 15


class MirrorError(RuntimeError):
    pass


MAX_REDIRECTS = 5
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


class _NoRedirectHandler(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open_no_redirect(req: request.Request, timeout: int, **kwargs: Any):
    context = kwargs.get("context")
    handlers: list[Any] = [_NoRedirectHandler()]
    if context is not None:
        handlers.append(request.HTTPSHandler(context=context))
    return request.build_opener(*handlers).open(req, timeout=timeout)


def _open_validated_redirects(
    req: request.Request,
    timeout: int,
    validate_url,
    **kwargs: Any,
):
    current = req
    validate_url(current.full_url)
    visited = {current.full_url}
    for redirects in range(MAX_REDIRECTS + 1):
        try:
            return _open_no_redirect(current, timeout, **kwargs)
        except error.HTTPError as exc:
            if exc.code not in REDIRECT_STATUSES:
                raise
            if redirects >= MAX_REDIRECTS:
                raise ValueError("too many redirects") from exc
            location = exc.headers.get("Location") if exc.headers is not None else None
            if not location:
                raise ValueError("invalid redirect Location") from exc
            next_url = urljoin(current.full_url, location)
            try:
                validate_url(next_url)
            except (TypeError, ValueError) as validation_error:
                raise ValueError("unsupported redirect URL") from validation_error
            if next_url in visited:
                raise ValueError("redirect loop detected") from exc
            visited.add(next_url)
            current = request.Request(
                next_url,
                data=current.data,
                method=current.get_method(),
                headers=dict(current.header_items()),
            )


def _system_ca_bundle() -> Path | None:
    for path in DEFAULT_CA_BUNDLE_PATHS:
        if path.exists() and path.is_file():
            return path
    return None


def _urlopen_kwargs(url: str) -> dict[str, Any]:
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https":
        return {}

    ca_bundle = _system_ca_bundle()
    if not ca_bundle:
        return {}

    return {"context": ssl.create_default_context(cafile=str(ca_bundle))}


class MirrorClient:
    def __init__(self, config: MirrorConfig):
        self.config = config

    def _request(
        self,
        path: str,
        method: str = "GET",
        body: dict[str, Any] | None = None,
        operation: str = "Mirror request",
    ) -> Any:
        if not self.config.base_url:
            raise MirrorError(f"{operation} failed: mirror base URL is not configured")
        url = self.config.base_url.rstrip("/") + path
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        req = request.Request(
            url,
            data=payload,
            method=method,
            headers={
                "content-type": "application/json",
                "user-agent": USER_AGENT,
            },
        )
        try:
            parsed_base = urlparse(self.config.base_url)
            allowed_host = parsed_base.hostname.lower() if parsed_base.hostname else ""

            def validate_redirect(candidate: str) -> None:
                parsed = urlparse(candidate)
                if (
                    parsed.scheme.lower() != "https"
                    or not parsed.hostname
                    or parsed.hostname.lower() != allowed_host
                    or parsed.username is not None
                    or parsed.password is not None
                    or parsed.port not in (None, 443)
                ):
                    raise ValueError("unsupported redirect")

            with _open_validated_redirects(
                req,
                self.config.timeout_seconds,
                validate_redirect,
                **_urlopen_kwargs(url),
            ) as response:
                return json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            raise MirrorError(f"{operation} failed: HTTP {exc.code}") from exc
        except error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            raise MirrorError(f"{operation} failed: {reason}") from exc
        except TimeoutError as exc:
            raise MirrorError(f"{operation} failed: timed out") from exc
        except ValueError as exc:
            raise MirrorError(f"{operation} failed: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise MirrorError(f"{operation} failed: invalid JSON response") from exc

    def fling_index(self) -> dict[str, Any]:
        return self._request("/v1/fling-index", operation="FLiNG index")

    def diagnostics(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "base_url": self.config.base_url,
            "base_url_configured": bool(self.config.base_url),
            "timeout_seconds": self.config.timeout_seconds,
        }
        try:
            results = self.fling_index().get("entries", [])
            data["fling_ping_ok"] = True
            data["fling_ping_results"] = len(results)
        except Exception as exc:
            data["fling_ping_ok"] = False
            data["fling_ping_error"] = str(exc)
        return data

    def fling_download_url(self, entry: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "/v1/fling-download-url",
            "POST",
            {"id": entry.get("id")},
            operation="FLiNG download link",
        )
