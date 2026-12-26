"""One pinned message in the owner's chat, edited in place."""

import logging
from pathlib import Path

from telethon import TelegramClient
from telethon.errors import (
    MessageEditTimeExpiredError,
    MessageIdInvalidError,
    MessageNotModifiedError,
)

log = logging.getLogger(__name__)


class PinnedMessage:
    """Keep a single message pinned and up to date without notifying.

    Args:
        bot: Client that owns the message.
        chat_id: The owner's chat.
        path: File with the message id, so a restart edits the same message.
    """

    def __init__(self, bot: TelegramClient, chat_id: int, path: Path) -> None:
        self._bot = bot
        self._chat_id = chat_id
        self._path = path
        self._id = self._load_id()

    def _load_id(self) -> int | None:
        try:
            return int(self._path.read_text(encoding="ascii"))
        except (FileNotFoundError, ValueError):
            return None

    async def show(self, text: str) -> None:
        """Edit the message, or send and pin a new one when it cannot be edited any more."""
        if self._id is not None:
            try:
                await self._bot.edit_message(self._chat_id, self._id, text)
                return
            except MessageNotModifiedError:
                return
            except MessageEditTimeExpiredError:
                await self._delete(self._id)
            except MessageIdInvalidError:  # the owner deleted it
                pass
            self._id = None
        message = await self._bot.send_message(self._chat_id, text, silent=True)
        try:
            notice = await self._bot.pin_message(self._chat_id, message.id, notify=False)
        except Exception:
            await self._delete(message.id)  # the next refresh starts over
            raise
        self._id = message.id
        if notice:  # the "message pinned" line is noise in the chat
            await self._delete(notice.id)
        self._path.write_text(str(message.id), encoding="ascii")

    async def _delete(self, message_id: int) -> None:
        try:
            await self._bot.delete_messages(self._chat_id, message_id)
        except Exception:
            log.warning("não consegui apagar a mensagem %d", message_id, exc_info=True)
