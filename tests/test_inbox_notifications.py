from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from unittest.mock import MagicMock, patch

import pytest
from fastapi import BackgroundTasks
from sqlalchemy import delete, func, select

from funnelhub.config import Settings
from funnelhub.db.base import Base
from funnelhub.db.models import Conversation, Lead, LeadContact, Message, MessengerIdentity
from funnelhub.db.session import async_session_maker, engine
from funnelhub.services.inbox import has_inbound_message
from funnelhub.services.inbox_notifications import (
    build_admin_notification_text,
    build_inbox_link,
    notify_admin_about_inbound_message,
    send_admin_notification_text,
)
from funnelhub.vk_bot import handle_vk_message_new

TEST_GC_ID = 987655100


class FakeNotificationClient:
    def __init__(self) -> None:
        self.chat_id: int | str | None = None
        self.text: str | None = None

    async def send_message(
        self,
        chat_id: int | str,
        text: str,
        *,
        disable_web_page_preview: bool | None = None,
    ) -> None:
        self.chat_id = chat_id
        self.text = text


@pytest.fixture(autouse=True)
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
            await session.scalars(select(Lead.id).where(Lead.getcourse_user_id == TEST_GC_ID))
        )
        if lead_ids:
            await session.execute(delete(Lead).where(Lead.id.in_(lead_ids)))
        await session.commit()


async def create_inbound_message() -> uuid.UUID:
    async with async_session_maker() as session:
        lead = Lead(
            id=uuid.uuid4(),
            getcourse_user_id=TEST_GC_ID,
            full_name="Aisu Inbox Lead",
            raw_getcourse_data={},
        )
        session.add(lead)
        await session.flush()
        conversation = Conversation(
            id=uuid.uuid4(),
            lead_id=lead.id,
            channel="telegram",
            status="needs_reply",
        )
        session.add(conversation)
        session.add(
            MessengerIdentity(
                id=uuid.uuid4(),
                lead_id=lead.id,
                channel="telegram",
                external_user_id="tg-100",
                username="lead_user",
                display_name="Lead User",
                is_subscribed=True,
                raw_profile={},
            )
        )
        session.add(
            LeadContact(
                id=uuid.uuid4(),
                lead_id=lead.id,
                contact_type="email",
                value="lead@example.com",
                normalized_value="lead@example.com",
                is_primary=True,
            )
        )
        message = Message(
            id=uuid.uuid4(),
            lead_id=lead.id,
            conversation_id=conversation.id,
            channel="telegram",
            direction="inbound",
            message_type="text",
            body="Здравствуйте, хочу личную консультацию",
            status="received",
            metadata_={},
        )
        session.add(message)
        await session.commit()
        return message.id


async def test_build_admin_notification_text() -> None:
    message_id = await create_inbound_message()
    settings = notification_settings()

    async with async_session_maker() as session:
        message = await session.get(Message, message_id)
        assert message is not None
        text = await build_admin_notification_text(session, settings=settings, message=message)

    assert "Новое сообщение в Inbox" in text
    assert "Канал: Telegram" in text
    assert "Лид: Aisu Inbox Lead" in text
    assert "lead@example.com" in text
    assert "Здравствуйте, хочу личную консультацию" in text
    assert "http://inbox.local?conversation=" in text


async def test_notify_admin_about_inbound_message_sends_when_configured() -> None:
    message_id = await create_inbound_message()
    settings = notification_settings()
    client = FakeNotificationClient()

    async with async_session_maker() as session:
        message = await session.get(Message, message_id)
        assert message is not None
        sent = await notify_admin_about_inbound_message(
            session,
            settings=settings,
            message=message,
            client=client,
        )

    assert sent is True
    assert client.chat_id == "12345"
    assert client.text is not None
    assert "Aisu Inbox Lead" in client.text


