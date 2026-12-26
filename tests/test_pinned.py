import asyncio
from types import SimpleNamespace

import pytest
from telethon.errors import (
    MessageEditTimeExpiredError,
    MessageIdInvalidError,
    MessageNotModifiedError,
)

from promo_filter.pinned import PinnedMessage


class FakeBot:
    def __init__(self, edit_error=None, pin_fails=False, delete_fails=False):
        self.edit_error = edit_error
        self.pin_fails = pin_fails
        self.delete_fails = delete_fails
        self.calls = []

    async def edit_message(self, chat, message_id, text):
        self.calls.append(("edit", message_id, text))
        if self.edit_error:
            raise self.edit_error(request=None)

    async def send_message(self, chat, text, silent):
        self.calls.append(("send", text, silent))
        return SimpleNamespace(id=50)

    async def pin_message(self, chat, message_id, notify):
        self.calls.append(("pin", message_id, notify))
        if self.pin_fails:
            raise ConnectionError
        return SimpleNamespace(id=51)

    async def delete_messages(self, chat, message_id):
        self.calls.append(("delete", message_id))
        if self.delete_fails:
            raise ConnectionError


NEW = [("send", "oi", True), ("pin", 50, False), ("delete", 51)]


def _show(bot, path):
    asyncio.run(PinnedMessage(bot, 1, path).show("oi"))
    return bot.calls


def test_first_time_sends_pins_silently_and_remembers(tmp_path):
    path = tmp_path / "pinned_id"
    assert _show(FakeBot(), path) == NEW
    assert _show(FakeBot(), path) == [("edit", 50, "oi")]


@pytest.mark.parametrize(
    ("error", "after_edit"),
    [
        (MessageNotModifiedError, []),
        (MessageIdInvalidError, NEW),
        (MessageEditTimeExpiredError, [("delete", 7), *NEW]),
    ],
)
def test_edit_errors(tmp_path, error, after_edit):
    path = tmp_path / "pinned_id"
    path.write_text("7")
    assert _show(FakeBot(error), path) == [("edit", 7, "oi"), *after_edit]


def test_failed_pin_is_retried_from_scratch(tmp_path):
    path = tmp_path / "pinned_id"
    with pytest.raises(ConnectionError):
        _show(FakeBot(pin_fails=True), path)
    assert not path.exists()
    assert _show(FakeBot(), path) == NEW


def test_expired_message_that_cannot_be_deleted_is_still_replaced(tmp_path):
    path = tmp_path / "pinned_id"
    path.write_text("7")
    _show(FakeBot(MessageEditTimeExpiredError, delete_fails=True), path)
    assert path.read_text() == "50"


def test_unwritable_file_does_not_send_a_new_message_each_time(tmp_path):
    bot = FakeBot()
    pinned = PinnedMessage(bot, 1, tmp_path / "missing" / "pinned_id")
    with pytest.raises(OSError):
        asyncio.run(pinned.show("oi"))
    asyncio.run(pinned.show("oi"))
    assert bot.calls == [*NEW, ("edit", 50, "oi")]
