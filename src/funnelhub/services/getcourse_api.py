from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, cast

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from funnelhub.config import Settings
from funnelhub.db.models import Lead, LeadContact, LeadExternalId
from funnelhub.services.getcourse_webhook import (
    ingest_getcourse_webhook,
    normalize_email,
    normalize_phone,
)

logger = logging.getLogger(__name__)
httpx_logger = logging.getLogger("httpx")
AISU_CONSULTATION_FORM_URL = "https://school.aisukam.ru/pl/lite/block-public/process-html?id=2119330684"
AISU_CONSULTATION_FORM_HELPER_ID = "131449469ffa9c60a761"


GETCOURSE_EXPORT_RATE_LIMIT_MARKERS = (
    "слишком много запросов",
    "уже запущен один экспорт",
    "too many requests",
    "already running",
)


class GetCourseExportRateLimitError(RuntimeError):
    """Raised when GetCourse Export API rejects a request due to rate limit or active export."""


class GetCourseExportTimeoutError(RuntimeError):
    """Raised when GetCourse Export API does not finish export within poll attempts."""


def _is_getcourse_rate_limit_message(message: str) -> bool:
    normalized = message.casefold()
    return any(marker in normalized for marker in GETCOURSE_EXPORT_RATE_LIMIT_MARKERS)


@dataclass(frozen=True)
class GetCourseProfileEnrichmentResult:
    attempted: bool
    updated: bool
    reason: str | None = None


async def enrich_lead_from_getcourse_api(
    *,
    session: AsyncSession,
    settings: Settings,
    lead_id: Any,
    http_client: httpx.AsyncClient | None = None,
) -> GetCourseProfileEnrichmentResult:
    if not is_getcourse_api_configured(settings):
        return GetCourseProfileEnrichmentResult(attempted=False, updated=False)

    lead = await session.get(Lead, lead_id)
    if lead is None:
        return GetCourseProfileEnrichmentResult(
            attempted=False,
            updated=False,
            reason="lead_not_found",
        )
    if await lead_has_getcourse_vk_id(session, lead.id):
        return GetCourseProfileEnrichmentResult(attempted=False, updated=False)

    contacts = await load_contacts(session, lead.id)
    filter_params = build_user_export_filter(lead, contacts)
    if not filter_params:
        return GetCourseProfileEnrichmentResult(
            attempted=False,
            updated=False,
            reason="no_supported_filter",
        )

    client = GetCourseExportClient(settings=settings, http_client=http_client)
    try:
        profile = await client.fetch_user_profile(filter_params)
    except GetCourseExportRateLimitError as exc:
        logger.warning("GetCourse profile enrichment rate-limited: %s", exc)
        return GetCourseProfileEnrichmentResult(
            attempted=True,
            updated=False,
            reason="api_rate_limited",
        )
    except GetCourseExportTimeoutError as exc:
        logger.warning("GetCourse profile enrichment export timed out: %s", exc)
        return GetCourseProfileEnrichmentResult(
            attempted=True,
            updated=False,
            reason="export_timeout",
        )
    except Exception as exc:
        logger.warning("GetCourse profile enrichment failed: %s", exc)
        return GetCourseProfileEnrichmentResult(
            attempted=True,
            updated=False,
            reason="api_failed",
        )

    if profile is None:
        return GetCourseProfileEnrichmentResult(
            attempted=True,
            updated=False,
            reason="profile_not_found",
        )

    await ingest_getcourse_webhook(
        session,
        profile,
        target_lead_id=lead.id,
        preserve_updated_at=True,
    )
    return GetCourseProfileEnrichmentResult(attempted=True, updated=True)


def is_getcourse_api_configured(settings: Settings) -> bool:
    return bool(settings.getcourse_api_base_url and settings.getcourse_api_key)


async def lead_has_getcourse_vk_id(session: AsyncSession, lead_id: Any) -> bool:
    existing = await session.scalar(
        select(LeadExternalId.id).where(
            LeadExternalId.lead_id == lead_id,
            LeadExternalId.provider == "getcourse_vk_id",
        )
    )
    return existing is not None


async def load_contacts(session: AsyncSession, lead_id: Any) -> dict[str, str]:
    contacts = (
        await session.scalars(select(LeadContact).where(LeadContact.lead_id == lead_id))
    ).all()
    result: dict[str, str] = {}
    for contact in contacts:
        result.setdefault(contact.contact_type, contact.value)
    return result


def build_user_export_filter(lead: Lead, contacts: dict[str, str]) -> dict[str, str]:
    email = contacts.get("email")
    if email and not is_getcourse_technical_email(email):
        return {"email": email}

    phone = contacts.get("phone")
    if phone:
        return {"phone": phone}

    return {}


def is_getcourse_technical_email(email: str) -> bool:
    return (normalize_email(email) or "").endswith("@vktech.gc")


