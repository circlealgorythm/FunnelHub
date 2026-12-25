from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator, Callable
from urllib.parse import parse_qs

import httpx
import pytest
from sqlalchemy import delete, select

from funnelhub.config import Settings
from funnelhub.db.base import Base
from funnelhub.db.models import Lead, LeadContact, LeadExternalId
from funnelhub.db.session import async_session_maker, engine
from funnelhub.services.getcourse_api import (
    GetCourseConsultationFormClient,
    build_user_export_filter,
    enrich_lead_from_getcourse_api,
    parse_export_rows,
)

TEST_EMAIL = "api-vk@example.com"
TEST_PHONE = "79990000000"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def prepare_database() -> AsyncGenerator[None]:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    await cleanup_test_leads()
    yield
    await cleanup_test_leads()
    await engine.dispose()


async def cleanup_test_leads() -> None:
    async with async_session_maker() as session:
        lead_ids = set(
            await session.scalars(
                select(LeadContact.lead_id).where(
                    LeadContact.normalized_value.in_({TEST_EMAIL, TEST_PHONE})
                )
            )
        )
        if lead_ids:
            await session.execute(delete(Lead).where(Lead.id.in_(lead_ids)))
        await session.commit()


async def create_lead_with_email() -> uuid.UUID:
    async with async_session_maker() as session:
        lead = Lead(id=uuid.uuid4(), full_name="API Lead", raw_getcourse_data={})
        session.add(lead)
        await session.flush()
        session.add(
            LeadContact(
                id=uuid.uuid4(),
                lead_id=lead.id,
                contact_type="email",
                value=TEST_EMAIL,
                normalized_value=TEST_EMAIL,
                is_primary=True,
            )
        )
        await session.commit()
        return lead.id


def test_parse_export_rows_maps_fields_to_items() -> None:
    rows = parse_export_rows(
        {
            "success": True,
            "info": {
                "fields": ["ID", "Email", "VK-ID"],
                "items": [[505, TEST_EMAIL, "id321654"]],
            },
        }
    )

    assert rows == [{"ID": 505, "Email": TEST_EMAIL, "VK-ID": "id321654"}]


def test_build_user_export_filter_prefers_email_contact() -> None:
    lead = Lead(
        id=uuid.uuid4(),
        getcourse_user_id=505218377,
        raw_getcourse_data={},
    )

    assert build_user_export_filter(
        lead,
        {"email": TEST_EMAIL, "phone": TEST_PHONE},
    ) == {"email": TEST_EMAIL}


def test_build_user_export_filter_skips_getcourse_vk_technical_email() -> None:
    lead = Lead(
        id=uuid.uuid4(),
        getcourse_user_id=505218377,
        raw_getcourse_data={},
    )

    assert build_user_export_filter(lead, {"email": "id756616057@vktech.gc"}) == {}


async def test_enrich_lead_from_getcourse_api_saves_vk_id(
    prepare_database: None,
) -> None:
    lead_id = await create_lead_with_email()
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("/pl/api/account/users"):
            assert request.url.params.get("email") == TEST_EMAIL
            assert request.url.params.get("key") == "api-key"
            return httpx.Response(200, json={"success": True, "info": {"export_id": 123}})
        if request.url.path.endswith("/pl/api/account/exports/123"):
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "info": {
                        "fields": ["ID", "Email", "VK-ID", "Телефон"],
                        "items": [[505218377, TEST_EMAIL, "id321654", "+7 999 000 00 00"]],
                    },
                },
            )
        return httpx.Response(404)

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    settings = Settings(
        GETCOURSE_API_BASE_URL="https://school.example.test",
        GETCOURSE_API_KEY="api-key",
        GETCOURSE_API_POLL_ATTEMPTS=1,
        GETCOURSE_API_POLL_INTERVAL_SECONDS=0,
    )

    try:
        async with async_session_maker() as session:
            result = await enrich_lead_from_getcourse_api(
                session=session,
                settings=settings,
                lead_id=lead_id,
                http_client=http_client,
            )
            await session.commit()
    finally:
        await http_client.aclose()

    assert result.attempted is True
    assert result.updated is True
    assert calls == ["/pl/api/account/users", "/pl/api/account/exports/123"]

    async with async_session_maker() as session:
        lead = await session.get(Lead, lead_id)
        assert lead is not None
        assert lead.getcourse_user_id == 505218377

        external_id = await session.scalar(
            select(LeadExternalId).where(
                LeadExternalId.lead_id == lead_id,
                LeadExternalId.provider == "getcourse_vk_id",
            )
        )
        assert external_id is not None
        assert external_id.external_id == "321654"


