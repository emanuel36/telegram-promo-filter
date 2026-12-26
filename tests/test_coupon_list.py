import html
import re
from datetime import UTC, datetime, timedelta

from promo_filter.coupon_list import (
    CouponHistory,
    SeenCoupon,
    coupons_in_post,
    format_coupon_list,
    is_ignored_coupon_post,
    store_name,
)

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)


def _coupon(code: str, hours: float, store: str = "Shopee", **fields: str) -> SeenCoupon:
    values = {"discount": "R$20 OFF em R$60", "url": ""} | fields
    return SeenCoupon(store, code, posted_at=NOW - timedelta(hours=hours), **values)


def test_store_name():
    assert store_name("CUPOM Mercado Livre em Selecionados") == "Mercado Livre"
    assert store_name("Cupom Shopee! [ESGOTA RÁPIDO]") == "Shopee"
    assert store_name("Cupom C&A em Selecionados") == "Outras lojas"
    assert store_name("Cupom liberado!", "Resgate: https://meli.la/a") == "Mercado Livre"


def test_coupons_in_post_use_own_list_or_the_redeem_link():
    text = (
        "Cupom Mercado Livre\n10% OFF em R$ 89: MELIWE\nLista: https://meli.la/a\n"
        "R$ 40 OFF em R$ 399: MELI8W\nAssine meli+: https://meli.la/z\nResgate aqui: https://meli.la/b"
    )
    coupons = coupons_in_post(text, ["MELIWE", "MELI8W"], NOW)
    assert [(c.code, c.url) for c in coupons] == [
        ("MELIWE", "https://meli.la/a"),
        ("MELI8W", "https://meli.la/b"),
    ]


def test_unclear_post_keeps_codes_without_a_guessed_discount():
    text = "Cupom Shopee\nCupom: AAA111\n20% OFF em R$ 50\nCupom: BBB222"
    coupons = coupons_in_post(text, ["AAA111", "BBB222"], NOW)
    assert [(c.code, c.discount) for c in coupons] == [("AAA111", ""), ("BBB222", "")]


def test_history_is_newest_first_without_repeats_or_old_ones(tmp_path):
    history = CouponHistory(tmp_path / "coupons.json")
    history.add([_coupon("AAA", 2), _coupon("BBB", 5), _coupon("OLD", 25)], NOW)
    history.add([_coupon("BBB", 1, discount="", url="https://a.b/1"), _coupon("AAA", 9)], NOW)
    recent = history.recent(NOW)
    assert [c.code for c in recent] == ["BBB", "AAA"]
    assert recent[0].discount == "R$20 OFF em R$60"
    assert recent[0].url == "https://a.b/1"
    assert recent[1].posted_at == NOW - timedelta(hours=2)
    assert history.recent(NOW + timedelta(hours=22, minutes=30)) == recent[:1]


def test_history_survives_restart_and_broken_file(tmp_path):
    path = tmp_path / "coupons.json"
    CouponHistory(path).add([_coupon("AAA", 2)], NOW)
    assert [c.code for c in CouponHistory(path).recent(NOW)] == ["AAA"]
    path.write_text("{", encoding="utf-8")
    assert CouponHistory(path).recent(NOW) == []


def test_list_is_grouped_by_store_with_age_first():
    coupons = [
        _coupon("NOW1", 0.5, discount="R$5,00 OFF acima de R$25,00"),
        _coupon("MELIWE", 17.9, "Mercado Livre", discount="10% OFF", url="https://meli.la/a"),
        _coupon("X<1", 20, "Outras lojas", discount=""),
    ]
    assert format_coupon_list(coupons, NOW) == (
        "🎟 <b>3 cupons</b> nas últimas 24h\n\n"
        '<b>Mercado Livre</b> (1)\nhá 17h <code>MELIWE</code> <a href="https://meli.la/a">10%</a>'
        "\n\n<b>Shopee</b> (1)\nhá 30min <code>NOW1</code> R$5 em R$25\n\n"
        "<b>Outras lojas</b> (1)\nhá 20h <code>X&lt;1</code>"
    )


def test_empty_and_very_long_lists():
    assert format_coupon_list([], NOW) == "Nenhum cupom nas últimas 24h."
    many = [_coupon(f"CODE{i}" + "X" * 20, 1, url="https://a.b/1") for i in range(200)]
    reply = format_coupon_list(many, NOW)
    assert reply.endswith("… e mais 155, os mais antigos")
    assert len(html.unescape(re.sub("<[^>]+>", "", reply))) < 4096
    assert reply.count("<code>") + reply.count("<a ") + reply.count("<b>") <= 100


def test_list_stays_within_the_message_limit():
    many = [_coupon(f"CODE{i}", 1, discount="10% em itens " + "🎁" * 60) for i in range(45)]
    reply = format_coupon_list(many, NOW)
    assert len(re.sub("<[^>]+>", "", reply).encode("utf-16-le")) // 2 <= 4096
    assert "… e mais" in reply


def test_store_comes_from_the_whole_title():
    text = "Cupom 20% OFF na Amazon\nCupom: CASA20\nTambém tem na Shopee"
    coupon = coupons_in_post(text, ["CASA20"], NOW)[0]
    assert (coupon.store, coupon.discount) == ("Amazon", "20% OFF na Amazon")


def test_only_coupon_posts_of_ignored_stores_are_ignored():
    assert is_ignored_coupon_post("🔥 Cupom KaBuM 20% OFF\n🏷 Cupom: CASATECH20") is True
    assert is_ignored_coupon_post("Cupom Shopee\n10% OFF: AAA111") is False
    assert is_ignored_coupon_post("Monitor na KaBuM\nR$ 900\nCupom: TELA10") is False
