from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from funnelhub.config import Settings
from funnelhub.db.models import Lead, LeadPostSubmitTask
from funnelhub.services.email_messaging import EmailProviderClient
from funnelhub.services.getcourse_api import (
    GetCourseConsultationFormClient,
    enrich_lead_from_getcourse_api,
)
from funnelhub.services.getcourse_webhook import normalize_email, normalize_phone
from funnelhub.services.google_sheets_sync import sync_lead_quality_status_to_google_sheets
from funnelhub.services.lead_notifications import (
    send_lead_application_notification,
    send_lead_tag_notification,
)
from funnelhub.services.lead_tags import LeadQualityStatus

logger = logging.getLogger(__name__)

TASK_GETCOURSE_PROFILE_ENRICHMENT = "getcourse_profile_enrichment"
TASK_GETCOURSE_CONSULTATION_SUBMISSION = "getcourse_consultation_submission"
TASK_LEAD_APPLICATION_NOTIFICATION = "lead_application_notification"
TASK_LEAD_TAG_NOTIFICATION = "lead_tag_notification"
TASK_GOOGLE_SHEETS_LEAD_STATUS_SYNC = "google_sheets_lead_status_sync"
CONSULTATION_SUBMISSION_DEDUPE_WINDOW = timedelta(minutes=30)
GETCOURSE_ENRICHMENT_COOLDOWN = timedelta(seconds=60)
GETCOURSE_ENRICHMENT_RATE_LIMIT_COOLDOWN = timedelta(minutes=3)
GETCOURSE_ENRICHMENT_RATE_LIMIT_ERRORS = frozenset({"api_rate_limited", "export_timeout"})
GETCOURSE_ENRICHMENT_RATE_LIMIT_BACKOFF_SECONDS = (120, 300, 900, 1800)


@dataclass(frozen=True)
class LeadPostSubmitTaskStats:
    due: int = 0
    completed: int = 0
    failed: int = 0


async def enqueue_lead_post_submit_tasks(
    *,
    session: AsyncSession,
    settings: Settings,
    lead_id: uuid.UUID,
    created: bool,
    source: str,
    notify_admin: bool,
) -> None:
    if settings.getcourse_api_base_url and settings.getcourse_api_key:
        await enqueue_lead_post_submit_task(
            session=session,
            lead_id=lead_id,
            task_type=TASK_GETCOURSE_PROFILE_ENRICHMENT,
            dedupe_key=f"{TASK_GETCOURSE_PROFILE_ENRICHMENT}:{lead_id}",
        )

    if notify_admin and settings.lead_notification_email_to:
        await enqueue_lead_post_submit_task(
            session=session,
            lead_id=lead_id,
            task_type=TASK_LEAD_APPLICATION_NOTIFICATION,
            payload={"created": created, "source": source},
            max_attempts=3,
        )


def _consultation_contact_signature(name: str, phone: str, email: str) -> tuple[str, str, str]:
    return (
        name.strip().casefold(),
        normalize_phone(phone) or phone.strip(),
        normalize_email(email) or email.strip().casefold(),
    )


async def resolve_application_is_new_lead(
    session: AsyncSession,
    *,
    lead_id: uuid.UUID,
    created: bool,
) -> bool:
    if created:
        return True
    lead = await session.get(Lead, lead_id)
    if lead is None:
        return False
    now = datetime.now(UTC)
    if (now - lead.created_at) > timedelta(hours=1):
        return False
    if lead.getcourse_created_at is not None and (
        lead.getcourse_created_at < lead.created_at - timedelta(hours=1)
    ):
        return False
    existing_notification = await session.scalar(
        select(LeadPostSubmitTask.id)
        .where(
            LeadPostSubmitTask.lead_id == lead_id,
            LeadPostSubmitTask.task_type == TASK_LEAD_APPLICATION_NOTIFICATION,
        )
        .limit(1)
    )
    return existing_notification is None


async def enqueue_getcourse_consultation_submission(
    *,
    session: AsyncSession,
    lead_id: uuid.UUID,
    name: str,
    phone: str,
    email: str,
) -> None:
    now = datetime.now(UTC)
    recent_task = await session.scalar(
        select(LeadPostSubmitTask)
        .where(
            LeadPostSubmitTask.lead_id == lead_id,
            LeadPostSubmitTask.task_type == TASK_GETCOURSE_CONSULTATION_SUBMISSION,
            LeadPostSubmitTask.created_at >= now - CONSULTATION_SUBMISSION_DEDUPE_WINDOW,
            LeadPostSubmitTask.status.in_(["pending", "processing", "completed"]),
        )
        .order_by(LeadPostSubmitTask.created_at.desc())
        .limit(1)
    )
    if recent_task is not None:
        existing_payload = recent_task.payload or {}
        existing_sig = _consultation_contact_signature(
            str(existing_payload.get("name") or ""),
            str(existing_payload.get("phone") or ""),
            str(existing_payload.get("email") or ""),
        )
        current_sig = _consultation_contact_signature(name, phone, email)
        if existing_sig == current_sig:
            return
        if recent_task.status == "pending":
            recent_task.payload = {"name": name, "phone": phone, "email": email}
            await session.flush()
            return

    await enqueue_lead_post_submit_task(
        session=session,
        lead_id=lead_id,
        task_type=TASK_GETCOURSE_CONSULTATION_SUBMISSION,
        payload={"name": name, "phone": phone, "email": email},
        max_attempts=5,
    )


