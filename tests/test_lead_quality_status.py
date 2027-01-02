from __future__ import annotations

import json
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from funnelhub.config import Settings, get_settings
from funnelhub.db.base import Base
from funnelhub.db.models import Lead, LeadContact, LeadPostSubmitTask, LeadTag, LeadUtm
from funnelhub.db.session import async_session_maker, engine
from funnelhub.main import app
from funnelhub.services.auth import hash_password
from funnelhub.services.google_sheets_sync import (
    extract_phone_digits_10,
    sync_lead_quality_status_to_google_sheets,
)
from funnelhub.services.lead_post_submit_tasks import (
    TASK_GOOGLE_SHEETS_LEAD_STATUS_SYNC,
    enqueue_google_sheets_lead_status_sync,
)
from funnelhub.services.lead_tags import normalize_quality_tag

TEST_GC_ID_BASE = 987699000


@pytest.fixture
async def prepare_database() -> AsyncGenerator[None]:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    await cleanup_test_data()
    yield
    await cleanup_test_data()
    await engine.dispose()


async def cleanup_test_data() -> None:
    async with async_session_maker() as session:
        lead_ids = set(
            await session.scalars(
                select(Lead.id).where(
                    Lead.getcourse_user_id >= TEST_GC_ID_BASE,
                    Lead.getcourse_user_id < TEST_GC_ID_BASE + 50,
                )
            )
        )
        if lead_ids:
            await session.execute(delete(Lead).where(Lead.id.in_(lead_ids)))
        await session.commit()


async def create_test_lead(
    *,
    offset: int = 0,
    name: str = "Quality Test Lead",
    phone: str = "+7 (912) 669-87-04",
    email: str = "quality-test@example.com",
    metrika_client_id: str | None = "1760582713968967428",
    legacy_tag: str | None = None,
) -> uuid.UUID:
    lead_id = uuid.uuid4()
    created_at = datetime(2026, 12, 1, 7, 15, 30, tzinfo=UTC)
    async with async_session_maker() as session:
        session.add(
            Lead(
                id=lead_id,
                getcourse_user_id=TEST_GC_ID_BASE + offset,
                full_name=name,
                source="landing_consultation",
                created_at=created_at,
                updated_at=created_at,
            )
        )
        await session.flush()
        session.add(
            LeadContact(
                id=uuid.uuid4(),
                lead_id=lead_id,
                contact_type="phone",
                value=phone,
                normalized_value="79126698704",
                is_primary=True,
                is_verified=True,
            )
        )
        session.add(
            LeadContact(
                id=uuid.uuid4(),
                lead_id=lead_id,
                contact_type="email",
                value=email,
                normalized_value=email.lower(),
                is_primary=True,
                is_verified=True,
            )
        )
        if metrika_client_id:
            session.add(
                LeadUtm(
                    id=uuid.uuid4(),
                    lead_id=lead_id,
                    source_kind="form",
                    metrika_client_id=metrika_client_id,
                )
            )
        if legacy_tag:
            session.add(
                LeadTag(
                    id=uuid.uuid4(),
                    lead_id=lead_id,
                    tag=legacy_tag,
                    source="crm_import",
                )
            )
        await session.commit()
    return lead_id


def test_normalize_quality_tag_and_phone_digits() -> None:
    assert normalize_quality_tag("Таргет") == "target"
    assert normalize_quality_tag(" таргет ") == "target"
    assert normalize_quality_tag("СПАМ") == "spam"
    assert normalize_quality_tag("спам") == "spam"
    assert normalize_quality_tag("другой") is None
    assert normalize_quality_tag(None) is None
    assert extract_phone_digits_10("+7 (912) 669-87-04") == "9126698704"
    assert extract_phone_digits_10("89126698704") == "9126698704"
    assert extract_phone_digits_10("12345") == ""


