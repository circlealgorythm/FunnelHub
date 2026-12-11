from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import BackgroundTasks

from funnelhub.config import Settings
from funnelhub.services.inbox_notifications import send_admin_notification_text
from funnelhub.vk_bot import (
    extract_token_from_payload,
    extract_token_from_text,
    extract_vk_message,
    extract_vk_start_token,
    extract_vk_user_id,
    handle_vk_message_new,
    is_stop_command,
    normalize_token,
)


def test_extract_vk_message_supports_callback_shape() -> None:
    event = {"object": {"message": {"from_id": 123, "text": "hello"}}}

    assert extract_vk_message(event) == {"from_id": 123, "text": "hello"}


def test_extract_vk_user_id() -> None:
    assert extract_vk_user_id({"from_id": 123}) == "123"
    assert extract_vk_user_id({"user_id": 456}) == "456"


def test_extract_vk_start_token_from_ref_payload_and_text() -> None:
    assert extract_vk_start_token({"ref": " token-ref "}) == "token-ref"
    assert extract_vk_start_token({"key": " token-key "}) == "token-key"
    assert extract_vk_start_token({"access_key": " token-access-key "}) == "token-access-key"
    assert extract_vk_start_token({"start": " token-start "}) == "token-start"
    assert extract_vk_start_token({"payload": '{"token":"token-payload"}'}) == "token-payload"
    assert extract_vk_start_token({"text": "/start token-text"}) == "token-text"


def test_extract_token_from_payload() -> None:
    assert extract_token_from_payload({"bot_link_token": "abc"}) == "abc"
    assert extract_token_from_payload('{"ref":"abc"}') == "abc"
    assert extract_token_from_payload("abc") == "abc"


def test_extract_token_from_text() -> None:
    assert extract_token_from_text("/start abc") == "abc"
    assert extract_token_from_text("начать abc") == "abc"
    assert extract_token_from_text("hello abc") is None


def test_normalize_token() -> None:
    assert normalize_token(" abc ") == "abc"
    assert normalize_token("") is None
    assert normalize_token(None) is None


def test_is_stop_command() -> None:
    assert is_stop_command("/stop") is True
    assert is_stop_command("стоп") is True
    assert is_stop_command("hello") is False


async def test_send_admin_notification_text_uses_notify_timeout_unit() -> None:
    settings = Settings(
        inbox_app_url="http://inbox.local",
        inbox_notify_telegram_bot_token="123456:notify-token",
        inbox_notify_telegram_chat_id="12345",
        _env_file=None,
    )
    fake_bot = MagicMock()
    sent: list[tuple[int | str, str]] = []

    async def fake_send_message(
        chat_id: int | str,
        text: str,
        *,
        disable_web_page_preview: bool | None = None,
    ) -> None:
        sent.append((chat_id, text))

    fake_bot.send_message = fake_send_message
    fake_bot.session.close = AsyncMock()

    with patch(
        "funnelhub.services.inbox_notifications.create_telegram_bot",
        return_value=fake_bot,
    ) as create_bot_mock:
        ok = await send_admin_notification_text(settings=settings, text="Ping")

    assert ok is True
    assert sent == [("12345", "Ping")]
    create_bot_mock.assert_called_once_with(
        "123456:notify-token",
        settings,
        request_timeout=15.0,
    )


async def test_handle_vk_message_new_deduplicates_and_queues_background() -> None:
    settings = Settings(
        inbox_app_url="http://inbox.local",
        inbox_notify_telegram_bot_token="123456:notify-token",
        inbox_notify_telegram_chat_id="12345",
        vk_group_access_token=None,
        _env_file=None,
    )
    event = {
        "type": "message_new",
        "object": {"message": {"id": 99001, "from_id": 555, "text": "Привет"}},
    }
    session = AsyncMock()
    bg_first = BackgroundTasks()
    bg_dup = BackgroundTasks()

    with (
        patch("funnelhub.vk_bot.has_inbound_message", side_effect=[False, True]),
        patch("funnelhub.vk_bot.record_inbound_messenger_message", return_value=None) as rec_mock,
    ):
        res1 = await handle_vk_message_new(session, settings, event, background_tasks=bg_first)
        res2 = await handle_vk_message_new(session, settings, event, background_tasks=bg_dup)

    assert res1 == "ok"
    assert res2 == "ok"
    assert rec_mock.await_count == 1
    assert len(bg_first.tasks) == 1
    assert len(bg_dup.tasks) == 0
