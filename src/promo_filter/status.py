"""Counts of the last 24 hours, battery reading and the short status."""

import asyncio
import contextlib
import json
import os
import shutil
import signal
from collections.abc import Hashable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

WINDOW = timedelta(hours=24)
LOW_BATTERY = 20
QUIET = timedelta(hours=12)  # longer than a normal night without posts


@dataclass(frozen=True)
class Totals:
    """Sums of the last 24 hours; ``last_post_at`` is None when no post arrived."""

    read: int
    matched: int
    failed: int
    last_post_at: datetime | None


@dataclass
class DayCounts:
    """Posts read, posts matched and failed alerts of the last 24 hours.

    Posts are keyed, so reading the same post twice (live and when catching up) counts once.
    """

    _posts: dict[Hashable, tuple[datetime, bool]] = field(default_factory=dict)
    _failures: list[datetime] = field(default_factory=list)

    def add_post(self, key: Hashable, posted_at: datetime, matched: bool) -> None:
        """Count a post; ``key`` identifies it across reads."""
        self._posts[key] = (posted_at, matched)

    def add_failure(self, at: datetime) -> None:
        """Count an alert that could not be delivered."""
        self._failures.append(at)

    def totals(self, now: datetime) -> Totals:
        """Return the sums for the last 24 hours and forget what is older."""
        since = now - WINDOW
        self._posts = {k: post for k, post in self._posts.items() if post[0] >= since}
        self._failures = [at for at in self._failures if at >= since]
        matched = sum(hit for _, hit in self._posts.values())
        last = max((at for at, _ in self._posts.values()), default=None)
        return Totals(len(self._posts), matched, len(self._failures), last)


@dataclass(frozen=True)
class Battery:
    """Battery level of the machine running the filter."""

    percent: int
    charging: bool


def format_status(
    local_time: datetime, totals: Totals, connected: bool, battery: Battery | None
) -> str:
    """Build the pinned status: '🟢 14:35 · 92% · 8 de 136 filtradas'.

    The time is the point of it: when it stops advancing, the filter has stopped. Telegram's
    pinned bar cuts the text at about 40 characters, so problems come first, one per line.

    Args:
        local_time: Current aware time in the owner's time zone.
        totals: Result of ``DayCounts.totals``.
        connected: Whether the account connection is up.
        battery: Battery reading, or None to leave it out.
    """
    counts = f"{totals.matched} de {totals.read} filtradas"
    problems = []
    if not connected:
        problems.append("sem conexão com os canais")
    if battery is not None:
        if not battery.charging:
            problems.append(f"fora da tomada, {battery.percent}%")
        elif battery.percent < LOW_BATTERY:
            problems.append(f"bateria baixa, {battery.percent}%")
        else:
            counts = f"{battery.percent}% · {counts}"
    silence = local_time - totals.last_post_at if totals.last_post_at else WINDOW
    if silence > QUIET:
        problems.append(f"sem mensagens há {silence // timedelta(hours=1)}h")
    if totals.failed:
        failed = totals.failed
        problems.append("1 aviso não entregue" if failed == 1 else f"{failed} avisos não entregues")
    mark = "🔴" if not connected else "🟡" if problems else "🟢"
    return f"{mark} {local_time:%H:%M} · " + "\n".join([*problems, counts])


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
            start_new_session=True,  # so a timeout can also stop the helper it starts
        )
    except OSError:
        return None
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout_s)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        await proc.wait()
        return None
    return parse_battery(out.decode(errors="replace"))
