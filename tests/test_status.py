from datetime import UTC, datetime, timedelta

from promo_filter.status import Battery, DayCounts, Totals, format_status, parse_battery

NOW = datetime(2026, 12, 25, 14, 35, tzinfo=UTC)


def test_counts_only_the_last_24h_and_each_post_once():
    counts = DayCounts()
    counts.add_post((1, 10), NOW - timedelta(hours=1), True)
    counts.add_post((1, 10), NOW - timedelta(hours=1), True)
    counts.add_post((2, 10), NOW - timedelta(hours=23), False)
    counts.add_post((1, 9), NOW - timedelta(hours=25), True)
    counts.add_failure(NOW - timedelta(hours=2))
    last = NOW - timedelta(hours=1)
    assert counts.totals(NOW) == Totals(2, 1, 1, last)
    assert counts.totals(NOW + timedelta(hours=22, minutes=30)) == Totals(1, 1, 0, last)


def _totals(read: int, matched: int, failed: int = 0, hours_ago: float = 0.1) -> Totals:
    return Totals(read, matched, failed, NOW - timedelta(hours=hours_ago))


PINNED_BAR = 38  # characters the pinned bar shows on the owner's phone, with some slack


def test_healthy_line_fits_the_pinned_bar():
    line = format_status(NOW, _totals(136, 8), True, Battery(92, True))
    assert line == "🟢 14:35 · 92% · 8 de 136 filtradas"
    assert format_status(NOW, _totals(1, 0), True, None) == "🟢 14:35 · 0 de 1 filtradas"
    assert len(format_status(NOW, _totals(1360, 88), True, Battery(100, True))) <= PINNED_BAR


def test_problems_come_first_and_fit_the_pinned_bar():
    status = format_status(NOW, _totals(93, 7, 2, hours_ago=13.5), False, Battery(41, False))
    assert status.splitlines() == [
        "🔴 14:35 · sem conexão com os canais",
        "fora da tomada, 41%",
        "sem mensagens há 13h",
        "2 avisos não entregues",
        "7 de 93 filtradas",
    ]
    assert len(status.splitlines()[0]) <= PINNED_BAR


def test_each_problem_alone_is_yellow():
    good = Battery(90, True)
    low = format_status(NOW, _totals(9, 1), True, Battery(15, True))
    assert low.startswith("🟡 14:35 · bateria baixa, 15%\n")
    failed = format_status(NOW, _totals(9, 1, 1), True, good)
    assert failed == "🟡 14:35 · 1 aviso não entregue\n90% · 1 de 9 filtradas"
    assert format_status(NOW, _totals(9, 1, hours_ago=9), True, good).startswith("🟢")
    nothing = format_status(NOW, Totals(0, 0, 0, None), True, good)
    assert nothing.startswith("🟡 14:35 · sem mensagens há 24h\n")


def test_parse_battery():
    assert parse_battery('{"percentage": 82, "plugged": "PLUGGED_USB"}') == Battery(82, True)
    assert parse_battery('{"percentage": 14, "plugged": "UNPLUGGED"}') == Battery(14, False)
    assert parse_battery("not json") is None
