from __future__ import annotations

import copy
import secrets
from dataclasses import dataclass
from typing import Any

import httpx

STREMIO_API_BASE = "https://api.strem.io/api"
DEFAULT_CLUTTER_IDS = {
    "com.linvo.stremio.watchhub",
    "org.stremio.watchhub",
    "com.stremio.watchhub",
    "com.linvo.stremiochannels",      # YouTube
    "org.stremio.pubdomainmovies",    # Public Domain Movies
}
DEFAULT_CLUTTER_NAMES = {
    "watchhub",
    "youtube",
    "public domain movies",
}

# Unambiguous characters (no 0/O/1/l/I) for easy typing on TV/Firestick/Apple TV remotes
_UPPER_SAFE = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_LOWER_SAFE = "abcdefghjkmnpqrstuvwxyz"
_DIGIT_SAFE = "23456789"


def generate_tv_friendly_password() -> str:
    """Generate a strong yet TV-remote-friendly password like 'K7m4-P9x2-W5n8'."""
    blocks: list[str] = []
    for _ in range(3):
        block = (
            secrets.choice(_UPPER_SAFE)
            + secrets.choice(_DIGIT_SAFE)
            + secrets.choice(_LOWER_SAFE)
            + secrets.choice(_DIGIT_SAFE)
        )
        blocks.append(block)
    return "-".join(blocks)


class StremioAPIError(Exception):
    """Raised when Stremio API or addon manifest fetch fails."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: int | None = None,
        already_exists: bool = False,
        invalid_credentials: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.already_exists = already_exists
        self.invalid_credentials = invalid_credentials


@dataclass(frozen=True)
class StremioAuthResult:
    auth_key: str
    email: str
    user_id: str | None = None


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/")


def _is_default_clutter(addon: dict[str, Any]) -> bool:
    manifest = addon.get("manifest") if isinstance(addon.get("manifest"), dict) else {}
    addon_id = str(manifest.get("id") or "").strip().lower()
    addon_name = str(manifest.get("name") or "").strip().lower()
    return addon_id in DEFAULT_CLUTTER_IDS or addon_name in DEFAULT_CLUTTER_NAMES


def _is_cinemeta(addon: dict[str, Any]) -> bool:
    manifest = addon.get("manifest") if isinstance(addon.get("manifest"), dict) else {}
    return str(manifest.get("id") or "").strip().lower() == "com.linvo.cinemeta"


def _patch_cinemeta_addon(addon: dict[str, Any]) -> dict[str, Any]:
    """Safely hide Cinemeta's home-screen catalogs & search (Cinebye-style) without deleting Cinemeta."""
    patched = copy.deepcopy(addon)
    manifest = patched.get("manifest")
    if isinstance(manifest, dict):
        manifest["catalogs"] = []
        resources = manifest.get("resources")
        if isinstance(resources, list):
            cleaned_resources = []
            for res in resources:
                if isinstance(res, str) and res == "catalog":
                    continue
                if isinstance(res, dict) and res.get("name") == "catalog":
                    continue
                cleaned_resources.append(res)
            manifest["resources"] = cleaned_resources
    return patched


def _is_metadata_or_catalog_addon(manifest: dict[str, Any]) -> bool:
    """Detect shared catalog/metadata addons (like AIOMetadata) that belong at the top of Stremio."""
    resources = manifest.get("resources")
    if not isinstance(resources, list):
        return False
    names: set[str] = set()
    for res in resources:
        if isinstance(res, str):
            names.add(res)
        elif isinstance(res, dict) and isinstance(res.get("name"), str):
            names.add(res["name"])
    return ("catalog" in names or "meta" in names) and "stream" not in names


def merge_addon_collection(
    existing_addons: list[dict[str, Any]],
    new_entries: list[tuple[str, dict[str, Any]]],
    *,
    remove_watchhub: bool = True,
    patch_cinemeta: bool = False,
) -> list[dict[str, Any]]:
    """Merge new (transportUrl, manifest) entries into an existing Stremio addon collection.

    - Optionally strips default Stremio clutter (WatchHub, YouTube, Public Domain Movies).
    - Optionally patches Cinemeta (hides Cinemeta catalogs/search like Cinebye without deleting it).
    - Places metadata/catalog addons (e.g., AIOMetadata) at the top of the collection.
    - Deduplicates by manifest.id or transportUrl so re-syncing updates in place cleanly.
    """
    incoming_urls = {_normalize_url(url) for url, _ in new_entries}
    incoming_ids = {
        str(manifest.get("id")).strip()
        for _, manifest in new_entries
        if isinstance(manifest, dict) and manifest.get("id")
    }

    preserved: list[dict[str, Any]] = []
    for addon in existing_addons:
        if not isinstance(addon, dict):
            continue
        if remove_watchhub and _is_default_clutter(addon):
            continue
        existing_url = _normalize_url(str(addon.get("transportUrl") or ""))
        manifest = addon.get("manifest") if isinstance(addon.get("manifest"), dict) else {}
        existing_id = str(manifest.get("id") or "").strip()
        if existing_url in incoming_urls or (existing_id and existing_id in incoming_ids):
            continue
        if patch_cinemeta and _is_cinemeta(addon):
            preserved.append(_patch_cinemeta_addon(addon))
        else:
            preserved.append(addon)

    top_entries: list[dict[str, Any]] = []
    bottom_entries: list[dict[str, Any]] = []

    for transport_url, manifest in new_entries:
        entry = {
            "transportUrl": transport_url.strip(),
            "transportName": "",
            "manifest": manifest,
            "flags": {
                "official": False,
                "protected": False,
            },
        }
        if _is_metadata_or_catalog_addon(manifest):
            top_entries.append(entry)
        else:
            bottom_entries.append(entry)

    return top_entries + preserved + bottom_entries


