from __future__ import annotations

import csv
import io
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from openpyxl import Workbook, load_workbook  # type: ignore[import-untyped]
from openpyxl.styles import Alignment, Font, PatternFill  # type: ignore[import-untyped]
from sqlalchemy import Select, and_, false, func, not_, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from funnelhub.db.models import (
    Conversation,
    EmailSubscription,
    Event,
    FunnelState,
    ImportBatch,
    ImportRow,
    Lead,
    LeadConsent,
    LeadContact,
    LeadCustomField,
    LeadExternalId,
    LeadPostSubmitTask,
    LeadTag,
    LeadUtm,
    Message,
    MessengerIdentity,
)
from funnelhub.services.getcourse_webhook import (
    ADDITIONAL_FIELD_LABELS,
    CONSENT_CUSTOM_FIELD_MAPPING,
    human_custom_field_label,
    ingest_getcourse_webhook,
    normalize_bool,
)
from funnelhub.services.lead_tags import (
    QUALITY_TAG_SPAM,
    QUALITY_TAG_TARGET,
    LeadQualityStatus,
    normalize_quality_tag,
)

CSV_EXPORT_COLUMNS = [
    "lead_id",
    "getcourse_user_id",
    "name",
    "first_name",
    "last_name",
    "email",
    "phone",
    "city",
    "country",
    "source",
    "article_title",
    "article_url",
    "status",
    "telegram",
    "vk",
    "conversations_count",
    "messages_count",
    "created_at",
    "updated_at",
]
XLSX_EXPORT_COLUMNS = [
    ("lead_id", "ID FunnelHub"),
    ("getcourse_user_id", "ID GetCourse"),
    ("name", "Имя"),
    ("email", "Email"),
    ("phone", "Телефон"),
    ("country", "Страна"),
    ("city", "Город"),
    ("source", "Источник"),
    ("article_title", "Статья блога"),
    ("article_url", "Ссылка на статью"),
    ("registration_type", "Тип регистрации"),
    ("getcourse_created_at", "Создан в GetCourse"),
    ("getcourse_last_activity_at", "Последняя активность GetCourse"),
    ("status", "Статус"),
    ("telegram", "Telegram"),
    ("vk", "VK"),
    ("utm_source", "utm_source"),
    ("utm_medium", "utm_medium"),
    ("utm_campaign", "utm_campaign"),
    ("search_query", "Поисковый запрос / Ключевое слово"),
    ("utm_content", "utm_content"),
    ("utm_group", "utm_group"),
    ("yclid", "Yandex Direct Click ID"),
    ("metrika_client_id", "Yandex Metrika ClientID"),
    ("metrika_visit_id", "Yandex Metrika Visit ID"),
    ("vk_id", "VK-ID из GetCourse"),
    ("getcourse_groups", "Группы GetCourse"),
    ("partner", "От партнера"),
    ("partner_id", "ID партнера"),
    ("partner_email", "Email партнера"),
    ("partner_name", "ФИО партнера"),
    ("manager_name", "ФИО менеджера"),
    ("consents", "Согласия"),
    ("custom_fields", "Дополнительные поля"),
    ("conversations_count", "Диалогов"),
    ("messages_count", "Сообщений"),
    ("created_at", "Создан в FunnelHub"),
    ("updated_at", "Обновлен в FunnelHub"),
]

IMPORT_FIELD_ALIASES = {
    "gc_user_id": ("gc_user_id", "getcourse_user_id", "id", "ID", "GetCourse ID"),
    "name": ("name", "full_name", "ФИО", "Name"),
    "first_name": ("first_name", "Имя", "Имя пользователя", "First name"),
    "last_name": ("last_name", "Фамилия", "Last name"),
    "email": ("email", "Email", "E-mail", "Почта", "Эл. почта"),
    "phone": ("phone", "Телефон", "Phone", "Номер телефона"),
    "city": ("city", "Город", "City"),
    "country": ("country", "Страна", "Country"),
    "source": ("source", "Источник", "Source", "Откуда пришел"),
    "registration_type": ("registration_type", "Тип регистрации"),
    "created": ("created", "created_at", "Создан"),
    "last_activity": ("last_activity", "last_activity_at", "Последняя активность"),
    "utm_source": ("utm_source",),
    "utm_medium": ("utm_medium",),
    "utm_campaign": ("utm_campaign",),
    "utm_term": ("utm_term",),
    "utm_content": ("utm_content",),
    "utm_group": ("utm_group",),
    "vk_id": ("vk_id", "VK-ID"),
    "getcourse_groups": ("getcourse_groups", "id групп пользователя/дата добавления"),
}
GETCOURSE_EXPORT_CONSENT_FIELD_KEYS = tuple(CONSENT_CUSTOM_FIELD_MAPPING)

MAX_IMPORT_FILE_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB
MAX_IMPORT_ROWS: int = 5_000


@dataclass(frozen=True)
class DatabaseLeadSummary:
    id: uuid.UUID
    getcourse_user_id: int | None
    name: str | None
    email: str | None
    phone: str | None
    city: str | None
    country: str | None
    source: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    telegram: str | None
    vk: str | None
    conversations_count: int
    messages_count: int
    has_telegram: bool = False
    has_vk: bool = False
    article_title: str | None = None
    article_url: str | None = None
    quality_status: LeadQualityStatus | None = None


@dataclass(frozen=True)
class DatabaseLeadDetail:
    lead: DatabaseLeadSummary
    profile_fields: list[dict[str, Any]]
    contacts: list[dict[str, Any]]
    identities: list[dict[str, Any]]
    external_ids: list[dict[str, Any]]
    utm_snapshots: list[dict[str, Any]]
    custom_fields: list[dict[str, Any]]
    consents: list[dict[str, Any]]
    email_subscriptions: list[dict[str, Any]]
    funnel_states: list[dict[str, Any]]
    recent_messages: list[dict[str, Any]]
    raw_getcourse_data: dict[str, Any]
    quiz: dict[str, Any] | None = None


@dataclass(frozen=True)
class DatabaseLeadList:
    items: list[DatabaseLeadSummary]
    total: int
    limit: int
    offset: int


