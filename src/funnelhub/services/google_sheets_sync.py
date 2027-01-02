from __future__ import annotations

import uuid
from datetime import timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from funnelhub.config import Settings
from funnelhub.db.models import Lead, LeadContact, LeadUtm
from funnelhub.services.lead_tags import QUALITY_STATUS_LABELS, LeadQualityStatus

MSK_TZ = timezone(timedelta(hours=3))


def extract_phone_digits_10(phone: str | None) -> str:
    if not phone:
        return ""
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) >= 10:
        return digits[-10:]
    return ""


async def sync_lead_quality_status_to_google_sheets(
    *,
    session: AsyncSession,
    settings: Settings,
    lead_id: uuid.UUID,
    quality_status: LeadQualityStatus | None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    webhook_url = (settings.google_sheets_leads_webhook_url or "").strip()
    if not webhook_url:
        return {"skipped": True, "reason": "webhook_not_configured"}

    lead = await session.get(Lead, lead_id)
    if lead is None:
        return {"skipped": True, "reason": "lead_not_found"}

    phone = await session.scalar(
        select(LeadContact.value)
        .where(LeadContact.lead_id == lead_id, LeadContact.contact_type == "phone")
        .order_by(LeadContact.is_primary.desc(), LeadContact.created_at.asc())
        .limit(1)
    )
    email = await session.scalar(
        select(LeadContact.value)
        .where(LeadContact.lead_id == lead_id, LeadContact.contact_type == "email")
        .order_by(LeadContact.is_primary.desc(), LeadContact.created_at.asc())
        .limit(1)
    )
    metrika_client_id = await session.scalar(
        select(LeadUtm.metrika_client_id)
        .where(
            LeadUtm.lead_id == lead_id,
            LeadUtm.metrika_client_id.is_not(None),
            LeadUtm.metrika_client_id != "",
        )
        .order_by(LeadUtm.created_at.desc())
        .limit(1)
    )

    name = (
        lead.full_name
        or " ".join(part for part in (lead.first_name, lead.last_name) if part)
        or ""
    )
    created_at_msk = lead.created_at.astimezone(MSK_TZ).strftime("%Y-%m-%d %H:%M:%S")
    status_label = QUALITY_STATUS_LABELS[quality_status] if quality_status is not None else ""
    payload: dict[str, Any] = {
        "secret": settings.google_sheets_leads_webhook_secret or "",
        "sheet_name": settings.google_sheets_leads_sheet_name,
        "lead_id": str(lead.id),
        "created_at_msk": created_at_msk,
        "name": name,
        "phone": phone or "",
        "phone_digits_10": extract_phone_digits_10(phone),
        "email": email or "",
        "metrika_client_id": metrika_client_id or "",
        "quality_status": quality_status,
        "status_label": status_label,
    }
    headers = {"User-Agent": "FunnelHub-SheetsSync/1.0"}

    if client is not None:
        response = await client.post(webhook_url, json=payload, headers=headers)
    else:
        async with httpx.AsyncClient(
            timeout=settings.google_sheets_leads_timeout_seconds,
            follow_redirects=True,
        ) as owned_client:
            response = await owned_client.post(webhook_url, json=payload, headers=headers)

    if response.status_code != 200:
        raise RuntimeError(
            f"Google Sheets webhook failed with HTTP {response.status_code}: "
            f"{response.text[:300]}"
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError(
            f"Google Sheets webhook returned non-JSON response: {response.text[:300]}"
        ) from exc
    if not isinstance(data, dict) or data.get("ok") is not True:
        raise RuntimeError(f"Google Sheets webhook returned error payload: {data!r}")
    return data