async def test_consultation_form_client_does_not_follow_funnelhub_redirect() -> None:
    """GetCourse после обработки формы редиректит на bot.aisukam.ru/join/getcourse.

    Этот финальный редирект воркер не должен открывать: запрос без секрета
    отбивается ingestion-guard (403) и задача вечно ретраится, повторно
    отправляя форму в GetCourse. 302 на POST уже означает, что заявка принята.
    """
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        url = str(request.url)
        if request.url.host == "bot.aisukam.ru":
            # Ingestion guard на проде: запрос без секрета -> 403.
            return httpx.Response(403)
        if request.method == "GET" and "redirect-auth" in url:
            return httpx.Response(
                302,
                headers={
                    "Location": "https://bot.aisukam.ru/join/getcourse"
                    "?name=%D0%9B%D0%B8%D0%B4&phone=%2B79990000000&email=api-vk%40example.com"
                },
            )
        if request.method == "GET":
            return httpx.Response(
                200,
                text='window.requestTime = 123456; window.requestSimpleSign = "fresh-sign";',
            )
        if request.method == "POST":
            return httpx.Response(
                302,
                headers={
                    "Location": "https://school.aisukam.ru/pl/system/redirect-auth?hash=abc"
                },
            )
        return httpx.Response(404)

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True)
    try:
        await GetCourseConsultationFormClient(http_client=http_client).submit(
            name="Лид",
            phone="+79990000000",
            email=TEST_EMAIL,
        )
    finally:
        await http_client.aclose()
    assert [request.method for request in requests] == ["GET", "POST"]


async def test_consultation_form_client_uses_fresh_getcourse_signature() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET":
            return httpx.Response(
                200,
                text='window.requestTime = 123456; window.requestSimpleSign = "fresh-sign";',
            )
        return httpx.Response(200, text="Заявка принята")

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        await GetCourseConsultationFormClient(http_client=http_client).submit(
            name="Лид",
            phone="+79990000000",
            email=TEST_EMAIL,
        )
    finally:
        await http_client.aclose()
    assert [request.method for request in requests] == ["GET", "POST"]
    submitted = parse_qs(requests[1].content.decode())
    assert submitted["requestTime"] == ["123456"]
    assert submitted["requestSimpleSign"] == ["fresh-sign"]


def test_select_matching_profile_rejects_user_not_found_placeholder() -> None:
    from funnelhub.services.getcourse_api import select_matching_profile

    rows = [
        {
            "id": "-1",
            "Email": "Пользователь не найден",
            "email": "Пользователь не найден",
            "Телефон": "",
            "Имя": "",
        }
    ]
    matched = select_matching_profile(rows, {"email": "marimanaveselkova@gmail.ru"})
    assert matched is None


def test_select_matching_profile_does_not_fallback_to_unmatched_rows() -> None:
    from funnelhub.services.getcourse_api import select_matching_profile

    rows = [
        {
            "id": 12345,
            "Email": "other@example.com",
            "email": "other@example.com",
        }
    ]
    matched = select_matching_profile(rows, {"email": "target@example.com"})
    assert matched is None


def test_normalize_getcourse_payload_rejects_negative_id_and_not_found_email() -> None:
    from funnelhub.services.getcourse_webhook import normalize_getcourse_payload

    payload = {
        "id": "-1",
        "Email": "Пользователь не найден",
        "email": "Пользователь не найден",
        "Имя": "Пользователь не найден",
    }
    normalized = normalize_getcourse_payload(payload)
    assert normalized["getcourse_user_id"] is None
    assert normalized["email"] is None
    assert normalized["normalized_email"] is None
    assert normalized["full_name"] is None


@pytest.mark.parametrize(
    "handler",
    [
        lambda req: httpx.Response(
            200,
            json={
                "success": False,
                "error_message": "Уже запущен один экспорт, попробуйте позднее",
            },
        ),
        lambda req: httpx.Response(
            200,
            json={"success": False, "error_message": "Слишком много запросов"},
        ),
        lambda req: httpx.Response(429, text="Too Many Requests"),
    ],
)
async def test_enrich_lead_returns_api_rate_limited_on_busy_export_and_too_many_requests(
    prepare_database: None,
    handler: Callable[[httpx.Request], httpx.Response],
) -> None:
    lead_id = await create_lead_with_email()
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    settings = Settings(
        GETCOURSE_API_BASE_URL="https://school.example.test",
        GETCOURSE_API_KEY="api-key",
        GETCOURSE_API_POLL_ATTEMPTS=1,
        GETCOURSE_API_POLL_INTERVAL_SECONDS=0,
    )

    try:
        async with async_session_maker() as session:
            result = await enrich_lead_from_getcourse_api(
                session=session,
                settings=settings,
                lead_id=lead_id,
                http_client=http_client,
            )
    finally:
        await http_client.aclose()

    assert result.attempted is True
    assert result.updated is False
    assert result.reason == "api_rate_limited"


