from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Annotated, Any, Literal, cast

from aiogram import Bot
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from funnelhub.config import Settings, get_settings
from funnelhub.db.models import BotLinkToken, Conversation, Lead
from funnelhub.db.session import get_session
from funnelhub.services.auth import require_admin_session
from funnelhub.services.bot_linking import (
    build_join_url,
    build_most_telegram_deep_link,
    build_most_telegram_launch_link,
    build_most_vk_deep_link,
    build_telegram_deep_link,
    build_telegram_launch_link,
    build_vk_launch_link,
    create_or_get_active_bot_link_token,
)
from funnelhub.services.email_messaging import EmailProviderClient, build_email_provider_client
from funnelhub.services.inbox import (
    InboxConversationDetail,
    InboxConversationSummary,
    InboxMessageView,
    InboxReplyChannelOption,
    ReplyChannel,
    get_inbox_conversation_detail,
    get_inbox_subscriber_detail,
    list_inbox_conversations,
    list_inbox_subscribers,
    send_inbox_reply,
    send_inbox_subscriber_reply,
)
from funnelhub.services.inbox_database import (
    MAX_IMPORT_FILE_SIZE_BYTES,
    XLSX_EXPORT_COLUMNS,
    DatabaseImportBatchSummary,
    DatabaseImportResult,
    DatabaseLeadDetail,
    DatabaseLeadList,
    DatabaseLeadSummary,
    delete_database_lead,
    execute_import_file,
    export_database_leads_csv,
    export_database_leads_xlsx,
    get_database_lead_detail,
    get_import_batch_detail,
    list_database_leads,
    list_import_batches,
    preview_import_file,
    upsert_database_lead_vk_id,
)
from funnelhub.services.landing_applications import MOST_TSENNOSTEY_SOURCE
from funnelhub.services.lead_post_submit_tasks import enqueue_google_sheets_lead_status_sync
from funnelhub.services.lead_tags import LeadQualityStatus, set_lead_quality_status
from funnelhub.services.telegram_messaging import TelegramMessageClient, create_telegram_bot
from funnelhub.services.vk_messaging import HttpVkMessageClient, VkMessageClient

router = APIRouter(
    prefix="/api/inbox",
    tags=["inbox"],
    dependencies=[Depends(require_admin_session)],
)
ConversationStatus = Literal["open", "needs_reply", "replied", "closed"]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
UploadCsvFile = Annotated[UploadFile, File(...)]


class InboxConversationResponse(BaseModel):
    id: uuid.UUID
    lead_id: uuid.UUID
    channel: str
    status: str
    last_message_at: datetime | None
    lead_name: str | None
    lead_status: str
    email: str | None
    phone: str | None
    identity_display_name: str | None
    identity_username: str | None
    is_subscribed: bool | None
    last_message_body: str | None
    last_message_direction: str | None
    unread_count: int


class InboxMessageResponse(BaseModel):
    id: uuid.UUID
    channel: str
    direction: str
    message_type: str
    body: str | None
    status: str
    created_at: datetime
    sent_at: datetime | None
    metadata: dict[str, object]


class InboxReplyChannelResponse(BaseModel):
    channel: ReplyChannel
    label: str
    detail: str | None
    is_default: bool


class InboxConversationDetailResponse(BaseModel):
    conversation: InboxConversationResponse
    messages: list[InboxMessageResponse]
    reply_channels: list[InboxReplyChannelResponse]


class InboxReplyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    channels: list[ReplyChannel] | None = Field(default=None, max_length=3)


class InboxReplyResponse(BaseModel):
    messages: list[InboxMessageResponse]


class InboxTargetResponse(BaseModel):
    kind: Literal["conversation", "subscriber"]
    id: uuid.UUID


class InboxStatusRequest(BaseModel):
    status: ConversationStatus


class DatabaseLeadResponse(BaseModel):
    id: uuid.UUID
    getcourse_user_id: int | None
    name: str | None
    email: str | None
    phone: str | None
    city: str | None
    country: str | None
    source: str | None
    article_title: str | None = None
    article_url: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime
    telegram: str | None
    vk: str | None
    conversations_count: int
    messages_count: int
    has_telegram: bool = False
    has_vk: bool = False
    quality_status: LeadQualityStatus | None = None


