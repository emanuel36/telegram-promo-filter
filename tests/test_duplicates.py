from datetime import UTC, datetime, timedelta

import pytest

from promo_filter.coupons import find_coupons
from promo_filter.duplicates import SentAlerts

NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
NAME = "Blusa Feminina Canelada Manga Longa"
BLOUSE = f"{NAME}\nR$ 40"


@pytest.fixture
def sends(tmp_path):
    alerts = SentAlerts(tmp_path / "sent.json")

    def send(text: str, minutes: float = 0) -> bool:
        when = NOW + timedelta(minutes=minutes)
        offer = alerts.new_offer(text, find_coupons(text), when)
        if offer:
            alerts.add(offer)
        return offer is not None

    return send


def test_same_codes_in_other_words_are_a_repeat(sends):
    assert sends("📦🔥 CUPOM Mercado Livre\n🎟️ R$ 40 OFF em R$ 399\n🎟️ CUPOM: MELI8W")
    assert not sends("🔥 Cupom Mercado Livre\n🏷 R$ 40 OFF em R$ 399: MELI8W", 1)
    assert sends("🔥 Cupom Mercado Livre\nR$ 40 OFF em R$ 399: MELI8W\n10% OFF: OUTRO10", 2)
    assert sends("Cupom Shopee\nR$ 40 OFF em R$ 399: MELI8W", 3)
    assert sends("🔥 Cupom Mercado Livre\n🏷 R$ 40 OFF em R$ 399: MELI8W", 13 * 60)


def test_coupon_without_code_repeats_by_its_amounts(sends):
    assert sends("📦🔥 CUPOM Shopee\n\n🎟️ R$20 OFF em R$69")
    assert not sends("Cupom Shopee Exclusivo Nubank\n▪️ R$ 20,00 OFF em compras acima de R$69", 9)
    assert sends("CUPOM Shopee\nR$50 OFF em R$450", 10)
    assert not sends("Cupons Shopee\nR$ 50 OFF em R$ 450\nR$ 20 OFF em R$ 69", 11)
    assert sends("Cupom Shopee\nR$ 20 OFF em R$ 69: NOVO20", 12)  # the code is news
    assert not sends("Cupom Shopee\nR$ 20 OFF em R$ 69", 13)


def test_one_amount_alone_is_not_enough(sends):
    assert sends("Cupons Mercado Livre\n15% OFF em Automotivo")
    assert sends("Cupons Mercado Livre\n15% OFF em Presentes", 1)


def test_product_repeats_by_title_and_price(sends):
    first = "Kit 3 Potes Herméticos de Vidro 370ml, 640ml e 1040ml com 4 Travas\n🔥 Por: R$ 44,00"
    assert sends(first)
    assert not sends("📦 Kit Potes Herméticos Vidro 640ml 1040ml 370ml\n💰 R$ 43,90 no pix", 5)
    assert not sends(first.replace("44,00", "49,00"), 6)
    assert sends(first.replace("44,00", "39,00"), 7)
    assert sends("Kit 10 Potes Herméticos Plástico Electrolux\n🔥 R$ 44 no PIX", 8)
    assert sends(first, 25 * 60)


def test_other_size_at_the_same_price_is_another_product(sends):
    assert sends("Kit 10 Potes Plástico com Tampa Marmita Freezer 500ml\nR$ 23,89")
    assert sends("Kit 10 Potes Bowl 1300ml Plástico com Tampa Marmita Freezer\nR$ 23,90", 1)


def test_price_ignores_installments_old_price_and_discount(sends):
    assert sends("Blusa Feminina Canelada Manga Longa\nDe R$ 99 por R$ 40\n12x de R$ 4")
    assert not sends("Blusa Feminina Canelada Manga Longa Preta\nR$ 10 OFF\nR$ 40,50", 1)


def test_survives_restart_and_broken_file(tmp_path):
    path = tmp_path / "sent.json"
    alerts = SentAlerts(path)
    alerts.add(alerts.new_offer(BLOUSE, [], NOW))
    assert SentAlerts(path).new_offer(BLOUSE, [], NOW) is None
    path.write_text("{", encoding="utf-8")
    assert SentAlerts(path).new_offer(BLOUSE, [], NOW) is not None


def test_alert_that_was_not_sent_can_be_tried_again(tmp_path):
    alerts = SentAlerts(tmp_path / "missing" / "sent.json")
    assert alerts.new_offer(BLOUSE, [], NOW) is not None
    offer = alerts.new_offer(BLOUSE, [], NOW)
    alerts.add(offer)  # the folder does not exist, which must not raise
    assert alerts.new_offer(BLOUSE, [], NOW) is None


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("SSD Kingston 1TB por R$ 40", "Blusa Feminina por R$ 40"),
        ("🔥 Menor preço dos últimos 30 dias\nBlusa Canelada\nR$ 40",
         "🔥 Menor preço dos últimos 30 dias\nPote de Vidro Hermético\nR$ 60"),
        ("CUPOM SHOPEE\nR$ 20 OFF em R$ 69", "CUPOM SHOPEE\nR$ 50 OFF em R$ 200"),
        ("Cupom Shopee\n15% OFF em Automotivo acima de R$ 89",
         "Cupom Shopee\n15% OFF em Moda Feminina acima de R$ 89"),
        ("Cupom Renner\nR$ 20 OFF em R$ 100", "Cupom Riachuelo\nR$ 20 OFF em R$ 100"),
        (f"{NAME}\nA partir de R$ 60", f"{NAME}\nA partir de R$ 30"),
        (f"{NAME}\nEra R$ 99\nR$ 60", f"{NAME}\nEra R$ 99\nR$ 30"),
        (f"{NAME}\nR$ 10 de desconto\nR$ 60", f"{NAME}\nR$ 10 de desconto\nR$ 30"),
        (f"{NAME}\nR$ 39,90", f"{NAME}\nR$ 19.90"),
        (f"{NAME}\nR$ 5,00", f"{NAME}\nR$ 4,00"),
        (f"{NAME}\nR$ 40", f"{NAME}\nR$ 40 com cupom BLUSA20"),
        ("Pote Vidro Marmita Tampa 500 ml\nR$ 24", "Pote Vidro Marmita Tampa 1300 ml\nR$ 24"),
        ("Kit 3 Potes Vidro Marmita Tampa\nR$ 24", "Kit 10 Potes Vidro Marmita Tampa\nR$ 24"),
        ("Samsung Galaxy A15 5G 8GB 128GB\nR$ 899", "Samsung Galaxy A15 5G 8GB 256GB\nR$ 899"),
        ("Blusa Feminina Canelada\nR$ 39,90",
         "Blusa Feminina Canelada Gola Alta Manga Longa Inverno\nR$ 39,90"),
    ],
)  # fmt: skip
def test_different_offers_are_both_sent(sends, first, second):
    assert sends(first)
    assert sends(second, 1)