@dataclass(frozen=True)
class DatabaseImportResult:
    batch_id: uuid.UUID
    total_rows: int
    processed_rows: int
    failed_rows: int
    created_rows: int
    updated_rows: int
    errors: list[dict[str, Any]]


@dataclass(frozen=True)
class ImportPreviewResult:
    headers: list[str]
    rows: list[list[str]]
    suggested_mapping: dict[str, str]


@dataclass(frozen=True)
class DatabaseImportBatchSummary:
    id: uuid.UUID
    file_name: str
    file_format: str
    status: str
    total_rows: int
    processed_rows: int
    failed_rows: int
    created_at: datetime


@dataclass(frozen=True)
class DatabaseImportBatchDetail:
    batch: DatabaseImportBatchSummary
    errors: list[dict[str, Any]]


async def list_database_leads(
    session: AsyncSession,
    *,
    query: str | None = None,
    source: str | None = None,
    exclude_source: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    date_field: Literal["created_at", "getcourse_created_at"] = "created_at",
    limit: int = 50,
    offset: int = 0,
) -> DatabaseLeadList:
    clean_query = query.strip() if query else None
    base_statement = build_lead_summary_query()
    count_statement = select(func.count()).select_from(Lead)

    if clean_query:
        search_filter = build_lead_search_filter(clean_query)
        base_statement = base_statement.where(search_filter)
        count_statement = count_statement.where(search_filter)

    if source:
        source_filter = lead_source_filter(source)
        base_statement = base_statement.where(source_filter)
        count_statement = count_statement.where(source_filter)
    if exclude_source:
        source_filter = lead_exclude_source_filter(exclude_source)
        base_statement = base_statement.where(source_filter)
        count_statement = count_statement.where(source_filter)

    target_date_col = (
        Lead.getcourse_created_at
        if date_field == "getcourse_created_at"
        else Lead.created_at
    )
    if date_from is not None:
        base_statement = base_statement.where(target_date_col >= date_from)
        count_statement = count_statement.where(target_date_col >= date_from)
    if date_to is not None:
        base_statement = base_statement.where(target_date_col <= date_to)
        count_statement = count_statement.where(target_date_col <= date_to)

    total = int(await session.scalar(count_statement) or 0)
    rows = (
        await session.execute(
            apply_database_leads_ordering(base_statement).limit(limit).offset(offset)
        )
    ).all()
    return DatabaseLeadList(
        items=[row_to_lead_summary(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def apply_database_leads_ordering(
    statement: Select[tuple[Any, ...]],
) -> Select[tuple[Any, ...]]:
    """Хронология базы по дате регистрации (getcourse_created_at / created_at)
    с поднятием наверх лидов по дате последней живой заявки с сайта/лендингов.
    Фоновый импорт CSV/XLSX и GC enrichment порядок старой базы не нарушают."""
    last_landing_subq = (
        select(
            Event.lead_id.label("lead_id"),
            func.max(Event.occurred_at).label("max_at"),
        )
        .where(Event.event_type == "landing.application.received")
        .group_by(Event.lead_id)
        .subquery()
    )
    last_task_subq = (
        select(
            LeadPostSubmitTask.lead_id.label("lead_id"),
            func.max(LeadPostSubmitTask.created_at).label("max_at"),
        )
        .where(LeadPostSubmitTask.task_type == "getcourse_consultation_submission")
        .group_by(LeadPostSubmitTask.lead_id)
        .subquery()
    )
    base_reg_at = func.coalesce(Lead.getcourse_created_at, Lead.created_at)
    effective_sort_at = func.greatest(
        base_reg_at,
        func.coalesce(last_landing_subq.c.max_at, base_reg_at),
        func.coalesce(last_task_subq.c.max_at, base_reg_at),
    )
    return (
        statement.outerjoin(last_landing_subq, last_landing_subq.c.lead_id == Lead.id)
        .outerjoin(last_task_subq, last_task_subq.c.lead_id == Lead.id)
        .order_by(
            effective_sort_at.desc(),
            base_reg_at.desc(),
            Lead.id.asc(),
        )
    )


async def get_database_lead_detail(
    session: AsyncSession,
    lead_id: uuid.UUID,
) -> DatabaseLeadDetail | None:
    row = (
        await session.execute(build_lead_summary_query().where(Lead.id == lead_id))
    ).one_or_none()
    if row is None:
        return None

    contacts = (
        await session.scalars(
            select(LeadContact)
            .where(LeadContact.lead_id == lead_id)
            .order_by(LeadContact.created_at)
        )
    ).all()
    identities = (
        await session.scalars(
            select(MessengerIdentity)
            .where(MessengerIdentity.lead_id == lead_id)
            .order_by(MessengerIdentity.channel)
        )
    ).all()
    external_ids = (
        await session.scalars(
            select(LeadExternalId)
            .where(LeadExternalId.lead_id == lead_id)
            .order_by(LeadExternalId.provider)
        )
    ).all()
    utm_snapshots = (
        await session.scalars(
            select(LeadUtm)
            .where(LeadUtm.lead_id == lead_id, LeadUtm.source_kind != "getcourse_system")
            .order_by(LeadUtm.created_at.desc())
        )
    ).all()
    custom_fields = (
        await session.scalars(
            select(LeadCustomField)
            .where(LeadCustomField.lead_id == lead_id)
            .order_by(LeadCustomField.field_position, LeadCustomField.field_key)
        )
    ).all()
    consents = (
        await session.scalars(
            select(LeadConsent)
            .where(LeadConsent.lead_id == lead_id)
            .order_by(LeadConsent.consent_type)
        )
    ).all()
    email_subscriptions = (
        await session.scalars(
            select(EmailSubscription)
            .where(EmailSubscription.lead_id == lead_id)
            .order_by(EmailSubscription.created_at.desc())
        )
    ).all()
    funnel_states = (
        await session.scalars(
            select(FunnelState)
            .where(FunnelState.lead_id == lead_id)
            .order_by(FunnelState.created_at)
        )
    ).all()
    messages = (
        await session.scalars(
            select(Message)
            .where(Message.lead_id == lead_id)
            .order_by(Message.created_at.desc())
            .limit(20)
        )
    ).all()

    lead = await session.get(Lead, lead_id)
    if lead is None:
        return None

    return DatabaseLeadDetail(
        lead=row_to_lead_summary(row),
        profile_fields=lead_profile_fields(lead),
        contacts=[
            {
                "type": contact.contact_type,
                "value": contact.value,
                "is_primary": contact.is_primary,
                "is_verified": contact.is_verified,
            }
            for contact in contacts
        ],
        identities=[
            {
                "channel": identity.channel,
                "external_user_id": identity.external_user_id,
                "username": identity.username,
                "display_name": identity.display_name,
                "is_subscribed": identity.is_subscribed,
            }
            for identity in identities
        ],
        external_ids=[
            {
                "provider": item.provider,
                "external_id": item.external_id,
            }
            for item in external_ids
        ],
        utm_snapshots=[
            {
                "source_kind": item.source_kind,
                "utm_source": item.utm_source,
                "utm_medium": item.utm_medium,
                "utm_campaign": item.utm_campaign,
                "utm_term": item.utm_term,
                "search_query": item.search_query,
                "utm_content": item.utm_content,
                "utm_group": item.utm_group,
                "yclid": item.yclid,
                "metrika_client_id": item.metrika_client_id,
                "metrika_visit_id": item.metrika_visit_id,
                "device_fingerprint": item.device_fingerprint,
                "created_at": item.created_at,
            }
            for item in utm_snapshots
        ],
        custom_fields=[
            {
                "key": field.field_key,
                "label": field.field_label or human_field_label(field.field_key),
                "value": field.value,
                "normalized_bool": field.normalized_bool,
                "position": field.field_position,
            }
            for field in custom_fields
        ],
        consents=[
            {
                "type": consent.consent_type,
                "is_granted": consent.is_granted,
                "granted_at": consent.granted_at,
                "revoked_at": consent.revoked_at,
                "metadata": consent.metadata_ or {},
            }
            for consent in consents
        ],
        email_subscriptions=[
            {
                "email": subscription.email,
                "status": subscription.status,
                "provider": subscription.provider,
                "subscribed_at": subscription.subscribed_at,
                "unsubscribed_at": subscription.unsubscribed_at,
            }
            for subscription in email_subscriptions
        ],
        funnel_states=[
            {
                "funnel_key": state.funnel_key,
                "channel": state.channel,
                "status": state.status,
                "current_step_key": state.current_step_key,
                "next_run_at": state.next_run_at,
                "completed_at": state.completed_at,
            }
            for state in funnel_states
        ],
        recent_messages=[
            {
                "id": str(message.id),
                "channel": message.channel,
                "direction": message.direction,
                "body": message.body,
                "status": message.status,
                "created_at": message.created_at,
            }
            for message in messages
        ],
        raw_getcourse_data=lead.raw_getcourse_data or {},
        quiz=extract_quiz_detail(
            custom_fields,
            lead.raw_getcourse_data or {},
            lead_source=lead.source,
        ),
    )


def extract_quiz_detail(
    custom_fields: Sequence[LeadCustomField],
    raw_data: dict[str, Any],
    *,
    lead_source: str | None = None,
) -> dict[str, Any] | None:
    cf_map = {field.field_key: field.value for field in custom_fields if field.value}
    status = cf_map.get("quiz_status") or raw_data.get("quiz_status")
    messenger = cf_map.get("quiz_messenger") or raw_data.get("quiz_messenger")
    known = cf_map.get("quiz_known") or raw_data.get("quiz_known")
    goal = cf_map.get("quiz_goal") or raw_data.get("quiz_goal")
    training = cf_map.get("quiz_training") or raw_data.get("quiz_training")

    has_any_answer = any([messenger, known, goal, training])
    has_all_answers = bool(messenger and known and goal and training)

    if lead_source == "blog" and not has_any_answer:
        return None
    if not status and not has_any_answer:
        return None
    if status == "completed" and not has_any_answer:
        return None

    if status == "draft":
        return {
            "status": "draft",
            "is_completed": False,
            "messenger": None,
            "known": None,
            "goal": None,
            "training": None,
        }

    is_completed = (status == "completed") or has_all_answers
    return {
        "status": "completed" if is_completed else "draft",
        "is_completed": is_completed,
        "messenger": messenger,
        "known": known,
        "goal": goal,
        "training": training,
    }


async def upsert_database_lead_vk_id(
    session: AsyncSession,
    lead_id: uuid.UUID,
    vk_id: str,
) -> None:
    lead = await session.get(Lead, lead_id)
    if lead is None:
        raise ValueError("Lead not found.")

    normalized_vk_id = normalize_vk_external_id(vk_id)
    conflicting_external_id = await session.scalar(
        select(LeadExternalId).where(
            LeadExternalId.provider == "getcourse_vk_id",
            LeadExternalId.external_id == normalized_vk_id,
            LeadExternalId.lead_id != lead_id,
        )
    )
    if conflicting_external_id is not None:
        raise ValueError("VK-ID is already linked to another lead.")

    existing_external_ids = (
        await session.scalars(
            select(LeadExternalId)
            .where(
                LeadExternalId.lead_id == lead_id,
                LeadExternalId.provider == "getcourse_vk_id",
            )
            .order_by(LeadExternalId.created_at)
        )
    ).all()
    if existing_external_ids:
        primary_external_id = existing_external_ids[0]
        primary_external_id.external_id = normalized_vk_id
        primary_external_id.metadata_ = {"source": "inbox_manual_edit"}
        for duplicate in existing_external_ids[1:]:
            await session.delete(duplicate)
    else:
        session.add(
            LeadExternalId(
                id=uuid.uuid4(),
                lead_id=lead_id,
                provider="getcourse_vk_id",
                external_id=normalized_vk_id,
                metadata_={"source": "inbox_manual_edit"},
            )
        )

    custom_field = await session.scalar(
        select(LeadCustomField).where(
            LeadCustomField.lead_id == lead_id,
            LeadCustomField.source == "getcourse",
            LeadCustomField.field_key == "vk_id",
        )
    )
    raw_data = {
        "field_key": "vk_id",
        "value": normalized_vk_id,
        "source": "inbox_manual_edit",
    }
    if custom_field is None:
        session.add(
            LeadCustomField(
                id=uuid.uuid4(),
                lead_id=lead_id,
                source="getcourse",
                field_key="vk_id",
                field_label=human_custom_field_label("vk_id"),
                value=normalized_vk_id,
                normalized_bool=normalize_bool(normalized_vk_id),
                raw_data=raw_data,
            )
        )
    else:
        custom_field.field_label = human_custom_field_label("vk_id")
        custom_field.value = normalized_vk_id
        custom_field.normalized_bool = normalize_bool(normalized_vk_id)
        custom_field.raw_data = raw_data

    await session.flush()


def normalize_vk_external_id(vk_id: str) -> str:
    cleaned = vk_id.strip()
    if cleaned.startswith("id") and cleaned[2:].isdigit():
        cleaned = cleaned[2:]
    if not cleaned.isdigit():
        raise ValueError("VK-ID must contain only digits.")
    if len(cleaned) > 20:
        raise ValueError("VK-ID is too long.")
    if int(cleaned) <= 0:
        raise ValueError("VK-ID must be positive.")
    return cleaned


DANGEROUS_FORMULA_PREFIXES = ("=", "@", "\t", "\r")


def sanitize_spreadsheet_cell(value: Any) -> Any:
    """Escape formula injection characters in spreadsheet exports (CWE-1236 / OWASP)."""
    if isinstance(value, str):
        stripped = value.lstrip()
        if stripped.startswith(DANGEROUS_FORMULA_PREFIXES):
            return f"'{value}"
        if stripped.startswith(("+", "-")):
            rest = stripped[1:].translate(str.maketrans("", "", " -.,()"))
            if not rest or not rest.isdigit():
                return f"'{value}"
    return value



async def export_database_leads_csv(
    session: AsyncSession,
    *,
    query: str | None = None,
    source: str | None = None,
    exclude_source: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    date_field: Literal["created_at", "getcourse_created_at"] = "created_at",
    limit: int = 50_000,
) -> str:
    lead_list = await list_database_leads(
        session,
        query=query,
        source=source,
        exclude_source=exclude_source,
        date_from=date_from,
        date_to=date_to,
        date_field=date_field,
        limit=limit,
        offset=0,
    )
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=CSV_EXPORT_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for lead in lead_list.items:
        row = lead_export_row(lead)
        sanitized_row = {k: sanitize_spreadsheet_cell(v) for k, v in row.items()}
        writer.writerow(sanitized_row)
    return output.getvalue()


async def export_database_leads_xlsx(
    session: AsyncSession,
    *,
    query: str | None = None,
    source: str | None = None,
    exclude_source: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    date_field: Literal["created_at", "getcourse_created_at"] = "created_at",
    columns: list[str] | None = None,
    limit: int = 50_000,
) -> bytes:
    lead_list = await list_database_leads(
        session,
        query=query,
        source=source,
        exclude_source=exclude_source,
        date_from=date_from,
        date_to=date_to,
        date_field=date_field,
        limit=limit,
        offset=0,
    )
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Лиды"

    valid_columns_dict = dict(XLSX_EXPORT_COLUMNS)
    if columns:
        selected_columns = [
            (key, valid_columns_dict[key])
            for key in columns
            if key in valid_columns_dict
        ]
        if not selected_columns:
            selected_columns = list(XLSX_EXPORT_COLUMNS)
    else:
        selected_columns = list(XLSX_EXPORT_COLUMNS)

    headers = [label for _, label in selected_columns]
    sheet.append(headers)

    header_fill = PatternFill("solid", fgColor="24483C")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical="top", wrap_text=True)

    for lead in lead_list.items:
        detail = await get_database_lead_detail(session, lead.id)
        if detail is None:
            continue
        export_row = xlsx_export_row(detail)
        sheet.append(
            [xlsx_cell_value(export_row.get(key, "")) for key, _ in selected_columns]
        )

    for column_cells in sheet.columns:
        first_cell = column_cells[0]
        column_letter = first_cell.column_letter
        max_length = max(
            len(str(cell.value)) if cell.value is not None else 0 for cell in column_cells
        )
        sheet.column_dimensions[column_letter].width = min(max(max_length + 2, 12), 42)
        for cell in column_cells:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def read_import_file_rows(
    file_name: str,
    content: bytes,
    *,
    max_rows: int | None = None,
    max_file_size_bytes: int | None = None,
) -> tuple[list[str], list[list[str]], str | None]:
    limit_rows = max_rows if max_rows is not None else MAX_IMPORT_ROWS
    limit_size = (
        max_file_size_bytes if max_file_size_bytes is not None else MAX_IMPORT_FILE_SIZE_BYTES
    )

    if len(content) > limit_size:
        limit_mb = limit_size // (1024 * 1024)
        raise ValueError(f"Размер файла превышает допустимый лимит {limit_mb} МБ.")

    if file_name.lower().endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = wb.active
        rows_iter = sheet.iter_rows(values_only=True)
        try:
            raw_headers = next(rows_iter)
        except StopIteration:
            raise ValueError("XLSX file is empty.") from None
        if not raw_headers:
            raise ValueError("XLSX file must contain a header row.")
            
        headers = normalize_import_headers(
            [str(cell) if cell is not None else "" for cell in raw_headers]
        )
        
        rows: list[list[str]] = []
        for row in rows_iter:
            # Игнорируем полностью пустые строки
            if not any(cell is not None and str(cell).strip() for cell in row):
                continue
            if len(rows) >= limit_rows:
                raise ValueError(
                    f"Файл содержит более {limit_rows} строк. "
                    f"Максимальный лимит для одного импорта: {limit_rows} строк."
                )
            rows.append(
                normalize_import_row_values(
                    [str(cell) if cell is not None else "" for cell in row],
                    len(headers),
                )
            )
        return headers, rows, None
    else:
        text = decode_csv_content(content)
        delimiter = detect_csv_delimiter(text)
        csv_reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        try:
            headers = next(csv_reader)
        except StopIteration:
            raise ValueError("CSV file is empty.") from None
        if not headers:
            raise ValueError("CSV file must contain a header row.")
            
        headers = normalize_import_headers(headers)
        rows = []
        for row in csv_reader:
            # Игнорируем полностью пустые строки
            if not any(str(cell).strip() for cell in row):
                continue
            if len(rows) >= limit_rows:
                raise ValueError(
                    f"Файл содержит более {limit_rows} строк. "
                    f"Максимальный лимит для одного импорта: {limit_rows} строк."
                )
            rows.append(normalize_import_row_values(row, len(headers)))
        return headers, rows, delimiter


def suggest_import_mapping(headers: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for header in headers:
        cleaned = header.strip()
        if not cleaned:
            continue
        if cleaned.startswith("custom_"):
            mapping[header] = cleaned
            continue
        matched_key = None
        for key, aliases in IMPORT_FIELD_ALIASES.items():
            if cleaned.lower() in [a.lower() for a in aliases]:
                matched_key = key
                break
        if matched_key:
            mapping[header] = matched_key
    return mapping


def preview_import_file(
    file_name: str,
    content: bytes,
    *,
    max_rows: int | None = None,
    max_file_size_bytes: int | None = None,
) -> ImportPreviewResult:
    headers, rows, _ = read_import_file_rows(
        file_name,
        content,
        max_rows=max_rows,
        max_file_size_bytes=max_file_size_bytes,
    )
    suggested_mapping = suggest_import_mapping(headers)
    return ImportPreviewResult(
        headers=headers,
        rows=rows[:5],
        suggested_mapping=suggested_mapping,
    )


async def execute_import_file(
    session: AsyncSession,
    *,
    file_name: str,
    content: bytes,
    mapping: dict[str, str],
    max_rows: int | None = None,
    max_file_size_bytes: int | None = None,
) -> DatabaseImportResult:
    headers, all_rows, delimiter = read_import_file_rows(
        file_name,
        content,
        max_rows=max_rows,
        max_file_size_bytes=max_file_size_bytes,
    )
    
    file_format = "xlsx" if file_name.lower().endswith(".xlsx") else "csv"
    
    batch = ImportBatch(
        id=uuid.uuid4(),
        source="inbox",
        file_name=file_name,
        file_format=file_format,
        encoding="utf-8-sig" if file_format == "csv" else None,
        delimiter=delimiter,
        status="processing",
        metadata_={"fieldnames": headers, "mapping": mapping},
    )
    session.add(batch)
    await session.flush()

    total_rows = 0
    processed_rows = 0
    failed_rows = 0
    created_rows = 0
    updated_rows = 0
    errors: list[dict[str, Any]] = []

    for row_number, values in enumerate(all_rows, start=2):
        total_rows += 1
        
        row_dict = {
            header: values[index] if index < len(values) else ""
            for index, header in enumerate(headers)
        }
        
        payload: dict[str, Any] = {}
        for header, target_key in mapping.items():
            value = clean_import_value(row_dict.get(header))
            if value is not None:
                payload[target_key] = value

        import_row = ImportRow(
            id=uuid.uuid4(),
            batch_id=batch.id,
            row_number=row_number,
            raw_data={k: v for k, v in row_dict.items() if v},
            errors=[],
        )
        session.add(import_row)

        try:
            if not has_import_identity(payload):
                raise ValueError("Row must include gc_user_id, email, or phone.")
            result = await ingest_getcourse_webhook(
                session,
                payload,
                preserve_updated_at=True,
            )
            import_row.lead_id = result.lead_id
            import_row.status = "imported"
            processed_rows += 1
            if result.created:
                created_rows += 1
            else:
                updated_rows += 1
        except ValueError as exc:
            failed_rows += 1
            error = {"row_number": row_number, "message": str(exc)}
            import_row.status = "failed"
            import_row.errors = [error]
            errors.append(error)

    batch.total_rows = total_rows
    batch.processed_rows = processed_rows
    batch.failed_rows = failed_rows
    batch.status = "completed" if processed_rows > 0 else "failed"
    batch.metadata_ = {
        **(batch.metadata_ or {}),
        "created_rows": created_rows,
        "updated_rows": updated_rows,
    }
    return DatabaseImportResult(
        batch_id=batch.id,
        total_rows=total_rows,
        processed_rows=processed_rows,
        failed_rows=failed_rows,
        created_rows=created_rows,
        updated_rows=updated_rows,
        errors=errors[:20],
    )


async def list_import_batches(
    session: AsyncSession,
    limit: int = 20,
) -> list[DatabaseImportBatchSummary]:
    rows = (
        await session.execute(
            select(ImportBatch)
            .where(ImportBatch.source == "inbox")
            .order_by(ImportBatch.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    
    return [
        DatabaseImportBatchSummary(
            id=row.id,
            file_name=row.file_name,
            file_format=row.file_format,
            status=row.status,
            total_rows=row.total_rows,
            processed_rows=row.processed_rows,
            failed_rows=row.failed_rows,
            created_at=row.created_at,
        ) for row in rows
    ]


async def get_import_batch_detail(
    session: AsyncSession,
    batch_id: uuid.UUID,
) -> DatabaseImportBatchDetail | None:
    batch = await session.get(ImportBatch, batch_id)
    if batch is None:
        return None
        
    summary = DatabaseImportBatchSummary(
        id=batch.id,
        file_name=batch.file_name,
        file_format=batch.file_format,
        status=batch.status,
        total_rows=batch.total_rows,
        processed_rows=batch.processed_rows,
        failed_rows=batch.failed_rows,
        created_at=batch.created_at,
    )
    
    failed_rows = (
        await session.execute(
            select(ImportRow)
            .where(ImportRow.batch_id == batch_id, ImportRow.status == "failed")
            .order_by(ImportRow.row_number)
            .limit(100)
        )
    ).scalars().all()
    
    errors: list[dict[str, Any]] = []
    for row in failed_rows:
        for err in row.errors:
            errors.append({
                "row_number": row.row_number,
                "message": err.get("message", "Unknown error"),
            })
            
    return DatabaseImportBatchDetail(
        batch=summary,
        errors=errors,
    )


def build_lead_summary_query() -> Select[tuple[Any, ...]]:
    email = lead_contact_subquery("email")
    phone = lead_contact_subquery("phone")
    # The Most Tsennostey bot is a separate Telegram bot, but it should still
    # be presented as Telegram in the database list rather than as an empty
    # messenger column.
    telegram = messenger_identity_subquery("telegram", "telegram_most")
    vk = messenger_identity_subquery("vk", "vk_most")
    has_telegram = channel_presence_subquery("telegram", "telegram_most")
    has_vk = channel_presence_subquery("vk", "vk_most")
    conversations_count = (
        select(func.count(Conversation.id))
        .where(Conversation.lead_id == Lead.id)
        .correlate(Lead)
        .scalar_subquery()
    )
    messages_count = (
        select(func.count(Message.id))
        .where(Message.lead_id == Lead.id)
        .correlate(Lead)
        .scalar_subquery()
    )
    article_title = (
        select(LeadCustomField.value)
        .where(
            LeadCustomField.lead_id == Lead.id,
            LeadCustomField.field_key == "article_title",
        )
        .correlate(Lead)
        .limit(1)
        .scalar_subquery()
    )
    article_url = (
        select(LeadCustomField.value)
        .where(
            LeadCustomField.lead_id == Lead.id,
            LeadCustomField.field_key == "article_url",
        )
        .correlate(Lead)
        .limit(1)
        .scalar_subquery()
    )
    quality_tag = (
        select(LeadTag.tag)
        .where(
            LeadTag.lead_id == Lead.id,
            func.lower(LeadTag.tag).in_([QUALITY_TAG_TARGET, QUALITY_TAG_SPAM]),
        )
        .order_by(LeadTag.updated_at.desc(), LeadTag.created_at.desc())
        .limit(1)
        .correlate(Lead)
        .scalar_subquery()
    )
    return select(
        Lead.id,
        Lead.getcourse_user_id,
        Lead.full_name,
        Lead.first_name,
        Lead.last_name,
        Lead.city,
        Lead.country,
        Lead.source,
        Lead.status,
        Lead.created_at,
        Lead.updated_at,
        email.label("email"),
        phone.label("phone"),
        telegram.label("telegram"),
        vk.label("vk"),
        has_telegram.label("has_telegram"),
        has_vk.label("has_vk"),
        conversations_count.label("conversations_count"),
        messages_count.label("messages_count"),
        article_title.label("article_title"),
        article_url.label("article_url"),
        quality_tag.label("quality_tag"),
    )


def build_lead_search_filter(query: str) -> Any:
    like_query = f"%{query}%"
    lead_filters: list[Any] = [
        Lead.full_name.ilike(like_query),
        Lead.first_name.ilike(like_query),
        Lead.last_name.ilike(like_query),
        Lead.source.ilike(like_query),
    ]
    if query.isdigit():
        lead_filters.append(Lead.getcourse_user_id == int(query))
    contact_match = select(LeadContact.lead_id).where(LeadContact.value.ilike(like_query))
    identity_match = select(MessengerIdentity.lead_id).where(
        or_(
            MessengerIdentity.username.ilike(like_query),
            MessengerIdentity.display_name.ilike(like_query),
            MessengerIdentity.external_user_id.ilike(like_query),
        )
    )
    utm_match = select(LeadUtm.lead_id).where(
        or_(
            LeadUtm.search_query.ilike(like_query),
            LeadUtm.utm_term.ilike(like_query),
            LeadUtm.utm_campaign.ilike(like_query),
            LeadUtm.utm_source.ilike(like_query),
        )
    )
    return or_(
        Lead.id.in_(contact_match),
        Lead.id.in_(identity_match),
        Lead.id.in_(utm_match),
        *lead_filters,
        false(),
    )


def lead_source_filter(source: str) -> Any:
    source_event_exists = (
        select(Event.id)
        .where(Event.lead_id == Lead.id, Event.source == source)
        .correlate(Lead)
        .exists()
    )
    return or_(Lead.source == source, source_event_exists)


def lead_exclude_source_filter(exclude_source: str) -> Any:
    sources = [s.strip() for s in exclude_source.split(",") if s.strip()]
    if not sources:
        return true()
    if len(sources) == 1:
        single_source = sources[0]
        source_event_exists = (
            select(Event.id)
            .where(Event.lead_id == Lead.id, Event.source == single_source)
            .correlate(Lead)
            .exists()
        )
        return and_(
            (Lead.source.is_(None)) | (Lead.source != single_source),
            not_(source_event_exists),
        )
    source_events_exist = (
        select(Event.id)
        .where(Event.lead_id == Lead.id, Event.source.in_(sources))
        .correlate(Lead)
        .exists()
    )
    return and_(
        (Lead.source.is_(None)) | (~Lead.source.in_(sources)),
        not_(source_events_exist),
    )


def lead_contact_subquery(contact_type: str) -> Any:
    return (
        select(LeadContact.value)
        .where(LeadContact.lead_id == Lead.id, LeadContact.contact_type == contact_type)
        .order_by(LeadContact.is_primary.desc(), LeadContact.created_at.asc())
        .limit(1)
        .correlate(Lead)
        .scalar_subquery()
    )


def messenger_identity_subquery(*channels: str) -> Any:
    if not channels:
        raise ValueError("At least one messenger channel is required.")
    return (
        select(
            func.coalesce(
                MessengerIdentity.username,
                MessengerIdentity.display_name,
                MessengerIdentity.external_user_id,
            )
        )
        .where(
            MessengerIdentity.lead_id == Lead.id,
            MessengerIdentity.channel.in_(channels),
            MessengerIdentity.is_subscribed.is_(True),
        )
        .order_by(MessengerIdentity.created_at.desc())
        .limit(1)
        .correlate(Lead)
        .scalar_subquery()
    )


def channel_presence_subquery(*channels: str) -> Any:
    """Есть ли у лида канал вообще (идентичность или диалог), вне зависимости от подписки.

    Отдельно от messenger_identity_subquery: тот возвращает хендл только
    подписанных идентичностей, а колонке КАНАЛ нужно показывать канал даже
    у лидов с is_subscribed=false (например, импортированных из GetCourse).
    """
    if not channels:
        raise ValueError("At least one messenger channel is required.")
    identity_exists = (
        select(MessengerIdentity.id)
        .where(
            MessengerIdentity.lead_id == Lead.id,
            MessengerIdentity.channel.in_(channels),
        )
        .correlate(Lead)
        .exists()
    )
    conversation_exists = (
        select(Conversation.id)
        .where(
            Conversation.lead_id == Lead.id,
            Conversation.channel.in_(channels),
        )
        .correlate(Lead)
        .exists()
    )
    return or_(identity_exists, conversation_exists)


def row_to_lead_summary(row: Any) -> DatabaseLeadSummary:
    name = row.full_name or " ".join(part for part in [row.first_name, row.last_name] if part)
    return DatabaseLeadSummary(
        id=row.id,
        getcourse_user_id=row.getcourse_user_id,
        name=name or None,
        email=row.email,
        phone=row.phone,
        city=row.city,
        country=row.country,
        source=row.source,
        article_title=getattr(row, "article_title", None),
        article_url=getattr(row, "article_url", None),
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
        telegram=row.telegram,
        vk=row.vk,
        has_telegram=bool(row.has_telegram),
        has_vk=bool(row.has_vk),
        conversations_count=int(row.conversations_count or 0),
        messages_count=int(row.messages_count or 0),
        quality_status=normalize_quality_tag(getattr(row, "quality_tag", None)),
    )


def lead_export_row(lead: DatabaseLeadSummary) -> dict[str, Any]:
    return {
        "lead_id": str(lead.id),
        "getcourse_user_id": lead.getcourse_user_id,
        "name": lead.name,
        "first_name": "",
        "last_name": "",
        "email": lead.email,
        "phone": lead.phone,
        "city": lead.city,
        "country": lead.country,
        "source": lead.source,
        "article_title": lead.article_title or "",
        "article_url": lead.article_url or "",
        "status": lead.status,
        "telegram": lead.telegram,
        "vk": lead.vk,
        "conversations_count": lead.conversations_count,
        "messages_count": lead.messages_count,
        "created_at": lead.created_at.isoformat(),
        "updated_at": lead.updated_at.isoformat(),
    }


def format_search_or_keyword(search_query: Any, utm_term: Any) -> str | None:
    if search_query:
        return str(search_query).strip()
    if utm_term:
        term_clean = str(utm_term).strip()
        if term_clean.startswith("-"):
            return "Автотаргетинг"
        return term_clean
    return None


def xlsx_export_row(detail: DatabaseLeadDetail) -> dict[str, Any]:
    lead = detail.lead
    profile = detail_profile_dict(detail.profile_fields)
    custom = detail_custom_field_dict(detail.custom_fields)
    form_utm = latest_utm_snapshot(detail.utm_snapshots, "form")
    search_keyword_val = format_search_or_keyword(
        form_utm.get("search_query"), form_utm.get("utm_term")
    )
    return {
        "lead_id": str(lead.id),
        "getcourse_user_id": lead.getcourse_user_id,
        "name": lead.name,
        "email": lead.email,
        "phone": lead.phone,
        "country": lead.country,
        "city": lead.city,
        "source": lead.source,
        "article_title": custom.get("article_title") or lead.article_title or "",
        "article_url": custom.get("article_url") or lead.article_url or "",
        "registration_type": profile.get("registration_type"),
        "getcourse_created_at": profile.get("getcourse_created_at"),
        "getcourse_last_activity_at": profile.get("getcourse_last_activity_at"),
        "status": lead.status,
        "telegram": lead.telegram,
        "vk": lead.vk,
        "utm_source": form_utm.get("utm_source"),
        "utm_medium": form_utm.get("utm_medium"),
        "utm_campaign": form_utm.get("utm_campaign"),
        "search_query": search_keyword_val,
        "utm_term": search_keyword_val,
        "utm_content": form_utm.get("utm_content"),
        "utm_group": form_utm.get("utm_group"),
        "yclid": form_utm.get("yclid"),
        "metrika_client_id": form_utm.get("metrika_client_id"),
        "metrika_visit_id": form_utm.get("metrika_visit_id"),
        "vk_id": custom.get("vk_id"),
        "getcourse_groups": custom.get("getcourse_groups"),
        "partner": custom.get("partner"),
        "partner_id": custom.get("partner_id"),
        "partner_email": custom.get("partner_email"),
        "partner_name": custom.get("partner_name"),
        "manager_name": custom.get("manager_name"),
        "consents": "\n".join(format_consent(consent) for consent in detail.consents),
        "custom_fields": "\n".join(format_custom_field(field) for field in detail.custom_fields),
        "conversations_count": lead.conversations_count,
        "messages_count": lead.messages_count,
        "created_at": lead.created_at.isoformat(),
        "updated_at": lead.updated_at.isoformat(),
    }


def xlsx_cell_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    return sanitize_spreadsheet_cell(value)


def decode_csv_content(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("CSV file encoding must be UTF-8 or Windows-1251.")


def detect_csv_delimiter(text: str) -> str:
    header = text.splitlines()[0] if text.splitlines() else ""
    candidates = [",", "\t", ";"]
    return max(candidates, key=lambda delimiter: header.count(delimiter))


def import_values_to_row(fieldnames: list[str], values: list[str]) -> dict[str, str | None]:
    row: dict[str, str | None] = {}
    normalized_fieldnames = normalize_import_headers(fieldnames)
    normalized_values = normalize_import_row_values(values, len(normalized_fieldnames))
    for index, value in enumerate(normalized_values):
        key = (
            normalized_fieldnames[index]
            if index < len(normalized_fieldnames)
            else f"column_{index + 1}"
        )
        row[key] = value
    return row


def normalize_import_headers(headers: list[str]) -> list[str]:
    normalized: list[str] = []
    headerless_custom_index = 0
    seen: dict[str, int] = {}
    for index, header in enumerate(headers):
        key = import_column_key(header, index, headerless_custom_index)
        if not header.strip():
            headerless_custom_index += 1

        duplicate_count = seen.get(key, 0)
        seen[key] = duplicate_count + 1
        if duplicate_count:
            key = f"{key}__column_{index + 1}"
        normalized.append(key)
    return normalized


def normalize_import_row_values(values: list[str], header_count: int) -> list[str]:
    if len(values) >= header_count:
        return values[:header_count]
    return [*values, *([""] * (header_count - len(values)))]


def import_column_key(header: str, index: int, headerless_custom_index: int) -> str:
    cleaned = header.strip()
    if cleaned:
        return cleaned
    if headerless_custom_index < len(GETCOURSE_EXPORT_CONSENT_FIELD_KEYS):
        return GETCOURSE_EXPORT_CONSENT_FIELD_KEYS[headerless_custom_index]
    return f"column_{index + 1}"


def import_row_to_payload(row: dict[str, str | None]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for target_key, aliases in IMPORT_FIELD_ALIASES.items():
        value = first_row_value(row, aliases)
        if value is not None:
            payload[target_key] = value

    for key, value in row.items():
        if key is not None and key.startswith("custom_") and clean_import_value(value) is not None:
            payload[key] = clean_import_value(value)

    return payload


def first_row_value(row: dict[str, str | None], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = clean_import_value(row.get(key))
        if value is not None:
            return value
    return None


def clean_import_value(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def has_import_identity(payload: dict[str, Any]) -> bool:
    return any(payload.get(key) for key in ("gc_user_id", "email", "phone"))


def lead_profile_fields(lead: Lead) -> list[dict[str, Any]]:
    fields = [
        ("getcourse_user_id", "ID GetCourse", lead.getcourse_user_id),
        ("full_name", "Имя", lead.full_name),
        ("first_name", "Имя пользователя", lead.first_name),
        ("last_name", "Фамилия", lead.last_name),
        ("country", "Страна", lead.country),
        ("city", "Город", lead.city),
        ("source", "Источник", lead.source),
        ("registration_type", "Тип регистрации", lead.registration_type),
        ("getcourse_created_at", "Создан в GetCourse", lead.getcourse_created_at),
        (
            "getcourse_last_activity_at",
            "Последняя активность GetCourse",
            lead.getcourse_last_activity_at,
        ),
        ("created_at", "Создан в FunnelHub", lead.created_at),
        ("updated_at", "Обновлен в FunnelHub", lead.updated_at),
        ("client_ip", "Реальный IP", lead.client_ip),
        ("device_fingerprint", "ID устройства", lead.device_fingerprint),
        ("device_gpu", "Видеокарта (GPU)", lead.device_gpu),
        ("device_screen", "Экран", lead.device_screen),
        ("device_cpu_cores", "Ядер CPU", lead.device_cpu_cores),
        (
            "is_device_duplicate",
            "Повторное устройство",
            "Да (дубль железа)" if lead.is_device_duplicate else None,
        ),
    ]
    return [
        {"key": key, "label": label, "value": value}
        for key, label, value in fields
        if value is not None
    ]


def detail_profile_dict(fields: list[dict[str, Any]]) -> dict[str, Any]:
    return {str(field["key"]): field["value"] for field in fields}


def detail_custom_field_dict(fields: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        str(field["key"]): field["value"]
        for field in fields
        if field.get("value") is not None
    }


def latest_utm_snapshot(snapshots: list[dict[str, Any]], source_kind: str) -> dict[str, Any]:
    for snapshot in snapshots:
        if snapshot.get("source_kind") == source_kind:
            return snapshot
    return {}


def format_consent(consent: dict[str, Any]) -> str:
    status = "да" if consent.get("is_granted") else "нет"
    return f"{human_consent_label(str(consent.get('type')))}: {status}"


def format_custom_field(field: dict[str, Any]) -> str:
    label = str(field.get("label") or field.get("key"))
    value = field.get("value")
    if field.get("normalized_bool") is True:
        value = "да"
    elif field.get("normalized_bool") is False:
        value = "нет"
    return f"{label}: {value}"


def human_consent_label(consent_type: str) -> str:
    labels = {
        "privacy_policy": "Политика конфиденциальности",
        "offer_agreement": "Договор оферты",
        "personal_data": "Обработка персональных данных",
        "email_marketing": "Email-рассылки",
        "messenger_marketing": "Рассылки в мессенджерах",
    }
    return labels.get(consent_type, consent_type)


def human_field_label(field_key: str) -> str:
    return ADDITIONAL_FIELD_LABELS.get(field_key, field_key)


async def delete_database_lead(session: AsyncSession, lead_id: uuid.UUID) -> None:
    from sqlalchemy import delete, select

    from funnelhub.db.models import (
        Conversation,
        FunnelState,
        Lead,
        LeadConsent,
        LeadContact,
        LeadCustomField,
        LeadExternalId,
        LeadUtm,
        Message,
    )
    
    lead_exists = await session.scalar(select(Lead.id).where(Lead.id == lead_id))
    if not lead_exists:
        raise ValueError("Lead not found.")

    # Manually delete all dependent records to bypass ORM or DB cascade misconfigurations
    await session.execute(
        delete(Message)
        .where(Message.lead_id == lead_id)
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        delete(Conversation)
        .where(Conversation.lead_id == lead_id)
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        delete(LeadContact)
        .where(LeadContact.lead_id == lead_id)
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        delete(FunnelState)
        .where(FunnelState.lead_id == lead_id)
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        delete(LeadUtm)
        .where(LeadUtm.lead_id == lead_id)
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        delete(LeadConsent)
        .where(LeadConsent.lead_id == lead_id)
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        delete(LeadExternalId)
        .where(LeadExternalId.lead_id == lead_id)
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        delete(LeadCustomField)
        .where(LeadCustomField.lead_id == lead_id)
        .execution_options(synchronize_session=False)
    )
    
    # Finally delete the lead
    await session.execute(
        delete(Lead).where(Lead.id == lead_id).execution_options(synchronize_session=False)
    )