async def enqueue_lead_post_submit_task(
    *,
    session: AsyncSession,
    lead_id: uuid.UUID,
    task_type: str,
    payload: dict[str, Any] | None = None,
    dedupe_key: str | None = None,
    max_attempts: int = 5,
    allow_requeue_completed: bool = False,
) -> LeadPostSubmitTask:
    now = datetime.now(UTC)
    if dedupe_key is not None:
        existing = await session.scalar(
            select(LeadPostSubmitTask).where(LeadPostSubmitTask.dedupe_key == dedupe_key)
        )
        if existing is not None:
            if existing.status != "completed" or allow_requeue_completed:
                existing.status = "pending"
                existing.not_before = now
                existing.error = None
                existing.attempts = 0
                existing.processed_at = None
                existing.payload = payload if payload is not None else (existing.payload or {})
                existing.max_attempts = max(existing.max_attempts, max_attempts)
                await session.flush()
            return existing

    task = LeadPostSubmitTask(
        id=uuid.uuid4(),
        lead_id=lead_id,
        task_type=task_type,
        status="pending",
        attempts=0,
        max_attempts=max_attempts,
        not_before=now,
        dedupe_key=dedupe_key,
        payload=payload or {},
    )
    session.add(task)
    await session.flush()
    return task


async def enqueue_lead_tag_notification(
    *,
    session: AsyncSession,
    settings: Settings,
    lead_id: uuid.UUID,
    tag: str,
) -> None:
    if not settings.lead_notification_email_to:
        return
    await enqueue_lead_post_submit_task(
        session=session,
        lead_id=lead_id,
        task_type=TASK_LEAD_TAG_NOTIFICATION,
        payload={"tag": tag, "source": "most-tsennostey"},
        dedupe_key=f"{TASK_LEAD_TAG_NOTIFICATION}:{lead_id}:{tag}",
        max_attempts=3,
    )


async def enqueue_google_sheets_lead_status_sync(
    *,
    session: AsyncSession,
    settings: Settings,
    lead_id: uuid.UUID,
    quality_status: LeadQualityStatus | None,
) -> bool:
    if not (settings.google_sheets_leads_webhook_url or "").strip():
        return False
    await enqueue_lead_post_submit_task(
        session=session,
        lead_id=lead_id,
        task_type=TASK_GOOGLE_SHEETS_LEAD_STATUS_SYNC,
        payload={"quality_status": quality_status},
        dedupe_key=f"{TASK_GOOGLE_SHEETS_LEAD_STATUS_SYNC}:{lead_id}",
        max_attempts=5,
        allow_requeue_completed=True,
    )
    return True


async def _get_getcourse_enrichment_cooldown_until(
    session: AsyncSession,
    now: datetime,
) -> datetime | None:
    recent = await session.scalar(
        select(LeadPostSubmitTask)
        .where(
            LeadPostSubmitTask.task_type == TASK_GETCOURSE_PROFILE_ENRICHMENT,
            LeadPostSubmitTask.attempts > 0,
        )
        .order_by(LeadPostSubmitTask.updated_at.desc())
        .limit(1)
    )
    if recent is None:
        return None
    if recent.status == "processing":
        return now + GETCOURSE_ENRICHMENT_COOLDOWN
    cooldown = (
        GETCOURSE_ENRICHMENT_RATE_LIMIT_COOLDOWN
        if recent.error in GETCOURSE_ENRICHMENT_RATE_LIMIT_ERRORS
        else GETCOURSE_ENRICHMENT_COOLDOWN
    )
    cooldown_until = recent.updated_at + cooldown
    return cooldown_until if cooldown_until > now else None


