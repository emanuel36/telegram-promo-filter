"""Health counters and the /status reply."""

import asyncio
import json
import shutil
from dataclasses import dataclass
from html import escape

STALE_POST_S = 3600  # no post for this long suggests a stuck connection
LOW_BATTERY = 20
OK, WARN = "✅", "⚠️"


@dataclass
class Stats:
    """Counters since the process started; times are ``time.monotonic()`` values.

    Attributes:
        started_at: When the filter started.
        last_post_at: When the last channel post arrived, or None.
        alerts_sent: Alerts delivered to the owner.
        send_failures: Alerts that could not be delivered.
        disconnects: Times the account connection dropped.
    """

    started_at: float
    last_post_at: float | None = None
    alerts_sent: int = 0
    send_failures: int = 0
    disconnects: int = 0


@dataclass(frozen=True)
class Battery:
    """Battery level of the machine running the filter."""

    percent: int
    charging: bool


def format_duration(seconds: float) -> str:
    """Format a duration compactly: 20s, 5min, 3h12, 2d4h."""
    s = int(seconds)
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}min"
    if s < 86400:
        return f"{s // 3600}h{s % 3600 // 60:02d}"
    return f"{s // 86400}d{s % 86400 // 3600}h"


def _line(ok: bool, text: str) -> str:
    return f"{OK} {escape(text)}" if ok else f"{WARN} <b>{escape(text)}</b>"


def format_status(stats: Stats, now: float, connected: bool, battery: Battery | None) -> str:
    """Build the /status reply: one line per item, problems marked and in bold (Telegram HTML).

    Args:
        stats: Counters since start.
        now: Current ``time.monotonic()``.
        connected: Whether the account connection is up right now.
        battery: Battery reading, or None to leave the line out.

    Returns:
        The reply text, to send with HTML parse mode.
    """
    lines = [_line(True, f"Rodando há {format_duration(now - stats.started_at)}")]
    if stats.last_post_at is None:
        lines.append(_line(True, "Nenhum post ainda"))
    else:
        age = now - stats.last_post_at
        lines.append(_line(age <= STALE_POST_S, f"Último post há {format_duration(age)}"))
    counts = f"{stats.alerts_sent} avisos · {stats.send_failures} falhas"
    lines.append(_line(stats.send_failures == 0, counts))
    if not connected:
        lines.append(_line(False, f"Sem conexão agora ({stats.disconnects} quedas)"))
    elif stats.disconnects:
        lines.append(_line(True, f"{stats.disconnects} quedas, reconectou"))
    else:
        lines.append(_line(True, "Sem quedas"))
    if battery is not None:
        low = battery.percent < LOW_BATTERY
        if battery.charging:
            lines.append(_line(not low, f"Bateria {battery.percent}% ⚡"))
        else:
            lines.append(_line(False, f"Bateria {battery.percent}%, fora da tomada"))
    return "\n".join(lines)


def parse_battery(output: str) -> Battery | None:
    """Parse ``termux-battery-status`` JSON; None when it is not usable."""
    try:
        data = json.loads(output)
        return Battery(int(data["percentage"]), data.get("plugged", "UNPLUGGED") != "UNPLUGGED")
    except (ValueError, KeyError, TypeError):
        return None


async def read_battery(timeout_s: float = 5) -> Battery | None:
    """Read the battery through Termux:API; None off Android or when it does not answer."""
    if not shutil.which("termux-battery-status"):
        return None
    try:
        proc = await asyncio.create_subprocess_exec(
            "termux-battery-status",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError:
        return None
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout_s)
    except TimeoutError:
        proc.kill()
        return None
    return parse_battery(out.decode(errors="replace"))