class StremioClient:
    """Async client for Stremio's cloud account & addon collection API (api.strem.io)."""

    def __init__(
        self,
        *,
        api_base: str = STREMIO_API_BASE,
        timeout_seconds: float = 20.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_base = api_base.rstrip("/")
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=True,
            headers={
                "Accept": "application/json",
                "User-Agent": "TorBox-Vendor-Dashboard/1.0",
            },
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _post_api(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._api_base}/{endpoint.lstrip('/')}"
        try:
            response = await self._client.post(url, json=payload)
        except httpx.HTTPError as exc:
            raise StremioAPIError(f"Could not reach Stremio API ({endpoint}): {exc}") from exc

        try:
            body = response.json()
        except ValueError as exc:
            raise StremioAPIError(
                f"Stremio API returned non-JSON response (HTTP {response.status_code}).",
                status_code=response.status_code,
            ) from exc

        if isinstance(body, dict) and body.get("error"):
            err = body["error"]
            if isinstance(err, dict):
                code = err.get("code")
                msg = str(err.get("message") or "Stremio API error")
            else:
                code = None
                msg = str(err)
            lowered = msg.lower()
            already_exists = (
                "already" in lowered
                or "exists" in lowered
                or "taken" in lowered
                or code in {1, 2001}
            )
            invalid_creds = (
                "not found" in lowered
                or "wrong" in lowered
                or "invalid" in lowered
                or "password" in lowered
                or "unauth" in lowered
                or code in {2, 3, 1001}
            )
            raise StremioAPIError(
                f"Stremio {endpoint} failed: {msg}",
                status_code=response.status_code,
                error_code=code if isinstance(code, int) else None,
                already_exists=already_exists,
                invalid_credentials=invalid_creds,
            )

        if response.status_code >= 400:
            raise StremioAPIError(
                f"Stremio {endpoint} failed (HTTP {response.status_code}).",
                status_code=response.status_code,
            )

        result = body.get("result") if isinstance(body, dict) else None
        if not isinstance(result, dict):
            raise StremioAPIError(f"Unexpected Stremio {endpoint} response shape.")
        return result

    async def register(self, email: str, password: str) -> StremioAuthResult:
        result = await self._post_api(
            "register",
            {
                "type": "Register",
                "email": email.strip().lower(),
                "password": password,
                "gdpr_consent": {
                    "marketing": False,
                    "privacy": True,
                    "tos": True,
                    "from": "web",
                },
            },
        )
        auth_key = result.get("authKey")
        if not auth_key:
            raise StremioAPIError("Stremio register response did not include authKey.")
        user = result.get("user") if isinstance(result.get("user"), dict) else {}
        return StremioAuthResult(
            auth_key=str(auth_key),
            email=str(user.get("email") or email.strip().lower()),
            user_id=str(user.get("_id")) if user.get("_id") else None,
        )

    async def login(self, email: str, password: str) -> StremioAuthResult:
        result = await self._post_api(
            "login",
            {
                "type": "Login",
                "email": email.strip().lower(),
                "password": password,
                "facebook": False,
            },
        )
        auth_key = result.get("authKey")
        if not auth_key:
            raise StremioAPIError("Stremio login response did not include authKey.")
        user = result.get("user") if isinstance(result.get("user"), dict) else {}
        return StremioAuthResult(
            auth_key=str(auth_key),
            email=str(user.get("email") or email.strip().lower()),
            user_id=str(user.get("_id")) if user.get("_id") else None,
        )

    async def get_addon_collection(self, auth_key: str) -> list[dict[str, Any]]:
        result = await self._post_api(
            "addonCollectionGet",
            {
                "type": "AddonCollectionGet",
                "authKey": auth_key,
                "update": True,
            },
        )
        addons = result.get("addons")
        return addons if isinstance(addons, list) else []

    async def set_addon_collection(self, auth_key: str, addons: list[dict[str, Any]]) -> None:
        result = await self._post_api(
            "addonCollectionSet",
            {
                "type": "AddonCollectionSet",
                "authKey": auth_key,
                "addons": addons,
            },
        )
        if result.get("success") is False:
            raise StremioAPIError("Stremio addonCollectionSet returned success=false.")

    async def fetch_manifest(self, manifest_url: str) -> dict[str, Any]:
        http_url = manifest_url.strip()
        if http_url.startswith("stremio://"):
            http_url = "https://" + http_url[len("stremio://") :]
        try:
            response = await self._client.get(http_url)
        except httpx.HTTPError as exc:
            raise StremioAPIError(f"Could not fetch addon manifest ({http_url}): {exc}") from exc

        if response.status_code >= 400:
            raise StremioAPIError(
                f"Addon manifest fetch failed (HTTP {response.status_code}) for {http_url}.",
                status_code=response.status_code,
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise StremioAPIError(f"Addon manifest is not valid JSON ({http_url}).") from exc

        if not isinstance(data, dict) or not data.get("id") or not data.get("name"):
            raise StremioAPIError(
                f"Addon manifest at {http_url} is missing required 'id' or 'name' fields."
            )
        return data