async def run_due_lead_post_submit_tasks_once(
    session: AsyncSession,
    *,
    settings: Settings,
    email_client: EmailProviderClient | None,
    limit: int = 25,
    respect_enrichment_cooldown: bool = True,
) -> LeadPostSubmitTaskStats:
    now = datetime.now(UTC)
    tasks = list(
        (
            await session.scalars(
                select(LeadPostSubmitTask)
                .where(
                    LeadPostSubmitTask.status.in_(["pending", "failed"]),
                    LeadPostSubmitTask.not_before <= now,
                    LeadPostSubmitTask.attempts < LeadPostSubmitTask.max_attempts,
                )
                .order_by(
                    LeadPostSubmitTask.not_before.asc(),
                    LeadPostSubmitTask.created_at.asc(),
                )
                .limit(limit)
            )
        ).all()
    )
    if not tasks:
        return LeadPostSubmitTaskStats()

    enrichment_blocked_until: datetime | None = None
    if respect_enrichment_cooldown and any(
        task.task_type == TASK_GETCOURSE_PROFILE_ENRICHMENT for task in tasks
    ):
        enrichment_blocked_until = await _get_getcourse_enrichment_cooldown_until(session, now)

    completed = 0
    failed = 0
    for task in tasks:
        is_enrichment = task.task_type == TASK_GETCOURSE_PROFILE_ENRICHMENT
        if (
            is_enrichment
            and respect_enrichment_cooldown
            and enrichment_blocked_until is not None
            and enrichment_blocked_until > datetime.now(UTC)
        ):
            task.not_before = enrichment_blocked_until
            await session.flush()
            await session.commit()
            continue

        task.status = "processing"
        task.attempts += 1
        task.error = None
        await session.flush()

        try:
            await process_lead_post_submit_task(
                session=session,
                settings=settings,
                task=task,
                email_client=email_client,
            )
        except Exception as exc:
            failed += 1
            task.status = "failed"
            task.error = str(exc)
            if task.attempts < task.max_attempts:
                task.not_before = datetime.now(UTC) + retry_delay(
                    task.attempts,
                    task_type=task.task_type,
                    error=task.error,
                )
            logger.warning(
                "Lead post-submit task %s failed for lead %s: %s",
                task.task_type,
                task.lead_id,
                exc,
            )
        else:
            completed += 1
            task.status = "completed"
            task.processed_at = datetime.now(UTC)
            task.error = None
        finally:
            if is_enrichment and respect_enrichment_cooldown:
                cooldown = (
                    GETCOURSE_ENRICHMENT_RATE_LIMIT_COOLDOWN
                    if task.error in GETCOURSE_ENRICHMENT_RATE_LIMIT_ERRORS
                    else GETCOURSE_ENRICHMENT_COOLDOWN
                )
                enrichment_blocked_until = datetime.now(UTC) + cooldown

        await session.flush()
        await session.commit()

    return LeadPostSubmitTaskStats(due=len(tasks), completed=completed, failed=failed)


async def process_lead_post_submit_task(
    *,
    session: AsyncSession,
    settings: Settings,
    task: LeadPostSubmitTask,
    email_client: EmailProviderClient | None,
) -> None:
    if task.task_type == TASK_GETCOURSE_CONSULTATION_SUBMISSION:
        name = str(task.payload.get("name") or "").strip()
        phone = str(task.payload.get("phone") or "").strip()
        email = str(task.payload.get("email") or "").strip()
        if not name or not phone or not email:
            raise ValueError("GetCourse consultation task has incomplete contact data.")
        await GetCourseConsultationFormClient().submit(name=name, phone=phone, email=email)
        return

    if task.task_type == TASK_GETCOURSE_PROFILE_ENRICHMENT:
        result = await enrich_lead_from_getcourse_api(
            session=session,
            settings=settings,
            lead_id=task.lead_id,
        )
        if (
            result.updated
            or not result.attempted
            or result.reason
            in {
                "lead_not_found",
                "no_supported_filter",
            }
        ):
            return
        raise RuntimeError(result.reason or "getcourse_profile_enrichment_failed")

    if task.task_type == TASK_LEAD_APPLICATION_NOTIFICATION:
        await send_lead_application_notification(
            session=session,
            settings=settings,
            lead_id=task.lead_id,
            created=bool(task.payload.get("created")),
            source=str(task.payload.get("source") or "post_submit_task"),
            client=email_client,
        )
        return

    if task.task_type == TASK_LEAD_TAG_NOTIFICATION:
        tag = str(task.payload.get("tag") or "").strip()
        if not tag:
            raise ValueError("Lead tag notification task has no tag.")
        await send_lead_tag_notification(
            session=session,
            settings=settings,
            lead_id=task.lead_id,
            tag=tag,
            source=str(task.payload.get("source") or "post_submit_task"),
            client=email_client,
        )
        return

    if task.task_type == TASK_GOOGLE_SHEETS_LEAD_STATUS_SYNC:
        raw_status = task.payload.get("quality_status")
        if raw_status is not None and raw_status not in ("target", "spam"):
            raise ValueError(
                f"Invalid quality_status for Google Sheets sync: {raw_status!r}"
            )
        quality_status: LeadQualityStatus | None = raw_status
        await sync_lead_quality_status_to_google_sheets(
            session=session,
            settings=settings,
            lead_id=task.lead_id,
            quality_status=quality_status,
        )
        return

    raise ValueError(f"Unsupported lead post-submit task type: {task.task_type}.")


def retry_delay(
    attempts: int,
    *,
    task_type: str | None = None,
    error: str | None = None,
) -> timedelta:
    if (
        task_type == TASK_GETCOURSE_PROFILE_ENRICHMENT
        and error in GETCOURSE_ENRICHMENT_RATE_LIMIT_ERRORS
    ):
        idx = min(max(attempts - 1, 0), len(GETCOURSE_ENRICHMENT_RATE_LIMIT_BACKOFF_SECONDS) - 1)
        return timedelta(seconds=GETCOURSE_ENRICHMENT_RATE_LIMIT_BACKOFF_SECONDS[idx])
    seconds = min(30 * (2 ** max(attempts - 1, 0)), 15 * 60)
    return timedelta(seconds=seconds)
