"""Entry point: read channel posts as the user and alert through the bot."""

import asyncio
import io
import logging
import os
import sys
import time
from datetime import UTC, datetime

from dotenv import load_dotenv
from telethon import TelegramClient, events
from telethon.errors import AccessTokenInvalidError
from telethon.tl.types import Message, MessageEntityCode, MessageEntityPre

from promo_filter.alerts import (
    CAPTION_LIMIT,
    Deduper,
    format_alert,
    is_recent,
    message_link,
)
from promo_filter.commands import handle_command
from promo_filter.config import PROJECT_DIR, Config
from promo_filter.coupon_list import (
    WINDOW,
    CouponHistory,
    SeenCoupon,
    coupons_in_post,
    format_coupon_list,
)
from promo_filter.coupon_post import format_coupon_alert, is_coupon_post
from promo_filter.coupons import find_coupons
from promo_filter.keywords import KeywordStore
from promo_filter.matching import find_match
from promo_filter.status import Stats, format_status, read_battery

log = logging.getLogger("promo_filter")

HELP = (
    "Comandos:\n"
    "/add <termo> [-exclusão] — adiciona (ex.: /add iphone -capinha)\n"
    "/del <termo> — remove\n"
    "/list — mostra a lista\n"
    "/cupons — cupons das últimas 24h, por loja\n"
    "/status — saúde do filtro"
)
EXIT_FATAL = 2  # systemd does not restart on this code
RETRY_DELAY_S = 5
WATCH_INTERVAL_S = 10


def _clients(config: Config) -> tuple[TelegramClient, TelegramClient]:
    # Keep retrying through network drops instead of exiting, and on start fetch the posts
    # that arrived while offline (Telethon keeps the position in the session file).
    options = {"connection_retries": None, "retry_delay": RETRY_DELAY_S}
    user = TelegramClient(
        str(config.data_dir / "user"), config.api_id, config.api_hash, catch_up=True, **options
    )
    bot = TelegramClient(str(config.data_dir / "bot"), config.api_id, config.api_hash, **options)
    return user, bot


def _monospace_spans(message: Message) -> list[str]:
    """Texts the channel formatted as code; channels often mark coupons this way."""
    code_types = (MessageEntityCode, MessageEntityPre)
    return [text for entity, text in message.get_entities_text(code_types)]


async def _photo(user: TelegramClient, event: events.NewMessage.Event) -> io.BytesIO | None:
    """Download the post's photo as the user, or None when it has none or the download fails."""
    if not event.photo:
        return None
    try:
        data = await user.download_media(event.message, file=bytes)
    except Exception:
        log.warning("não consegui baixar a foto; aviso vai só em texto", exc_info=True)
        return None
    if not data:
        return None
    photo = io.BytesIO(data)
    photo.name = "promo.jpg"
    return photo


async def _watch_connection(user: TelegramClient, stats: Stats) -> None:
    """Count connection drops for /status by polling the client state."""
    was_connected = True
    while True:
        await asyncio.sleep(WATCH_INTERVAL_S)
        connected = user.is_connected()
        if was_connected and not connected:
            stats.disconnects += 1
            log.warning("conexão caiu; tentando reconectar")
        was_connected = connected


async def _fill_history(user: TelegramClient, history: CouponHistory) -> None:
    """Read the channels' last 24 hours, so /cupons is complete right after a start."""
    since = datetime.now(UTC) - WINDOW
    try:
        async for dialog in user.iter_dialogs():
            if not getattr(dialog.entity, "broadcast", False) or dialog.date < since:
                continue
            found = []
            async for message in user.iter_messages(dialog.entity):
                if message.date < since:
                    break
                found += _coupons_in(message)
            history.add(found, datetime.now(UTC))
        log.info("cupons das últimas 24h: %d", len(history.recent(datetime.now(UTC))))
    except Exception:
        log.exception("não consegui ler os cupons das últimas 24h")


def _coupons_in(message: Message) -> list[SeenCoupon]:
    text = message.raw_text or ""
    if not is_coupon_post(text):
        return []
    codes = find_coupons(text, _monospace_spans(message))
    return coupons_in_post(text, codes, message.date)


def _command(text: str) -> str:
    """Return the command name: '/cupons@my_bot x' -> '/cupons'."""
    return text.strip().split(maxsplit=1)[0].split("@", 1)[0].lower()


async def _login(config: Config) -> None:
    user, _ = _clients(config)
    await user.start()
    me = await user.get_me()
    print(f"Sessão salva para {me.first_name} (id {me.id}).")
    await user.disconnect()


