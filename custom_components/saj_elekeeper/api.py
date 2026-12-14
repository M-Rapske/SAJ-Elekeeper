from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from functools import partial
import json
import logging
import re
from time import time
from typing import Any
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7
import httpx

from homeassistant.core import HomeAssistant

from .const import DEFAULT_REGION, REGION_BASE_URLS

_LOGIN_PATH = "/api/v2/sys/user/login"
_API_PATH_PREFIXES = ("", "/dev-api")
_PLANT_LIST_PATHS = (
    "/api/v2/monitor/plant/userPlantPage",
    "/api/v2/monitor/plant/userSimplePlantList",
)
_PASSWORD_KEY = bytes.fromhex("ec1840a7c53cf0709eb784be480379b6")
_LOGIN_REQUIRED_API_CODE = 10002
_CREDENTIAL_ERROR_CODES: frozenset[str] = frozenset()
_CREDENTIAL_ERROR_MESSAGE = re.compile(
    r"passw|pwd|credential|account|user ?name|user not|not exist|does not exist|"
    r"incorrect|wrong|invalid user|locked|disabled|frozen|密码|账号|帐号|用户",
    re.IGNORECASE,
)
_LOGGER = logging.getLogger(__name__)
_PORTAL_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "Chrome/141.0.0.0 Safari/537.36"
)


class ElekeeperInvalidResponseError(RuntimeError):
    pass


class ElekeeperApiError(RuntimeError):

    def __init__(self, code: int | str | None, message: str, payload: Mapping[str, Any]):
        self.code = code
        self.payload = payload
        super().__init__(f"Elekeeper API error {code}: {message}")


class ElekeeperAuthenticationError(ElekeeperApiError):
    pass


@dataclass(frozen=True)
class ElekeeperPlant:

    uid: str
    name: str | None = None