class GetCourseExportClient:
    def __init__(
        self,
        *,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not settings.getcourse_api_base_url or not settings.getcourse_api_key:
            raise ValueError("GetCourse API is not configured.")
        self._base_url = settings.getcourse_api_base_url.rstrip("/")
        self._api_key = settings.getcourse_api_key
        self._poll_attempts = max(settings.getcourse_api_poll_attempts, 1)
        self._poll_interval = max(settings.getcourse_api_poll_interval_seconds, 0.0)
        self._http_client = http_client

    async def fetch_user_profile(self, filter_params: dict[str, str]) -> dict[str, Any] | None:
        export_id = await self._start_users_export(filter_params)
        export_payload = await self._poll_export(export_id)
        if export_payload is None:
            return None

        rows = parse_export_rows(export_payload)
        if not rows:
            return None
        return select_matching_profile(rows, filter_params)

    async def _start_users_export(self, filter_params: dict[str, str]) -> str:
        payload = await self._get_json(
            f"{self._base_url}/pl/api/account/users",
            params=filter_params,
        )
        if payload.get("success") is not True:
            message = str(payload.get("error_message") or "users export failed")
            if _is_getcourse_rate_limit_message(message):
                raise GetCourseExportRateLimitError(message)
            raise RuntimeError(message)

        info = payload.get("info")
        export_id = info.get("export_id") if isinstance(info, dict) else None
        if not isinstance(export_id, int | str):
            raise RuntimeError("GetCourse users export response has no export_id.")
        return str(export_id)

    async def _poll_export(self, export_id: str) -> dict[str, Any] | None:
        for attempt in range(self._poll_attempts):
            if attempt > 0 and self._poll_interval > 0:
                await asyncio.sleep(self._poll_interval)

            payload = await self._get_json(f"{self._base_url}/pl/api/account/exports/{export_id}")
            if payload.get("success") is True:
                return payload
            error_code = payload.get("error_code")
            if error_code != 909:
                message = str(payload.get("error_message") or "export failed")
                if _is_getcourse_rate_limit_message(message):
                    raise GetCourseExportRateLimitError(message)
                raise RuntimeError(message)
        raise GetCourseExportTimeoutError(
            f"GetCourse export {export_id} was not ready after {self._poll_attempts} attempts."
        )

    async def _get_json(self, url: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        request_params = {"key": self._api_key, **(params or {})}
        previous_httpx_level = httpx_logger.level
        httpx_logger.setLevel(logging.WARNING)
        try:
            if self._http_client is not None:
                response = await self._http_client.get(url, params=request_params)
            else:
                async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
                    response = await client.get(url, params=request_params)
        finally:
            httpx_logger.setLevel(previous_httpx_level)
        if response.status_code == 429:
            raise GetCourseExportRateLimitError("HTTP 429 Too Many Requests")
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise RuntimeError("GetCourse API returned non-object JSON.")
        return cast(dict[str, Any], data)


class GetCourseUserImportClient:
    """GetCourse Import API client for narrowly scoped user updates."""

    def __init__(
        self,
        *,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not settings.getcourse_api_base_url or not settings.getcourse_api_key:
            raise ValueError("GetCourse API is not configured.")
        self._base_url = settings.getcourse_api_base_url.rstrip("/")
        self._api_key = settings.getcourse_api_key
        self._http_client = http_client

    async def update_user_custom_field(
        self,
        *,
        email: str,
        field_label: str,
        value: str,
    ) -> None:
        if not email.strip():
            raise ValueError("GetCourse user email is required.")
        if not field_label.strip():
            raise ValueError("GetCourse custom field label is required.")

        params = {
            "user": {
                "email": email.strip(),
                "addfields": {field_label.strip(): value},
            },
            "system": {"refresh_if_exists": 1},
        }
        encoded_params = base64.b64encode(
            json.dumps(params, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).decode("ascii")
        payload = await self._post_json(
            f"{self._base_url}/pl/api/users",
            data={"action": "add", "key": self._api_key, "params": encoded_params},
        )
        if not _getcourse_api_success(payload.get("success")):
            raise RuntimeError(str(payload.get("error_message") or "GetCourse user update failed"))

        result = payload.get("result")
        if isinstance(result, dict) and _getcourse_api_success(result.get("error")):
            raise RuntimeError(str(result.get("error_message") or "GetCourse user update failed"))

    async def _post_json(self, url: str, data: dict[str, str]) -> dict[str, Any]:
        previous_httpx_level = httpx_logger.level
        httpx_logger.setLevel(logging.WARNING)
        try:
            if self._http_client is not None:
                response = await self._http_client.post(url, data=data)
            else:
                async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
                    response = await client.post(url, data=data)
        finally:
            httpx_logger.setLevel(previous_httpx_level)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise RuntimeError("GetCourse API returned non-object JSON.")
        return cast(dict[str, Any], payload)


class GetCourseConsultationFormClient:
    """Submits the public consultation form with a freshly issued GetCourse signature."""

    def __init__(self, *, http_client: httpx.AsyncClient | None = None) -> None:
        self._http_client = http_client

    async def submit(
        self,
        *,
        name: str,
        phone: str,
        email: str,
    ) -> None:
        if self._http_client is not None:
            response = await self._submit_with_client(
                self._http_client,
                name=name,
                phone=phone,
                email=email,
            )
        else:
            async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
                response = await self._submit_with_client(
                    client,
                    name=name,
                    phone=phone,
                    email=email,
                )
        # GetCourse подтверждает приём заявки 302-редиректом на страницу
        # благодарности (redirect-auth -> bot.aisukam.ru/join/getcourse).
        # Финальный редирект не открываем: он попадает в ingestion-guard
        # FunnelHub без секрета (403), задача зацикливалась и повторно
        # отправляла форму в GetCourse на каждой попытке.
        if response.is_error:
            response.raise_for_status()
        if response.status_code < 300 and (
            "Не заполнено поле" in response.text or "Ошибка" in response.text
        ):
            raise RuntimeError("GetCourse consultation form rejected the submission.")

    async def _submit_with_client(
        self,
        client: httpx.AsyncClient,
        *,
        name: str,
        phone: str,
        email: str,
    ) -> httpx.Response:
        form_page = await client.get(AISU_CONSULTATION_FORM_URL)
        form_page.raise_for_status()
        request_time = _getcourse_form_value(form_page.text, "requestTime")
        request_simple_sign = _getcourse_form_value(form_page.text, "requestSimpleSign")
        if request_time is None or request_simple_sign is None:
            raise RuntimeError("GetCourse consultation form signature is unavailable.")

        return await client.post(
            AISU_CONSULTATION_FORM_URL,
            data={
                "formParams[first_name]": name,
                "formParams[phone]": phone,
                "formParams[email]": email,
                "formParams[setted_offer_id]": "",
                "formParams[willCreatePaidDeal]": "",
                "formParams[userCustomFields][10616540]": "Да",
                "__gc__internal__form__helper": "https://aisukam.ru/",
                "__gc__internal__form__helper_ref": "",
                "requestTime": request_time,
                "requestSimpleSign": request_simple_sign,
                "isHtmlWidget": "1",
            },
            headers={"Referer": "https://aisukam.ru/", "Origin": "https://aisukam.ru"},
            follow_redirects=False,
        )


def _getcourse_api_success(value: object) -> bool:
    return value is True or value == "true"


def _getcourse_form_value(html: str, name: str) -> str | None:
    match = re.search(rf'window\.{re.escape(name)}\s*=\s*["\']?([^;"\'\s]+)', html)
    return match.group(1) if match else None


def parse_export_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    info = payload.get("info")
    if not isinstance(info, dict):
        return []

    fields = info.get("fields")
    items = info.get("items")
    if not isinstance(items, list):
        return []

    field_names = normalize_export_fields(fields)
    rows: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, dict):
            rows.append(dict(item))
        elif isinstance(item, list) and field_names:
            rows.append(
                {
                    field_names[index]: value
                    for index, value in enumerate(item)
                    if index < len(field_names)
                }
            )
    return rows


def normalize_export_fields(fields: Any) -> list[str]:
    if not isinstance(fields, list):
        return []

    result: list[str] = []
    for index, field in enumerate(fields):
        label: str | None
        if isinstance(field, str):
            label = field
        elif isinstance(field, dict):
            label = first_string_field(field, ("label", "title", "name", "key", "id"))
        else:
            label = None
        result.append(label or str(index))
    return result


def first_string_field(payload: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, int):
            return str(value)
    return None


def select_matching_profile(
    rows: list[dict[str, Any]],
    filter_params: dict[str, str],
) -> dict[str, Any] | None:
    for row in rows:
        normalized = normalize_export_row(row)
        raw_id = normalized.get("id") or normalized.get("gc_user_id")
        if raw_id is not None:
            try:
                if int(raw_id) <= 0:
                    continue
            except (ValueError, TypeError):
                pass
        email_val = str(normalized.get("email") or "")
        if "не найден" in email_val.lower():
            continue
        if row_matches_filter(normalized, filter_params):
            return normalized
    return None


def normalize_export_row(row: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(row)
    alias_pairs = {
        "id": ("id", "ID", "ID пользователя", "User ID"),
        "gc_user_id": ("gc_user_id", "getcourse_user_id"),
        "email": ("email", "Email", "E-mail"),
        "phone": ("phone", "Телефон", "Phone"),
        "name": ("name", "ФИО", "Имя", "Имя пользователя"),
        "first_name": ("first_name", "Имя"),
        "last_name": ("last_name", "Фамилия"),
        "vk_id": (
            "vk_id",
            "VK-ID",
            "VK ID",
            "ID VK",
            "ВК-ID",
            "ID ВК",
            "ID ВКонтакте",
        ),
    }
    for target, aliases in alias_pairs.items():
        for alias in aliases:
            value = row.get(alias)
            if value not in (None, ""):
                normalized[target] = value
                break
    return normalized


def row_matches_filter(row: dict[str, Any], filter_params: dict[str, str]) -> bool:
    email = filter_params.get("email")
    if email and normalize_email(str(row.get("email") or "")) == normalize_email(email):
        return True

    phone = filter_params.get("phone")
    if phone and normalize_phone(str(row.get("phone") or "")) == normalize_phone(phone):
        return True

    user_id = filter_params.get("id")
    if user_id and str(row.get("id") or row.get("gc_user_id") or "").strip() == user_id:
        return True

    return False