class DatabaseLeadListResponse(BaseModel):
    items: list[DatabaseLeadResponse]
    total: int
    limit: int
    offset: int


class DatabaseBotLinkResponse(BaseModel):
    channel: str
    label: str
    url: str
    token: str
    expires_at: datetime | None


class DatabaseLeadDetailResponse(BaseModel):
    lead: DatabaseLeadResponse
    bot_links: list[DatabaseBotLinkResponse]
    profile_fields: list[dict[str, object]]
    contacts: list[dict[str, object]]
    identities: list[dict[str, object]]
    external_ids: list[dict[str, object]]
    utm_snapshots: list[dict[str, object]]
    custom_fields: list[dict[str, object]]
    consents: list[dict[str, object]]
    email_subscriptions: list[dict[str, object]]
    funnel_states: list[dict[str, object]]
    recent_messages: list[dict[str, object]]
    raw_getcourse_data: dict[str, object]
    quiz: dict[str, object] | None = None


class DatabaseImportResponse(BaseModel):
    batch_id: uuid.UUID
    total_rows: int
    processed_rows: int
    failed_rows: int
    created_rows: int
    updated_rows: int
    errors: list[dict[str, object]]


class ImportPreviewResponse(BaseModel):
    headers: list[str]
    rows: list[list[str]]
    suggested_mapping: dict[str, str]


class DatabaseImportBatchSummaryResponse(BaseModel):
    id: uuid.UUID
    file_name: str
    file_format: str
    status: str
    total_rows: int
    processed_rows: int
    failed_rows: int
    created_at: datetime


class DatabaseImportBatchDetailResponse(BaseModel):
    batch: DatabaseImportBatchSummaryResponse
    errors: list[dict[str, object]]


class DatabaseLeadVkIdRequest(BaseModel):
    vk_id: str = Field(min_length=1, max_length=32)


class DatabaseLeadQualityStatusRequest(BaseModel):
    quality_status: LeadQualityStatus | None = None


class DatabaseLeadQualityStatusResponse(BaseModel):
    lead_id: uuid.UUID
    quality_status: LeadQualityStatus | None = None
    sheets_sync_enqueued: bool = False


class ExportColumnOption(BaseModel):
    key: str
    label: str


def parse_export_boundary_date(
    value: str | None,
    *,
    is_end_of_day: bool = False,
) -> datetime | None:
    if not value or not value.strip():
        return None
    raw = value.strip()
    try:
        if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
            parsed_date = date.fromisoformat(raw)
            if is_end_of_day:
                return datetime.combine(parsed_date, time.max).replace(tzinfo=UTC)
            return datetime.combine(parsed_date, time.min).replace(tzinfo=UTC)
        parsed_dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed_dt.tzinfo is None:
            parsed_dt = parsed_dt.replace(tzinfo=UTC)
        return parsed_dt
    except (ValueError, TypeError):
        return None


@dataclass
class ApiInboxSendClients:
    telegram_bot: TelegramMessageClient | None
    most_telegram_bot: TelegramMessageClient | None
    vk_client: VkMessageClient | None
    most_vk_client: VkMessageClient | None
    email_client: EmailProviderClient | None
    email_subject: str
    public_base_url: str
    email_from_email: str | None
    email_from_name: str | None
    email_signature_image_url: str | None


@router.get("/conversations", response_model=list[InboxConversationResponse])
async def get_conversations(
    session: SessionDep,
    status: ConversationStatus | None = None,
    source: str | None = None,
    exclude_source: str | None = None,
) -> list[InboxConversationResponse]:
    summaries = await list_inbox_conversations(
        session,
        status=status,
        source=source,
        exclude_source=exclude_source,
    )
    return [conversation_response(summary) for summary in summaries]