async def test_enrich_lead_returns_export_timeout_when_poll_exhausted(
    prepare_database: None,
) -> None:
    lead_id = await create_lead_with_email()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/pl/api/account/users"):
            return httpx.Response(200, json={"success": True, "info": {"export_id": 999}})
        if request.url.path.endswith("/pl/api/account/exports/999"):
            return httpx.Response(
                200,
                json={"success": False, "error_code": 909, "error_message": "Экспорт еще не готов"},
            )
        return httpx.Response(404)

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    settings = Settings(
        GETCOURSE_API_BASE_URL="https://school.example.test",
        GETCOURSE_API_KEY="api-key",
        GETCOURSE_API_POLL_ATTEMPTS=2,
        GETCOURSE_API_POLL_INTERVAL_SECONDS=0,
    )

    try:
        async with async_session_maker() as session:
            result = await enrich_lead_from_getcourse_api(
                session=session,
                settings=settings,
                lead_id=lead_id,
                http_client=http_client,
            )
    finally:
        await http_client.aclose()

    assert result.attempted is True
    assert result.updated is False
    assert result.reason == "export_timeout"


def test_retry_delay_uses_extended_backoff_for_getcourse_rate_limit() -> None:
    from datetime import timedelta

    from funnelhub.services.lead_post_submit_tasks import (
        TASK_GETCOURSE_PROFILE_ENRICHMENT,
        retry_delay,
    )

    assert [
        retry_delay(
            attempt,
            task_type=TASK_GETCOURSE_PROFILE_ENRICHMENT,
            error="api_rate_limited",
        )
        for attempt in (1, 2, 3, 4, 5)
    ] == [
        timedelta(seconds=120),
        timedelta(seconds=300),
        timedelta(seconds=900),
        timedelta(seconds=1800),
        timedelta(seconds=1800),
    ]
    assert retry_delay(
        2,
        task_type=TASK_GETCOURSE_PROFILE_ENRICHMENT,
        error="export_timeout",
    ) == timedelta(seconds=300)
    assert [retry_delay(attempt) for attempt in (1, 2, 3, 4)] == [
        timedelta(seconds=30),
        timedelta(seconds=60),
        timedelta(seconds=120),
        timedelta(seconds=240),
    ]


async def test_run_due_tasks_serializes_getcourse_enrichment_with_cooldown(
    prepare_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    from funnelhub.db.models import LeadPostSubmitTask
    from funnelhub.services import lead_post_submit_tasks
    from funnelhub.services.getcourse_api import GetCourseProfileEnrichmentResult

    lead_1_id = await create_lead_with_email()
    async with async_session_maker() as session:
        lead_2 = Lead(id=uuid.uuid4(), full_name="API Lead 2", raw_getcourse_data={})
        session.add(lead_2)
        await session.flush()
        lead_2_id = lead_2.id
        now = datetime.now(UTC)
        task_1 = LeadPostSubmitTask(
            id=uuid.uuid4(),
            lead_id=lead_1_id,
            task_type=lead_post_submit_tasks.TASK_GETCOURSE_PROFILE_ENRICHMENT,
            status="pending",
            attempts=0,
            max_attempts=5,
            not_before=now,
            payload={},
        )
        task_2 = LeadPostSubmitTask(
            id=uuid.uuid4(),
            lead_id=lead_2_id,
            task_type=lead_post_submit_tasks.TASK_GETCOURSE_PROFILE_ENRICHMENT,
            status="pending",
            attempts=0,
            max_attempts=5,
            not_before=now,
            payload={},
        )
        session.add_all([task_1, task_2])
        await session.commit()
        task_1_id, task_2_id = task_1.id, task_2.id

    called_leads: list[uuid.UUID] = []

    async def fake_enrich(
        *,
        session: object,
        settings: Settings,
        lead_id: uuid.UUID,
        http_client: httpx.AsyncClient | None = None,
    ) -> GetCourseProfileEnrichmentResult:
        _ = (session, settings, http_client)
        called_leads.append(lead_id)
        return GetCourseProfileEnrichmentResult(
            attempted=True,
            updated=False,
            reason="api_rate_limited",
        )

    monkeypatch.setattr(lead_post_submit_tasks, "enrich_lead_from_getcourse_api", fake_enrich)
    settings = Settings(
        GETCOURSE_API_BASE_URL="https://school.example.test",
        GETCOURSE_API_KEY="api-key",
    )

    try:
        async with async_session_maker() as session:
            before_run = datetime.now(UTC)
            stats = await lead_post_submit_tasks.run_due_lead_post_submit_tasks_once(
                session=session,
                settings=settings,
                email_client=None,
            )
            assert stats.due == 2
            assert stats.completed == 0
            assert stats.failed == 1
            assert called_leads == [lead_1_id]

            refreshed_1 = await session.get(LeadPostSubmitTask, task_1_id)
            refreshed_2 = await session.get(LeadPostSubmitTask, task_2_id)
            assert refreshed_1 is not None
            assert refreshed_2 is not None
            assert refreshed_1.status == "failed"
            assert refreshed_1.attempts == 1
            assert refreshed_1.error == "api_rate_limited"
            assert refreshed_2.status == "pending"
            assert refreshed_2.attempts == 0
            assert refreshed_2.not_before > before_run
    finally:
        async with async_session_maker() as session:
            await session.execute(delete(Lead).where(Lead.id == lead_2_id))
            await session.commit()
