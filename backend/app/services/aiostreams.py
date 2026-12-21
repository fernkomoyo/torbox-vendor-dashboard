from __future__ import annotations

import base64
import copy
import secrets
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx


class AIOStreamsAPIError(RuntimeError):
    """Raised when an AIOStreams v2 instance rejects or fails a request."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        self.status_code = status_code
        super().__init__(message)


@dataclass(slots=True)
class AIOStreamsProfile:
    instance_url: str
    uuid: str
    password: str
    encrypted_password: str
    manifest_url: str
    stremio_deep_link: str


def normalize_instance_url(url: str) -> str:
    """
    Normalize any pasted AIOStreams URL to its instance root.
    Examples:
      https://aiostreamsfortheweebs.midnightignite.me/stremio/configure -> https://aiostreamsfortheweebs.midnightignite.me
      https://aiostreamsfortheweebs.midnightignite.me/stremio/          -> https://aiostreamsfortheweebs.midnightignite.me
    """
    cleaned = url.strip().rstrip("/")
    for suffix in ("/stremio/configure", "/configure", "/stremio"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].rstrip("/")
    return cleaned


def build_aiostreams_manifest_urls(
    instance_url: str, uuid: str, encrypted_password: str
) -> tuple[str, str]:
    base = normalize_instance_url(instance_url)
    encoded_pw = quote(encrypted_password, safe="")
    manifest_url = f"{base}/stremio/{uuid}/{encoded_pw}/manifest.json"
    if manifest_url.startswith("https://"):
        deep_link = "stremio://" + manifest_url[len("https://") :]
    elif manifest_url.startswith("http://"):
        deep_link = "stremio://" + manifest_url[len("http://") :]
    else:
        deep_link = f"stremio://{manifest_url}"
    return manifest_url, deep_link


def _replace_token_placeholders(obj: Any, api_token: str) -> Any:
    if isinstance(obj, str):
        return obj.replace("{api_token}", api_token) if "{api_token}" in obj else obj
    if isinstance(obj, list):
        return [_replace_token_placeholders(item, api_token) for item in obj]
    if isinstance(obj, dict):
        return {k: _replace_token_placeholders(v, api_token) for k, v in obj.items()}
    return obj


def inject_torbox_api_key(config_json: dict[str, Any], api_token: str) -> dict[str, Any]:
    """
    Return a deep copy of an exported AIOStreams v2 JSON config with the customer's
    TorBox API key injected into services[id="torbox"].credentials.apiKey.
    """
    prepared = _replace_token_placeholders(copy.deepcopy(config_json), api_token)
    services = prepared.get("services")
    if not isinstance(services, list):
        services = []
        prepared["services"] = services

    torbox_found = False
    for svc in services:
        if isinstance(svc, dict) and str(svc.get("id", "")).lower() == "torbox":
            svc["enabled"] = True
            creds = svc.get("credentials")
            if not isinstance(creds, dict):
                creds = {}
            creds["apiKey"] = api_token
            svc["credentials"] = creds
            torbox_found = True
            break

    if not torbox_found:
        services.insert(
            0,
            {
                "id": "torbox",
                "enabled": True,
                "credentials": {"apiKey": api_token},
            },
        )

    return prepared


def summarize_aiostreams_config(config_json: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(config_json, dict):
        return None
    presets = config_json.get("presets") or []
    enabled_addons: list[str] = []
    if isinstance(presets, list):
        for preset in presets:
            if isinstance(preset, dict) and preset.get("enabled", True):
                opts = preset.get("options") or {}
                name = (
                    opts.get("name") if isinstance(opts, dict) else None
                ) or preset.get("type") or "Addon"
                enabled_addons.append(str(name))

    services = config_json.get("services") or []
    has_torbox = any(
        isinstance(svc, dict) and str(svc.get("id", "")).lower() == "torbox"
        for svc in services
    )
    return {
        "addon_name": str(config_json.get("addonName") or "AIOStreams"),
        "enabled_addon_count": len(enabled_addons),
        "enabled_addons": enabled_addons[:12],
        "has_torbox_service": has_torbox,
    }


def _basic_auth_header(uuid: str, password: str) -> dict[str, str]:
    raw = f"{uuid}:{password}".encode("utf-8")
    encoded = base64.b64encode(raw).decode("ascii")
    return {"Authorization": f"Basic {encoded}"}


class AIOStreamsClient:
    """Async client for AIOStreams v2 /api/v1/user lifecycle endpoints."""

    def __init__(self, http_client: httpx.AsyncClient | None = None, timeout: float = 25.0) -> None:
        self._external_client = http_client is not None
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
        )

    async def aclose(self) -> None:
        if not self._external_client:
            await self._client.aclose()

    async def create_user(
        self,
        instance_url: str,
        *,
        config_json: dict[str, Any],
        torbox_api_token: str,
        password: str | None = None,
    ) -> AIOStreamsProfile:
        base = normalize_instance_url(instance_url)
        user_password = password or secrets.token_urlsafe(18)
        payload = {
            "config": inject_torbox_api_key(config_json, torbox_api_token),
            "password": user_password,
        }

        try:
            response = await self._client.post(f"{base}/api/v1/user", json=payload)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise AIOStreamsAPIError(
                f"Could not reach AIOStreams instance at {base}: {exc}", status_code=502
            ) from exc

        data = self._parse_response(response, action="create AIOStreams user")
        uuid_val = data.get("uuid")
        enc_pw = data.get("encryptedPassword")
        if not uuid_val or not enc_pw:
            raise AIOStreamsAPIError(
                "AIOStreams response did not include uuid and encryptedPassword.",
                status_code=502,
            )

        manifest_url, deep_link = build_aiostreams_manifest_urls(base, str(uuid_val), str(enc_pw))
        return AIOStreamsProfile(
            instance_url=base,
            uuid=str(uuid_val),
            password=user_password,
            encrypted_password=str(enc_pw),
            manifest_url=manifest_url,
            stremio_deep_link=deep_link,
        )

    async def update_user(
        self,
        instance_url: str,
        *,
        uuid: str,
        password: str,
        config_json: dict[str, Any],
        torbox_api_token: str,
    ) -> dict[str, Any]:
        base = normalize_instance_url(instance_url)
        payload = {"config": inject_torbox_api_key(config_json, torbox_api_token)}

        try:
            response = await self._client.put(
                f"{base}/api/v1/user",
                json=payload,
                headers=_basic_auth_header(uuid, password),
            )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise AIOStreamsAPIError(
                f"Could not reach AIOStreams instance at {base}: {exc}", status_code=502
            ) from exc

        return self._parse_response(response, action="update AIOStreams user")

    async def delete_user(
        self,
        instance_url: str,
        *,
        uuid: str,
        password: str,
    ) -> None:
        base = normalize_instance_url(instance_url)
        try:
            response = await self._client.delete(
                f"{base}/api/v1/user",
                headers=_basic_auth_header(uuid, password),
            )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise AIOStreamsAPIError(
                f"Could not reach AIOStreams instance at {base}: {exc}", status_code=502
            ) from exc

        if response.status_code == 404:
            return
        self._parse_response(response, action="delete AIOStreams user")

    @staticmethod
    def _parse_response(response: httpx.Response, *, action: str) -> dict[str, Any]:
        try:
            body = response.json()
        except ValueError as exc:
            raise AIOStreamsAPIError(
                f"Failed to {action}: AIOStreams returned HTTP {response.status_code} (non-JSON).",
                status_code=response.status_code,
            ) from exc

        if response.status_code >= 400 or (isinstance(body, dict) and body.get("success") is False):
            err_obj = body.get("error") if isinstance(body, dict) else None
            err_msg = (
                err_obj.get("message")
                if isinstance(err_obj, dict) and err_obj.get("message")
                else body.get("detail")
                if isinstance(body, dict) and body.get("detail")
                else f"HTTP {response.status_code}"
            )
            raise AIOStreamsAPIError(
                f"Failed to {action}: {err_msg}",
                status_code=response.status_code,
            )

        data = body.get("data") if isinstance(body, dict) else body
        return data if isinstance(data, dict) else {}
