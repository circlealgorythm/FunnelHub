from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from funnelhub.db.models import Event, Lead, LeadTag

LeadQualityStatus = Literal["target", "spam"]
QUALITY_TAG_TARGET = "таргет"
QUALITY_TAG_SPAM = "спам"
QUALITY_STATUS_TO_TAG: dict[LeadQualityStatus, str] = {
    "target": QUALITY_TAG_TARGET,
    "spam": QUALITY_TAG_SPAM,
}
QUALITY_STATUS_LABELS: dict[LeadQualityStatus, str] = {
    "target": "Таргет",
    "spam": "Спам",
}


def normalize_quality_tag(tag: str | None) -> LeadQualityStatus | None:
    if tag is None:
        return None
    normalized = tag.strip().lower()
    if normalized == QUALITY_TAG_TARGET:
        return "target"
    if normalized == QUALITY_TAG_SPAM:
        return "spam"
    return None


async def set_lead_quality_status(
    session: AsyncSession,
    *,
    lead_id: uuid.UUID,
    quality_status: LeadQualityStatus | None,
    source: str = "admin_ui",
) -> LeadQualityStatus | None:
    lead = await session.get(Lead, lead_id)
    if lead is None:
        raise ValueError("Lead not found.")

    await session.execute(
        delete(LeadTag).where(
            LeadTag.lead_id == lead_id,
            func.lower(LeadTag.tag).in_([QUALITY_TAG_TARGET, QUALITY_TAG_SPAM]),
        )
    )
    if quality_status is not None:
        session.add(
            LeadTag(
                id=uuid.uuid4(),
                lead_id=lead_id,
                tag=QUALITY_STATUS_TO_TAG[quality_status],
                source=source,
            )
        )
    session.add(
        Event(
            id=uuid.uuid4(),
            lead_id=lead_id,
            event_type="lead.quality_status.updated",
            source=source,
            payload={
                "quality_status": quality_status,
                "label": (
                    QUALITY_STATUS_LABELS[quality_status]
                    if quality_status is not None
                    else None
                ),
            },
        )
    )
    await session.flush()
    return quality_status


async def assign_lead_tag(
    session: AsyncSession,
    *,
    lead_id: uuid.UUID,
    tag: str,
    source: str = "most-tsennostey",
) -> bool:
    normalized_tag = " ".join(tag.strip().split())
    if not normalized_tag:
        raise ValueError("Lead tag must not be blank.")

    existing = await session.scalar(
        select(LeadTag).where(LeadTag.lead_id == lead_id, LeadTag.tag == normalized_tag)
    )
    if existing is not None:
        return False

    session.add(
        LeadTag(
            id=uuid.uuid4(),
            lead_id=lead_id,
            tag=normalized_tag,
            source=source,
        )
    )
    session.add(
        Event(
            id=uuid.uuid4(),
            lead_id=lead_id,
            event_type="lead.tag.assigned",
            source=source,
            payload={"tag": normalized_tag},
        )
    )
    await session.flush()
    return True


async def list_lead_tags(session: AsyncSession, lead_id: uuid.UUID) -> list[str]:
    return list(
        await session.scalars(
            select(LeadTag.tag)
            .where(LeadTag.lead_id == lead_id)
            .order_by(LeadTag.created_at.asc(), LeadTag.tag.asc())
        )
    )