@router.get("/subscribers", response_model=list[InboxConversationResponse])
async def get_subscribers(
    session: SessionDep,
    source: str | None = None,
    exclude_source: str | None = None,
) -> list[InboxConversationResponse]:
    subscribers = await list_inbox_subscribers(
        session,
        source=source,
        exclude_source=exclude_source,
    )
    return [conversation_response(subscriber) for subscriber in subscribers]


@router.get("/leads/{lead_id}/inbox-target", response_model=InboxTargetResponse)
async def get_lead_inbox_target(
    lead_id: uuid.UUID,
    session: SessionDep,
) -> InboxTargetResponse:
    conversation = await session.scalar(
        select(Conversation)
        .where(Conversation.lead_id == lead_id)
        .order_by(Conversation.updated_at.desc())
        .limit(1)
    )
    if conversation is not None:
        return InboxTargetResponse(kind="conversation", id=conversation.id)
    subscriber = await get_inbox_subscriber_detail(session, lead_id)
    if subscriber is not None:
        return InboxTargetResponse(kind="subscriber", id=lead_id)
    raise HTTPException(status_code=404, detail="Lead has no active reply channel.")


@router.get(
    "/conversations/{conversation_id}",
    response_model=InboxConversationDetailResponse,
)
async def get_conversation(
    conversation_id: uuid.UUID,
    session: SessionDep,
) -> InboxConversationDetailResponse:
    detail = await get_inbox_conversation_detail(session, conversation_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation_detail_response(detail)


@router.get(
    "/subscribers/{lead_id}",
    response_model=InboxConversationDetailResponse,
)
async def get_subscriber(
    lead_id: uuid.UUID,
    session: SessionDep,
) -> InboxConversationDetailResponse:
    detail = await get_inbox_subscriber_detail(session, lead_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Active subscriber not found.")
    return conversation_detail_response(detail)


@router.post(
    "/conversations/{conversation_id}/reply",
    response_model=InboxReplyResponse,
)
async def post_conversation_reply(
    conversation_id: uuid.UUID,
    request: InboxReplyRequest,
    session: SessionDep,
    settings: SettingsDep,
) -> InboxReplyResponse:
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    telegram_bot: Bot | None = None
    most_telegram_bot: Bot | None = None
    try:
        telegram_client: TelegramMessageClient | None = None
        most_telegram_client: TelegramMessageClient | None = None
        vk_client: VkMessageClient | None = None
        most_vk_client: VkMessageClient | None = None
        email_client = None
        selected_channels = request.channels or []
        if not selected_channels:
            if conversation.channel not in ("telegram", "telegram_most", "vk", "vk_most", "email"):
                raise HTTPException(
                    status_code=422,
                    detail=f"Unsupported inbox channel: {conversation.channel}",
                )
            selected_channels = [cast(ReplyChannel, conversation.channel)]
        if "telegram" in selected_channels:
            if not settings.telegram_bot_token:
                raise HTTPException(status_code=503, detail="Telegram client is not configured.")
            telegram_bot = create_telegram_bot(settings.telegram_bot_token, settings)
            telegram_client = telegram_bot
        if "telegram_most" in selected_channels:
            if not settings.most_telegram_bot_token:
                raise HTTPException(
                    status_code=503,
                    detail="Most Telegram client is not configured.",
                )
            most_telegram_bot = create_telegram_bot(settings.most_telegram_bot_token, settings)
            most_telegram_client = most_telegram_bot
        if "vk" in selected_channels:
            if not settings.vk_group_access_token:
                raise HTTPException(status_code=503, detail="VK client is not configured.")
            vk_client = HttpVkMessageClient(
                access_token=settings.vk_group_access_token,
                api_version=settings.vk_api_version,
            )
        if "vk_most" in selected_channels:
            if not settings.most_vk_group_access_token:
                raise HTTPException(status_code=503, detail="Most VK client is not configured.")
            most_vk_client = HttpVkMessageClient(
                access_token=settings.most_vk_group_access_token,
                api_version=settings.vk_api_version,
            )
        if "email" in selected_channels:
            try:
                email_client = build_email_provider_client(settings)
            except ValueError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            if email_client is None:
                raise HTTPException(status_code=503, detail="Email client is not configured.")

        messages = await send_inbox_reply(
            session=session,
            conversation_id=conversation_id,
            text=request.text,
            channels=request.channels,
            clients=ApiInboxSendClients(
                telegram_bot=telegram_client,
                most_telegram_bot=most_telegram_client,
                vk_client=vk_client,
                most_vk_client=most_vk_client,
                email_client=email_client,
                email_subject=settings.email_default_subject,
                public_base_url=settings.public_base_url,
                email_from_email=settings.email_from_email,
                email_from_name=settings.email_from_name,
                email_signature_image_url=settings.email_signature_image_url,
            ),
        )
        await session.commit()
        return InboxReplyResponse(
            messages=[
                message_response(
                    InboxMessageView(
                        id=message.id,
                        channel=message.channel,
                        direction=message.direction,
                        message_type=message.message_type,
                        body=message.body,
                        status=message.status,
                        created_at=message.created_at,
                        sent_at=message.sent_at,
                        metadata=message.metadata_ or {},
                    )
                )
                for message in messages
            ]
        )
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        if telegram_bot is not None:
            await telegram_bot.session.close()
        if most_telegram_bot is not None:
            await most_telegram_bot.session.close()


@router.post("/subscribers/{lead_id}/reply", response_model=InboxReplyResponse)
async def post_subscriber_reply(
    lead_id: uuid.UUID,
    request: InboxReplyRequest,
    session: SessionDep,
    settings: SettingsDep,
) -> InboxReplyResponse:
    detail = await get_inbox_subscriber_detail(session, lead_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Active subscriber not found.")

    selected_channels = request.channels or [cast(ReplyChannel, detail.conversation.channel)]
    telegram_bot: Bot | None = None
    most_telegram_bot: Bot | None = None
    try:
        telegram_client: TelegramMessageClient | None = None
        most_telegram_client: TelegramMessageClient | None = None
        vk_client: VkMessageClient | None = None
        most_vk_client: VkMessageClient | None = None
        email_client = None
        if "telegram" in selected_channels:
            if not settings.telegram_bot_token:
                raise HTTPException(status_code=503, detail="Telegram client is not configured.")
            telegram_bot = create_telegram_bot(settings.telegram_bot_token, settings)
            telegram_client = telegram_bot
        if "telegram_most" in selected_channels:
            if not settings.most_telegram_bot_token:
                raise HTTPException(
                    status_code=503,
                    detail="Most Telegram client is not configured.",
                )
            most_telegram_bot = create_telegram_bot(settings.most_telegram_bot_token, settings)
            most_telegram_client = most_telegram_bot
        if "vk" in selected_channels:
            if not settings.vk_group_access_token:
                raise HTTPException(status_code=503, detail="VK client is not configured.")
            vk_client = HttpVkMessageClient(
                access_token=settings.vk_group_access_token,
                api_version=settings.vk_api_version,
            )
        if "vk_most" in selected_channels:
            if not settings.most_vk_group_access_token:
                raise HTTPException(status_code=503, detail="Most VK client is not configured.")
            most_vk_client = HttpVkMessageClient(
                access_token=settings.most_vk_group_access_token,
                api_version=settings.vk_api_version,
            )
        if "email" in selected_channels:
            email_client = build_email_provider_client(settings)
            if email_client is None:
                raise HTTPException(status_code=503, detail="Email client is not configured.")

        messages = await send_inbox_subscriber_reply(
            session=session,
            lead_id=lead_id,
            text=request.text,
            channels=request.channels,
            clients=ApiInboxSendClients(
                telegram_bot=telegram_client,
                most_telegram_bot=most_telegram_client,
                vk_client=vk_client,
                most_vk_client=most_vk_client,
                email_client=email_client,
                email_subject=settings.email_default_subject,
                public_base_url=settings.public_base_url,
                email_from_email=settings.email_from_email,
                email_from_name=settings.email_from_name,
                email_signature_image_url=settings.email_signature_image_url,
            ),
        )
        await session.commit()
        return InboxReplyResponse(
            messages=[
                message_response(
                    InboxMessageView(
                        id=message.id,
                        channel=message.channel,
                        direction=message.direction,
                        message_type=message.message_type,
                        body=message.body,
                        status=message.status,
                        created_at=message.created_at,
                        sent_at=message.sent_at,
                        metadata=message.metadata_ or {},
                    )
                )
                for message in messages
            ]
        )
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        if telegram_bot is not None:
            await telegram_bot.session.close()
        if most_telegram_bot is not None:
            await most_telegram_bot.session.close()


@router.patch(
    "/conversations/{conversation_id}",
    response_model=InboxConversationResponse,
)
async def patch_conversation_status(
    conversation_id: uuid.UUID,
    request: InboxStatusRequest,
    session: SessionDep,
) -> InboxConversationResponse:
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    conversation.status = request.status
    await session.commit()
    detail = await get_inbox_conversation_detail(session, conversation_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation_response(detail.conversation)


@router.get("/database/leads", response_model=DatabaseLeadListResponse)
async def get_database_leads(
    session: SessionDep,
    q: str | None = None,
    source: str | None = None,
    exclude_source: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> DatabaseLeadListResponse:
    if limit < 1 or limit > 200:
        raise HTTPException(status_code=422, detail="Limit must be between 1 and 200.")
    if offset < 0:
        raise HTTPException(status_code=422, detail="Offset must be non-negative.")
    lead_list = await list_database_leads(
        session,
        query=q,
        source=source,
        exclude_source=exclude_source,
        limit=limit,
        offset=offset,
    )
    return database_lead_list_response(lead_list)


@router.get("/database/leads/export/columns", response_model=list[ExportColumnOption])
async def get_database_export_columns() -> list[ExportColumnOption]:
    return [
        ExportColumnOption(key=key, label=label)
        for key, label in XLSX_EXPORT_COLUMNS
    ]


@router.get("/database/leads/export")
async def export_database_leads(
    session: SessionDep,
    q: str | None = None,
    source: str | None = None,
    exclude_source: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    date_field: Literal["created_at", "getcourse_created_at"] = "created_at",
) -> Response:
    parsed_date_from = parse_export_boundary_date(date_from, is_end_of_day=False)
    parsed_date_to = parse_export_boundary_date(date_to, is_end_of_day=True)
    content = await export_database_leads_csv(
        session,
        query=q,
        source=source,
        exclude_source=exclude_source,
        date_from=parsed_date_from,
        date_to=parsed_date_to,
        date_field=date_field,
    )
    file_name = f"funnelhub-leads-{datetime.now(UTC).date().isoformat()}.csv"
    return Response(
        content=content.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


@router.get("/database/leads/export.xlsx")
async def export_database_leads_as_xlsx(
    session: SessionDep,
    q: str | None = None,
    source: str | None = None,
    exclude_source: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    date_field: Literal["created_at", "getcourse_created_at"] = "created_at",
    columns: str | None = None,
) -> Response:
    parsed_date_from = parse_export_boundary_date(date_from, is_end_of_day=False)
    parsed_date_to = parse_export_boundary_date(date_to, is_end_of_day=True)
    selected_columns = (
        [col.strip() for col in columns.split(",") if col.strip()]
        if columns
        else None
    )
    content = await export_database_leads_xlsx(
        session,
        query=q,
        source=source,
        exclude_source=exclude_source,
        date_from=parsed_date_from,
        date_to=parsed_date_to,
        date_field=date_field,
        columns=selected_columns,
    )
    file_name = f"funnelhub-leads-{datetime.now(UTC).date().isoformat()}.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


@router.post("/database/leads/enrich-metrika")
async def enrich_database_leads_metrika(
    session: SessionDep,
    settings: SettingsDep,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict[str, Any]:
    from funnelhub.services.metrika_enrichment import enrich_lead_utm_search_queries

    updated = await enrich_lead_utm_search_queries(
        session=session,
        settings=settings,
        date_from=date_from,
        date_to=date_to,
    )
    await session.commit()
    return {"status": "ok", "updated_count": updated}


@router.post("/database/leads/import/preview", response_model=ImportPreviewResponse)
async def preview_database_leads_import(
    session: SessionDep,
    file: UploadCsvFile,
) -> ImportPreviewResponse:
    file_name = file.filename or "leads.csv"
    if not (file_name.lower().endswith(".csv") or file_name.lower().endswith(".xlsx")):
        raise HTTPException(status_code=422, detail="Only CSV and XLSX files are supported.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="File is empty.")
    if len(content) > MAX_IMPORT_FILE_SIZE_BYTES:
        limit_mb = MAX_IMPORT_FILE_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"Размер файла превышает допустимый лимит {limit_mb} МБ.",
        )
    try:
        result = preview_import_file(file_name=file_name, content=content)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ImportPreviewResponse(
        headers=result.headers,
        rows=result.rows,
        suggested_mapping=result.suggested_mapping,
    )


@router.post("/database/leads/import", response_model=DatabaseImportResponse)
async def import_database_leads(
    session: SessionDep,
    file: UploadCsvFile,
    mapping: str = Form(...),
) -> DatabaseImportResponse:
    file_name = file.filename or "leads.csv"
    if not (file_name.lower().endswith(".csv") or file_name.lower().endswith(".xlsx")):
        raise HTTPException(status_code=422, detail="Only CSV and XLSX files are supported.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="File is empty.")
    if len(content) > MAX_IMPORT_FILE_SIZE_BYTES:
        limit_mb = MAX_IMPORT_FILE_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"Размер файла превышает допустимый лимит {limit_mb} МБ.",
        )
        
    try:
        mapping_dict = json.loads(mapping)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="Invalid mapping JSON.") from exc

    try:
        result = await execute_import_file(
            session,
            file_name=file_name,
            content=content,
            mapping=mapping_dict,
        )
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    await session.commit()
    return database_import_response(result)


@router.get(
    "/database/leads/import/batches",
    response_model=list[DatabaseImportBatchSummaryResponse],
)
async def get_import_batches(
    session: SessionDep,
) -> list[DatabaseImportBatchSummaryResponse]:
    batches = await list_import_batches(session, limit=20)
    return [database_import_batch_summary_response(b) for b in batches]


@router.get(
    "/database/leads/import/batches/{batch_id}",
    response_model=DatabaseImportBatchDetailResponse,
)
async def get_import_batch(
    batch_id: uuid.UUID,
    session: SessionDep,
) -> DatabaseImportBatchDetailResponse:
    detail = await get_import_batch_detail(session, batch_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Batch not found.")
    return DatabaseImportBatchDetailResponse(
        batch=database_import_batch_summary_response(detail.batch),
        errors=detail.errors,
    )


@router.get("/database/leads/{lead_id}", response_model=DatabaseLeadDetailResponse)
async def get_database_lead(
    lead_id: uuid.UUID,
    session: SessionDep,
    settings: SettingsDep,
    source: Literal["most-tsennostey"] | None = None,
) -> DatabaseLeadDetailResponse:
    detail = await get_database_lead_detail(session, lead_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Lead not found.")
    lead = await session.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")
    bot_link_token = await create_or_get_active_bot_link_token(session, lead)
    await session.commit()
    return database_lead_detail_response(
        detail,
        bot_links=database_bot_link_responses(settings, bot_link_token, source or lead.source),
    )


@router.put("/database/leads/{lead_id}/vk-id", response_model=DatabaseLeadDetailResponse)
async def put_database_lead_vk_id(
    lead_id: uuid.UUID,
    request: DatabaseLeadVkIdRequest,
    session: SessionDep,
    settings: SettingsDep,
    source: Literal["most-tsennostey"] | None = None,
) -> DatabaseLeadDetailResponse:
    try:
        await upsert_database_lead_vk_id(session, lead_id, request.vk_id)
    except ValueError as exc:
        await session.rollback()
        error_detail = str(exc)
        if error_detail == "Lead not found.":
            raise HTTPException(status_code=404, detail=error_detail) from exc
        raise HTTPException(status_code=422, detail=error_detail) from exc

    lead = await session.get(Lead, lead_id)
    if lead is None:
        await session.rollback()
        raise HTTPException(status_code=404, detail="Lead not found.")
    bot_link_token = await create_or_get_active_bot_link_token(session, lead)
    detail = await get_database_lead_detail(session, lead_id)
    if detail is None:
        await session.rollback()
        raise HTTPException(status_code=404, detail="Lead not found.")

    await session.commit()
    return database_lead_detail_response(
        detail,
        bot_links=database_bot_link_responses(settings, bot_link_token, source or lead.source),
    )


@router.patch(
    "/database/leads/{lead_id}/quality-status",
    response_model=DatabaseLeadQualityStatusResponse,
)
async def patch_database_lead_quality_status(
    lead_id: uuid.UUID,
    request: DatabaseLeadQualityStatusRequest,
    session: SessionDep,
    settings: SettingsDep,
) -> DatabaseLeadQualityStatusResponse:
    try:
        saved_status = await set_lead_quality_status(
            session,
            lead_id=lead_id,
            quality_status=request.quality_status,
            source="admin_ui",
        )
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    enqueued = await enqueue_google_sheets_lead_status_sync(
        session=session,
        settings=settings,
        lead_id=lead_id,
        quality_status=saved_status,
    )
    await session.commit()
    return DatabaseLeadQualityStatusResponse(
        lead_id=lead_id,
        quality_status=saved_status,
        sheets_sync_enqueued=enqueued,
    )


@router.delete("/database/leads/{lead_id}")
async def delete_database_lead_endpoint(
    lead_id: uuid.UUID,
    session: SessionDep,
) -> Response:
    try:
        await delete_database_lead(session, lead_id)
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(status_code=204)


def conversation_response(summary: InboxConversationSummary) -> InboxConversationResponse:
    return InboxConversationResponse(
        id=summary.id,
        lead_id=summary.lead_id,
        channel=summary.channel,
        status=summary.status,
        last_message_at=summary.last_message_at,
        lead_name=summary.lead_name,
        lead_status=summary.lead_status,
        email=summary.email,
        phone=summary.phone,
        identity_display_name=summary.identity_display_name,
        identity_username=summary.identity_username,
        is_subscribed=summary.is_subscribed,
        last_message_body=summary.last_message_body,
        last_message_direction=summary.last_message_direction,
        unread_count=summary.unread_count,
    )


def message_response(message: InboxMessageView) -> InboxMessageResponse:
    return InboxMessageResponse(
        id=message.id,
        channel=message.channel,
        direction=message.direction,
        message_type=message.message_type,
        body=message.body,
        status=message.status,
        created_at=message.created_at,
        sent_at=message.sent_at,
        metadata=message.metadata,
    )


def reply_channel_response(
    option: InboxReplyChannelOption,
) -> InboxReplyChannelResponse:
    return InboxReplyChannelResponse(
        channel=option.channel,
        label=option.label,
        detail=option.detail,
        is_default=option.is_default,
    )


def conversation_detail_response(
    detail: InboxConversationDetail,
) -> InboxConversationDetailResponse:
    return InboxConversationDetailResponse(
        conversation=conversation_response(detail.conversation),
        messages=[message_response(message) for message in detail.messages],
        reply_channels=[reply_channel_response(option) for option in detail.reply_channels],
    )


def database_lead_response(lead: DatabaseLeadSummary) -> DatabaseLeadResponse:
    return DatabaseLeadResponse(
        id=lead.id,
        getcourse_user_id=lead.getcourse_user_id,
        name=lead.name,
        email=lead.email,
        phone=lead.phone,
        city=lead.city,
        country=lead.country,
        source=lead.source,
        article_title=lead.article_title,
        article_url=lead.article_url,
        status=lead.status,
        created_at=lead.created_at,
        updated_at=lead.updated_at,
        telegram=lead.telegram,
        vk=lead.vk,
        has_telegram=lead.has_telegram,
        has_vk=lead.has_vk,
        conversations_count=lead.conversations_count,
        messages_count=lead.messages_count,
        quality_status=lead.quality_status,
    )


def database_lead_list_response(lead_list: DatabaseLeadList) -> DatabaseLeadListResponse:
    return DatabaseLeadListResponse(
        items=[database_lead_response(item) for item in lead_list.items],
        total=lead_list.total,
        limit=lead_list.limit,
        offset=lead_list.offset,
    )


def database_lead_detail_response(
    detail: DatabaseLeadDetail,
    *,
    bot_links: list[DatabaseBotLinkResponse] | None = None,
) -> DatabaseLeadDetailResponse:
    return DatabaseLeadDetailResponse(
        lead=database_lead_response(detail.lead),
        bot_links=bot_links or [],
        profile_fields=detail.profile_fields,
        contacts=detail.contacts,
        identities=detail.identities,
        external_ids=detail.external_ids,
        utm_snapshots=detail.utm_snapshots,
        custom_fields=detail.custom_fields,
        consents=detail.consents,
        email_subscriptions=detail.email_subscriptions,
        funnel_states=detail.funnel_states,
        recent_messages=detail.recent_messages,
        raw_getcourse_data=detail.raw_getcourse_data,
        quiz=detail.quiz,
    )


def database_bot_link_responses(
    settings: Settings,
    bot_link_token: BotLinkToken,
    lead_source: str | None,
) -> list[DatabaseBotLinkResponse]:
    token = bot_link_token.token
    expires_at = bot_link_token.expires_at
    links: list[DatabaseBotLinkResponse] = []
    is_most_lead = lead_source == MOST_TSENNOSTEY_SOURCE

    # 1. Страница после заявки (выбор мессенджера и описание подарков)
    page_link = build_join_url(settings, token)
    links.append(
        DatabaseBotLinkResponse(
            channel="page",
            label="Страница после заявки",
            url=page_link,
            token=token,
            expires_at=expires_at,
        )
    )

    # 2. Telegram транзитная ссылка (автоматически пробрасывает tg:// без потерь)
    telegram_launch = (
        build_most_telegram_launch_link(settings, token)
        if is_most_lead
        else build_telegram_launch_link(settings, token)
    )
    telegram_direct = (
        build_most_telegram_deep_link(settings, token)
        if is_most_lead
        else build_telegram_deep_link(settings, token)
    )
    telegram_link = telegram_launch or telegram_direct
    if telegram_link:
        links.append(
            DatabaseBotLinkResponse(
                channel="telegram",
                label="Telegram — Мост ценностей" if is_most_lead else "Telegram",
                url=telegram_link,
                token=token,
                expires_at=expires_at,
            )
        )

    # 3. ВКонтакте ссылка запуска
    vk_link = (
        build_most_vk_deep_link(settings, token)
        if is_most_lead
        else build_vk_launch_link(settings, token)
    )
    if vk_link:
        links.append(
            DatabaseBotLinkResponse(
                channel="vk",
                label="ВКонтакте — Мост ценностей" if is_most_lead else "ВКонтакте",
                url=vk_link,
                token=token,
                expires_at=expires_at,
            )
        )
    return links


def database_import_response(result: DatabaseImportResult) -> DatabaseImportResponse:
    return DatabaseImportResponse(
        batch_id=result.batch_id,
        total_rows=result.total_rows,
        processed_rows=result.processed_rows,
        failed_rows=result.failed_rows,
        created_rows=result.created_rows,
        updated_rows=result.updated_rows,
        errors=result.errors,
    )


def database_import_batch_summary_response(
    summary: DatabaseImportBatchSummary,
) -> DatabaseImportBatchSummaryResponse:
    return DatabaseImportBatchSummaryResponse(
        id=summary.id,
        file_name=summary.file_name,
        file_format=summary.file_format,
        status=summary.status,
        total_rows=summary.total_rows,
        processed_rows=summary.processed_rows,
        failed_rows=summary.failed_rows,
        created_at=summary.created_at,
    )
