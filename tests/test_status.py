from promo_filter.status import Battery, Stats, format_duration, format_status, parse_battery


def test_format_duration():
    assert format_duration(20) == "20s"
    assert format_duration(300) == "5min"
    assert format_duration(3 * 3600 + 12 * 60) == "3h12"
    assert format_duration(2 * 86400 + 4 * 3600) == "2d4h"


def _healthy(now: float) -> Stats:
    stats = Stats(started_at=now - (3 * 3600 + 12 * 60))
    stats.last_post_at = now - 20
    stats.alerts_sent = 7
    stats.disconnects = 2
    return stats


def test_healthy_status():
    now = 100_000.0
    text = format_status(_healthy(now), now, connected=True, battery=Battery(82, True))
    assert text == (
        "✅ Rodando há 3h12\n"
        "✅ Último post há 20s\n"
        "✅ 7 avisos · 0 falhas\n"
        "✅ 2 quedas, reconectou\n"
        "✅ Bateria 82% ⚡"
    )


def test_problems_are_marked_and_bold():
    now = 100_000.0
    stats = _healthy(now)
    stats.last_post_at = now - (2 * 3600 + 4 * 60)
    stats.send_failures = 2
    text = format_status(stats, now, connected=False, battery=Battery(14, False))
    assert text.splitlines() == [
        "✅ Rodando há 3h12",
        "⚠️ <b>Último post há 2h04</b>",
        "⚠️ <b>7 avisos · 2 falhas</b>",
        "⚠️ <b>Sem conexão agora (2 quedas)</b>",
        "⚠️ <b>Bateria 14%, fora da tomada</b>",
    ]


def test_no_post_yet_and_no_battery_line():
    now = 1000.0
    stats = Stats(started_at=now - 30)
    text = format_status(stats, now, connected=True, battery=None)
    assert text.splitlines() == [
        "✅ Rodando há 30s",
        "✅ Nenhum post ainda",
        "✅ 0 avisos · 0 falhas",
        "✅ Sem quedas",
    ]


def test_low_battery_while_charging_is_a_problem():
    now = 1000.0
    text = format_status(Stats(started_at=now), now, connected=True, battery=Battery(15, True))
    assert text.splitlines()[-1] == "⚠️ <b>Bateria 15% ⚡</b>"


def test_parse_battery():
    assert parse_battery('{"percentage": 82, "plugged": "PLUGGED_USB"}') == Battery(82, True)
    assert parse_battery('{"percentage": 14, "plugged": "UNPLUGGED"}') == Battery(14, False)
    assert parse_battery("not json") is None