class ElekeeperV2Client:

    def __init__(self, *, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.language = "en"
        self.token: str | None = None
        self.refresh_token: str | None = None
        self.org_code: str | None = None
        self.api_path_prefix = ""
        self._client = httpx.AsyncClient(timeout=30, follow_redirects=True)

    async def aclose(self) -> None:
        await self._client.aclose()


async def async_create_client(
    hass: HomeAssistant, *, region: str = DEFAULT_REGION
) -> ElekeeperV2Client:
    base_url = REGION_BASE_URLS.get(region, REGION_BASE_URLS[DEFAULT_REGION])
    return await hass.async_add_executor_job(
        partial(ElekeeperV2Client, base_url=base_url)
    )


def _encrypt_password(password: str) -> str:
    padder = PKCS7(algorithms.AES.block_size).padder()
    padded = padder.update(password.encode("utf-8")) + padder.finalize()
    encryptor = Cipher(algorithms.AES(_PASSWORD_KEY), modes.ECB()).encryptor()
    return (encryptor.update(padded) + encryptor.finalize()).hex()


def _metadata(client: ElekeeperV2Client) -> tuple[dict[str, Any], dict[str, str]]:
    timestamp = int(time() * 1000)
    payload = {
        "appProjectName": "elekeeper",
        "clientDate": date.today().isoformat(),
        "lang": client.language,
        "timeStamp": timestamp,
        "clientId": "esolar-monitor-admin",
        "clientCode": "organization",
        "themeColor": "light",
    }
    headers = {
        "Content-Type": "application/json;charset=utf-8",
        "User-Agent": _PORTAL_USER_AGENT,
        "Content-Language": "zh_CN",
        "lang": client.language,
        "X-App-Project-Name": "elekeeper",
        "X-Client-Date": payload["clientDate"],
        "X-Lang": client.language,
        "X-Timestamp": str(timestamp),
        "X-Client-Code": "organization",
        "X-Theme-Color": "light",
        "X-Trace-Id": uuid4().hex[:16],
    }
    return payload, headers


async def _async_post(
    client: ElekeeperV2Client,
    path: str,
    data: Mapping[str, Any],
    *,
    authenticated: bool,
    org_code: str | None = None,
) -> Mapping[str, Any]:
    if authenticated and not client.token:
        raise ElekeeperAuthenticationError(
            _LOGIN_REQUIRED_API_CODE, "Login is required", {}
        )

    metadata, headers = _metadata(client)
    payload = {**data, **metadata}
    if client.token:
        headers["Authorization"] = f"Bearer {client.token}"
    if org_code:
        headers["X-Org-Code"] = org_code

    async def request(path_prefix: str) -> httpx.Response:
        return await client._client.post(
            f"{client.base_url}{path_prefix}{path}", json=payload, headers=headers
        )

    response = await request(client.api_path_prefix)
    if response.status_code == 404:
        fallback_prefix = next(
            (
                prefix
                for prefix in _API_PATH_PREFIXES
                if prefix != client.api_path_prefix
            ),
            None,
        )
        if fallback_prefix is not None:
            fallback_response = await request(fallback_prefix)
            if fallback_response.status_code != 404:
                client.api_path_prefix = fallback_prefix
            response = fallback_response
    if response.status_code in (401, 403):
        raise ElekeeperAuthenticationError(response.status_code, "Access denied", {})
    response.raise_for_status()
    try:
        envelope = response.json()
    except json.JSONDecodeError as err:
        content_type = response.headers.get("content-type", "unknown")
        raise ElekeeperInvalidResponseError(
            "Elekeeper returned a non-JSON response "
            f"(HTTP {response.status_code}, Content-Type {content_type})"
        ) from err
    if not isinstance(envelope, Mapping):
        raise ElekeeperInvalidResponseError(
            "Elekeeper returned a JSON response with an unexpected structure"
        )

    error_code = envelope.get("errCode", 0)
    if error_code not in (0, "0", None):
        error_type = (
            ElekeeperAuthenticationError
            if str(error_code) == str(_LOGIN_REQUIRED_API_CODE)
            else ElekeeperApiError
        )
        raise error_type(
            error_code, str(envelope.get("errMsg", "Unknown error")), envelope
        )
    return envelope


def _is_rejected_credentials(error: ElekeeperApiError) -> bool:
    if error.code in (401, 403):
        return True
    if str(error.code) in _CREDENTIAL_ERROR_CODES:
        return True
    if str(error.code) == str(_LOGIN_REQUIRED_API_CODE):
        return False
    message = str(error.payload.get("errMsg") or "") if error.payload else ""
    return bool(message and _CREDENTIAL_ERROR_MESSAGE.search(message))


async def async_authenticate_v2(
    client: ElekeeperV2Client, username: str, password: str
) -> None:
    try:
        envelope = await _async_post(
            client,
            _LOGIN_PATH,
            {
                "username": username,
                "password": _encrypt_password(password),
                "loginType": 1,
            },
            authenticated=False,
        )
    except ElekeeperApiError as err:
        rejected = _is_rejected_credentials(err)
        _LOGGER.warning(
            "Elekeeper login failed: code=%s message=%r treated_as=%s",
            err.code,
            (err.payload or {}).get("errMsg"),
            "invalid_credentials" if rejected else "temporary_error",
        )
        if rejected:
            raise ElekeeperAuthenticationError(err.code, str(err), err.payload) from err
        raise ElekeeperApiError(err.code, str(err), err.payload) from err

    data = envelope.get("data")
    if not isinstance(data, Mapping) or not isinstance(data.get("token"), str):
        raise ElekeeperInvalidResponseError("Elekeeper did not return an access token")
    client.token = data["token"]
    refresh_token = data.get("refreshToken")
    client.refresh_token = refresh_token if isinstance(refresh_token, str) else None
    user_info = data.get("userInfo")
    org_code = data.get("orgCode")
    if not isinstance(org_code, str) and isinstance(user_info, Mapping):
        org_code = user_info.get("orgCode")
    client.org_code = org_code if isinstance(org_code, str) else None


async def async_list_plants_v2(
    client: ElekeeperV2Client,
) -> list[ElekeeperPlant]:
    last_error: ElekeeperApiError | None = None
    for path in _PLANT_LIST_PATHS:
        try:
            envelope = await _async_post(
                client,
                path,
                {"pageNo": 1, "pageSize": 100},
                authenticated=True,
            )
        except ElekeeperApiError as err:
            last_error = err
            continue

        response_data = envelope.get("data")
        if isinstance(response_data, Mapping):
            rows = next(
                (
                    response_data.get(key)
                    for key in ("list", "records", "plantList")
                    if isinstance(response_data.get(key), list)
                ),
                [],
            )
        else:
            rows = response_data
        if not isinstance(rows, list):
            continue

        plants = [
            ElekeeperPlant(
                uid=str(row["plantUid"]),
                name=(
                    str(row["plantName"])
                    if row.get("plantName") not in (None, "")
                    else None
                ),
            )
            for row in rows
            if isinstance(row, Mapping) and row.get("plantUid") not in (None, "")
        ]
        if plants:
            return plants

    if last_error is not None:
        raise last_error
    return []


async def async_post_v2(
    client: ElekeeperV2Client,
    path: str,
    data: Mapping[str, Any],
    *,
    org_code: str | None = None,
) -> dict[str, Any]:
    envelope = await _async_post(
        client, path, data, authenticated=True, org_code=org_code
    )
    response_data = envelope.get("data")
    if response_data is None:
        return {}
    if not isinstance(response_data, Mapping):
        raise ElekeeperInvalidResponseError(
            "Elekeeper returned API data with an unexpected structure"
        )
    return dict(response_data)