async def test_notify_admin_about_inbound_message_skips_without_config() -> None:
    message_id = await create_inbound_message()
    settings = Settings(
        inbox_notify_telegram_bot_token=None,
        inbox_notify_telegram_chat_id=None,
    )
    client = FakeNotificationClient()

    async with async_session_maker() as session:
        message = await session.get(Message, message_id)
        assert message is not None
        sent = await notify_admin_about_inbound_message(
            session,
            settings=settings,
            message=message,
            client=client,
        )

    assert sent is False
    assert client.text is None


def test_build_inbox_link() -> None:
    conversation_id = uuid.uuid4()
    settings = notification_settings()

    assert build_inbox_link(settings, conversation_id) == (
        f"http://inbox.local?conversation={conversation_id}"
    )


async def test_send_admin_notification_text_uses_short_timeout() -> None:
    settings = Settings(
        inbox_app_url="http://inbox.local",
        inbox_notify_telegram_bot_token="123456:notify-token",
        inbox_notify_telegram_chat_id="12345",
        _env_file=None,
    )
    assert settings.inbox_notify_request_timeout == 15.0

    fake_bot = MagicMock()
    sent_payloads: list[tuple[int | str, str]] = []

    async def fake_send_message(
        chat_id: int | str,
        text: str,
        *,
        disable_web_page_preview: bool | None = None,
    ) -> None:
        sent_payloads.append((chat_id, text))

    async def fake_close() -> None:
        return None

    fake_bot.send_message = fake_send_message
    fake_bot.session.close = fake_close

    with patch(
        "funnelhub.services.inbox_notifications.create_telegram_bot",
        return_value=fake_bot,
    ) as create_bot_mock:
        ok = await send_admin_notification_text(settings=settings, text="Тест уведомления")

    assert ok is True
    assert sent_payloads == [("12345", "Тест уведомления")]
    create_bot_mock.assert_called_once_with(
        "123456:notify-token",
        settings,
        request_timeout=15.0,
    )


async def test_handle_vk_message_new_queues_background_notification_and_deduplicates() -> None:
    async with async_session_maker() as session:
        lead = Lead(
            id=uuid.uuid4(),
            getcourse_user_id=TEST_GC_ID,
            full_name="VK Lead",
            raw_getcourse_data={},
        )
        session.add(lead)
        await session.flush()
        session.add(
            MessengerIdentity(
                id=uuid.uuid4(),
                lead_id=lead.id,
                channel="vk",
                external_user_id="777001",
                is_subscribed=True,
                raw_profile={},
            )
        )
        await session.commit()
        lead_id = lead.id

    settings = Settings(
        inbox_app_url="http://inbox.local",
        inbox_notify_telegram_bot_token="123456:notify-token",
        inbox_notify_telegram_chat_id="12345",
        vk_group_access_token=None,
        _env_file=None,
    )
    event = {
        "type": "message_new",
        "object": {
            "message": {
                "id": 55501,
                "from_id": 777001,
                "text": "Нажал кнопку",
            }
        },
    }

    bg1 = BackgroundTasks()
    async with async_session_maker() as session:
        res1 = await handle_vk_message_new(session, settings, event, background_tasks=bg1)
        await session.commit()

    assert res1 == "ok"
    assert len(bg1.tasks) == 1
    assert bg1.tasks[0].func is send_admin_notification_text

    bg2 = BackgroundTasks()
    async with async_session_maker() as session:
        assert await has_inbound_message(session, channel="vk", external_message_id="55501")
        assert not await has_inbound_message(session, channel="vk", external_message_id="99999")
        res2 = await handle_vk_message_new(session, settings, event, background_tasks=bg2)
        await session.commit()
        count = await session.scalar(
            select(func.count()).select_from(Message).where(Message.lead_id == lead_id)
        )

    assert res2 == "ok"
    assert len(bg2.tasks) == 0
    assert count == 1


def notification_settings() -> Settings:
    return Settings(
        inbox_app_url="http://inbox.local",
        inbox_notify_telegram_bot_token="notify-token",
        inbox_notify_telegram_chat_id="12345",
    )