async def _run(config: Config) -> int:
    user, bot = _clients(config)
    store = KeywordStore(config.data_dir / "keywords.txt")
    history = CouponHistory(config.data_dir / "coupons.json")
    dedup = Deduper()
    stats = Stats(started_at=time.monotonic())

    await user.connect()
    if not await user.is_user_authorized():
        log.error("sem sessão da conta: rode 'uv run promo-filter --login' uma vez")
        await user.disconnect()
        return EXIT_FATAL
    try:
        await bot.start(bot_token=config.bot_token)
    except AccessTokenInvalidError:
        log.error("TG_BOT_TOKEN inválido; confira o token no @BotFather")
        await user.disconnect()
        return EXIT_FATAL

    @user.on(events.NewMessage(func=lambda e: e.is_channel and not e.is_group))
    async def on_post(event: events.NewMessage.Event) -> None:
        stats.last_post_at = time.monotonic()
        try:
            text = event.raw_text or ""
            chat = await event.get_chat()
            if not getattr(chat, "broadcast", False):
                return
            try:
                history.add(_coupons_in(event.message), datetime.now(UTC))
            except Exception:  # the list must never cost an alert
                log.exception("não consegui guardar os cupons do post")
            rule = find_match(store.rules(), text)
            if rule is None or not is_recent(event.date, datetime.now(UTC)):
                return
            if dedup.is_duplicate(text):
                return
            link = message_link(getattr(chat, "username", None), event.chat_id, event.id)
            title = getattr(chat, "title", "") or str(event.chat_id)
            log.info("match %r em %s: %s", rule.raw, title, link)
            coupons = find_coupons(text, _monospace_spans(event.message))
            try:
                only_coupons = is_coupon_post(text)
                photo = None if only_coupons else await _photo(user, event)
                if photo:
                    caption = format_alert(
                        title, rule, text, link, limit=CAPTION_LIMIT, coupons=coupons
                    )
                    await bot.send_file(config.owner_id, photo, caption=caption, parse_mode="html")
                else:
                    alert = format_coupon_alert(text, coupons, link) if only_coupons else None
                    alert = alert or format_alert(title, rule, text, link, coupons=coupons)
                    await bot.send_message(
                        config.owner_id, alert, link_preview=False, parse_mode="html"
                    )
                stats.alerts_sent += 1
            except Exception:
                stats.send_failures += 1
                dedup.forget(text)
                raise
        except Exception:
            log.exception("falha ao processar post")

    @bot.on(events.NewMessage(from_users=config.owner_id, pattern=r"^/"))
    async def on_command(event: events.NewMessage.Event) -> None:
        try:
            command = _command(event.raw_text)
            if command == "/cupons":
                now = datetime.now(UTC)
                reply = format_coupon_list(history.recent(now), now)
                await event.reply(reply, parse_mode="html", link_preview=False)
            elif command == "/status":
                battery = await read_battery()
                reply = format_status(stats, time.monotonic(), user.is_connected(), battery)
                await event.reply(reply, parse_mode="html")
            else:
                await event.reply(handle_command(store, event.raw_text) or HELP)
        except Exception:
            log.exception("falha ao processar comando")

    log.info("filtrando canais; %d palavras-chave", len(store.rules()))
    watcher = asyncio.create_task(_watch_connection(user, stats))
    filler = asyncio.create_task(_fill_history(user, history))
    await asyncio.wait(
        [
            asyncio.ensure_future(user.run_until_disconnected()),
            asyncio.ensure_future(bot.run_until_disconnected()),
        ],
        return_when=asyncio.FIRST_COMPLETED,
    )
    watcher.cancel()
    filler.cancel()
    log.error("conexão encerrada; saindo para o systemd reiniciar")
    return 1


def main() -> None:
    """Run the filter, or log in once with ``--login``."""
    os.umask(0o077)  # sessions and keywords.txt readable only by the owner
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("telethon").setLevel(logging.WARNING)
    load_dotenv(PROJECT_DIR / ".env")
    try:
        config = Config.from_env(os.environ)
    except ValueError as err:
        print(f"erro de configuração: {err}", file=sys.stderr)
        sys.exit(EXIT_FATAL)
    config.data_dir.mkdir(parents=True, exist_ok=True)
    if "--login" in sys.argv[1:]:
        asyncio.run(_login(config))
        return
    sys.exit(asyncio.run(_run(config)))