async def test_patch_quality_status_lifecycle_and_legacy_tag_read(
    prepare_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    legacy_lead_id = await create_test_lead(
        offset=1,
        name="Legacy Target Lead",
        email="legacy-target@example.com",
        legacy_tag="Таргет",
    )
    settings = get_settings()
    monkeypatch.setattr(settings, "inbox_admin_username", "aisu")
    monkeypatch.setattr(settings, "inbox_admin_password_hash", hash_password("secret"))
    monkeypatch.setattr(settings, "inbox_session_secret", "test-quality-secret")
    monkeypatch.setattr(
        settings,
        "google_sheets_leads_webhook_url",
        "https://script.google.com/macros/s/test/exec",
    )

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client:
            login_resp = await client.post(
                "/api/auth/login",
                json={"username": "aisu", "password": "secret"},
            )
            assert login_resp.status_code == 200

            list_resp = await client.get("/api/inbox/database/leads?q=Legacy Target Lead")
            assert list_resp.status_code == 200
            items = list_resp.json()["items"]
            assert len(items) == 1
            assert items[0]["id"] == str(legacy_lead_id)
            assert items[0]["quality_status"] == "target"

            spam_resp = await client.patch(
                f"/api/inbox/database/leads/{legacy_lead_id}/quality-status",
                json={"quality_status": "spam"},
            )
            assert spam_resp.status_code == 200
            assert spam_resp.json() == {
                "lead_id": str(legacy_lead_id),
                "quality_status": "spam",
                "sheets_sync_enqueued": True,
            }

            detail_spam = await client.get(f"/api/inbox/database/leads/{legacy_lead_id}")
            assert detail_spam.status_code == 200
            assert detail_spam.json()["lead"]["quality_status"] == "spam"

            clear_resp = await client.patch(
                f"/api/inbox/database/leads/{legacy_lead_id}/quality-status",
                json={"quality_status": None},
            )
            assert clear_resp.status_code == 200
            assert clear_resp.json()["quality_status"] is None

            detail_cleared = await client.get(f"/api/inbox/database/leads/{legacy_lead_id}")
            assert detail_cleared.status_code == 200
            assert detail_cleared.json()["lead"]["quality_status"] is None

            not_found_resp = await client.patch(
                f"/api/inbox/database/leads/{uuid.uuid4()}/quality-status",
                json={"quality_status": "target"},
            )
            assert not_found_resp.status_code == 404
    finally:
        pass


async def test_enqueue_google_sheets_sync_requeues_completed_task(
    prepare_database: None,
) -> None:
    lead_id = await create_test_lead(offset=2)
    settings = Settings(
        google_sheets_leads_webhook_url="https://script.google.com/macros/s/test/exec",
        google_sheets_leads_webhook_secret="sync-secret",
    )

    async with async_session_maker() as session:
        enqueued_first = await enqueue_google_sheets_lead_status_sync(
            session=session,
            settings=settings,
            lead_id=lead_id,
            quality_status="target",
        )
        assert enqueued_first is True
        await session.commit()

    async with async_session_maker() as session:
        task = await session.scalar(
            select(LeadPostSubmitTask).where(
                LeadPostSubmitTask.lead_id == lead_id,
                LeadPostSubmitTask.task_type == TASK_GOOGLE_SHEETS_LEAD_STATUS_SYNC,
            )
        )
        assert task is not None
        task.status = "completed"
        task.attempts = 1
        task.processed_at = datetime.now(UTC)
        await session.commit()

    async with async_session_maker() as session:
        enqueued_second = await enqueue_google_sheets_lead_status_sync(
            session=session,
            settings=settings,
            lead_id=lead_id,
            quality_status="spam",
        )
        assert enqueued_second is True
        await session.commit()

    async with async_session_maker() as session:
        task = await session.scalar(
            select(LeadPostSubmitTask).where(
                LeadPostSubmitTask.lead_id == lead_id,
                LeadPostSubmitTask.task_type == TASK_GOOGLE_SHEETS_LEAD_STATUS_SYNC,
            )
        )
        assert task is not None
        assert task.status == "pending"
        assert task.attempts == 0
        assert task.processed_at is None
        assert task.payload == {"quality_status": "spam"}


async def test_google_sheets_sync_payload_and_error_handling(
    prepare_database: None,
) -> None:
    lead_id = await create_test_lead(offset=3)
    captured: list[dict[str, object]] = []

    def ok_handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content.decode("utf-8")))
        assert request.headers["User-Agent"] == "FunnelHub-SheetsSync/1.0"
        return httpx.Response(200, json={"ok": True, "action": "updated", "row": 12})

    settings = Settings(
        google_sheets_leads_webhook_url="https://script.google.com/macros/s/test/exec",
        google_sheets_leads_webhook_secret="my-secret",
        google_sheets_leads_sheet_name="Лиды",
    )

    async with (
        async_session_maker() as session,
        httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as client,
    ):
        result = await sync_lead_quality_status_to_google_sheets(
            session=session,
            settings=settings,
            lead_id=lead_id,
            quality_status="target",
            client=client,
        )
    assert result == {"ok": True, "action": "updated", "row": 12}
    assert len(captured) == 1
    assert captured[0] == {
        "secret": "my-secret",
        "sheet_name": "Лиды",
        "lead_id": str(lead_id),
        "created_at_msk": "2026-12-01 10:15:30",
        "name": "Quality Test Lead",
        "phone": "+7 (912) 669-87-04",
        "phone_digits_10": "9126698704",
        "email": "quality-test@example.com",
        "metrika_client_id": "1760582713968967428",
        "quality_status": "target",
        "status_label": "Таргет",
    }

    def err_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": False, "error": "Unauthorized"})

    async with (
        async_session_maker() as session,
        httpx.AsyncClient(transport=httpx.MockTransport(err_handler)) as client,
    ):
        with pytest.raises(RuntimeError, match="Unauthorized"):
            await sync_lead_quality_status_to_google_sheets(
                session=session,
                settings=settings,
                lead_id=lead_id,
                quality_status="spam",
                client=client,
            )
