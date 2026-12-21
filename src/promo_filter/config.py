"""Settings read from the environment (.env)."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ValueError(f"variável {name} ausente no .env")
    return value


def _int(env: Mapping[str, str], name: str) -> int:
    value = _required(env, name)
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"variável {name} deve ser um número: {value!r}") from None


@dataclass(frozen=True)
class Config:
    """Telegram credentials and data location.

    Attributes:
        api_id: App id from my.telegram.org.
        api_hash: App hash from my.telegram.org.
        bot_token: Token of the alert bot from @BotFather.
        owner_id: The user's numeric Telegram id; alerts go there and only it may command the bot.
        data_dir: Where sessions and keywords.txt live.
    """

    api_id: int
    api_hash: str
    bot_token: str
    owner_id: int
    data_dir: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Config":
        """Build the config, raising ValueError that names the missing or bad variable."""
        return cls(
            api_id=_int(env, "TG_API_ID"),
            api_hash=_required(env, "TG_API_HASH"),
            bot_token=_required(env, "TG_BOT_TOKEN"),
            owner_id=_int(env, "TG_OWNER_ID"),
            data_dir=Path(env.get("PROMO_DATA_DIR") or PROJECT_DIR),
        )
