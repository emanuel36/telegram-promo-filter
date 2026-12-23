import pytest

from promo_filter.coupon_post import format_coupon_alert, is_coupon_post
from promo_filter.coupons import find_coupons

LINK = "https://t.me/promos/45"


def _alert(text: str) -> str | None:
    return format_coupon_alert(text, find_coupons(text), LINK)


def test_is_coupon_post_looks_at_first_line_with_text():
    assert is_coupon_post("\u200b\n🔥 Cupom Mercado Livre\n🏷 R$ 40 OFF: MELI5L") is True
    assert is_coupon_post("🔥 Cupons Shopee Renovados") is True
    assert is_coupon_post("SSD 1TB por R$ 299\nUse o cupom Mercado Livre MELI20") is False
    assert is_coupon_post("SSD 1TB R$ 299 com cupom MELI20") is False
    assert is_coupon_post("iPhone 15 com cupom Shopee") is False
    assert is_coupon_post("🔥 ÚLTIMOS MINUTOS! Cupom Mercado Livre APP de 20% OFF") is True
    assert is_coupon_post("") is False


def test_one_line_per_coupon_with_category_linking_to_list():
    text = (
        "🔥 Cupom Mercado Livre em Selecionados\n\u200b\n"
        "Beleza\n🏷 15% OFF em R$ 159, Limite de R$ 40 OFF: 1MELIW\n"
        "🔗 Lista: https://meli.la/a\n\u200b\n"
        "Supermercado\n🏷 20% OFF em R$ 149, Limite de R$ 40 OFF: MELIJFT\n"
        "🔗 Lista: https://meli.la/b\n\u200b\n"
        "- Clique em “mostrar mais” na lista, funciona somente pros produtos da lista"
    )
    assert _alert(text) == (
        "🎟 <b>Mercado Livre em Selecionados</b>\n\n"
        '<code>1MELIW</code> · 15% em R$159, até R$40 · <a href="https://meli.la/a">Beleza</a>\n'
        "<code>MELIJFT</code> · 20% em R$149, até R$40 · "
        '<a href="https://meli.la/b">Supermercado</a>\n\n'
        f'<a href="{LINK}">Post</a>'
    )


def test_redeem_and_cart_links_become_short():
    text = (
        "🔥🔥 Cupom Shopee! [ESGOTA RÁPIDO]\n\nR$20 OFF em R$60: T0PM3M3S\n\n"
        "🔗Resgate aqui\nhttps://s.shopee.com.br/x\n\n🔗Link do Carrinho \nhttps://s.shopee.com.br/y"
    )
    assert _alert(text) == (
        "🎟 <b>Shopee [ESGOTA RÁPIDO]</b>\n\n<code>T0PM3M3S</code> · R$20 em R$60\n\n"
        '<a href="https://s.shopee.com.br/x">Resgatar</a> · '
        f'<a href="https://s.shopee.com.br/y">Carrinho</a> · <a href="{LINK}">Post</a>'
    )


def test_discount_on_the_line_above_the_code():
    text = "Cupom Shopee!\n🏷 Cashback de 50%, até R$ 10,00 em Moedas\n🏷 Cupom: L0REIMPROT4"
    assert "<code>L0REIMPROT4</code> · Cashback de 50%, até R$10,00 em Moedas\n" in _alert(text)


def test_section_applies_only_to_its_own_coupon():
    text = (
        "🔥 Cupom Mercado Livre\n🏷 R$ 40 OFF em R$ 399: MELI3E\n- EM SELECIONADOS \nAuto\n"
        "🏷 15% OFF em R$ 89: JCMELI\n🔗 Lista: https://meli.la/a\n🏷 R$ 9 OFF em R$ 90: OUTRO9"
    )
    alert = _alert(text)
    assert "<code>MELI3E</code> · R$40 em R$399\n" in alert
    assert '15% em R$89 · <a href="https://meli.la/a">Em selecionados, Auto</a>\n' in alert
    assert "<code>OUTRO9</code> · R$9 em R$90\n" in alert


def test_unknown_lines_and_links_are_kept():
    text = (
        "🔥 Cupom Mercado Livre <APP>\n⚠️ (Exclusivo Meli+)\n1️⃣ Clique em MAIS\n"
        "Assine meli+: https://meli.la/z"
    )
    assert _alert(text) == (
        "🎟 <b>Mercado Livre &lt;APP&gt;</b>\n\n⚠ (Exclusivo Meli+)\n1. Clique em MAIS\n"
        f'Assine meli+: <a href="https://meli.la/z">abrir</a>\n\n<a href="{LINK}">Post</a>'
    )


def test_filler_words_do_not_replace_the_discount():
    text = "Cupom Shopee\nBeleza\nR$ 20 OFF em R$ 100\nUse o cupom: ABC123"
    assert "<code>ABC123</code> · R$20 em R$100 · Beleza\n" in _alert(text)


def test_first_code_repeated_after_the_list_is_shown_once():
    text = (
        "📦🔥 CUPOM Mercado Livre\n\n"
        "🎟️ R$ 40 OFF · Acima de R$ 399 - Cupom: MELI3E\n"
        "🎟️ 15% OFF · Acima de R$ 89 · até R$ 40 de desconto - Cupom: JCMELI\n\n"
        "🎟️ CUPOM: MELI3E\nVerifique se o cupom esta disponivel antes de finalizar.\n\n"
        "✅ Teste seu cupom aqui:\nhttps://meli.la/a\n\n"
        "🎯Confira nossos outros grupos de promoções: vilelapromo.com.br\n\n(Anuncio)"
    )
    assert _alert(text) == (
        "🎟 <b>Mercado Livre</b>\n\n<code>MELI3E</code> · R$40 acima de R$399\n"
        "<code>JCMELI</code> · 15% acima de R$89, até R$40\n\n"
        f'<a href="https://meli.la/a">Resgatar</a> · <a href="{LINK}">Post</a>'
    )


def test_link_labels_with_more_information_are_kept():
    text = "Cupom Shopee\nResgate cupom moda: https://a.b/2\nCarrinho 10% OFF: (https://a.b/1)."
    alert = _alert(text)
    assert 'Resgate cupom moda: <a href="https://a.b/2">abrir</a>' in alert
    assert "10% OFF" in alert and '<a href="https://a.b/1">' in alert


@pytest.mark.parametrize(
    "text",
    [
        "Cupom Shopee\nCupom: AAA111\n20% OFF em R$ 50\nCupom: BBB222\n10% OFF em R$ 90",
        "Cupom MELI20 - R$ 20 OFF em R$ 100",
        "Cupom Amazon\nUse cupom ABC123 em https://a.b/x",
        "Cupom Shopee\nMostrar mais: cupom ABC123 no app",
        "Cupom Shopee\nVeja https://a.b/1 e https://a.b/2 agora",
        "Cupom Shopee\n10% OFF: AAA111\nLembrete: AAA111 acaba hoje",
        "Cupom Shopee\n" + "aviso longo\n" * 340 + "fim" * 3,
    ],
)
def test_unclear_posts_are_not_summarised(text):
    assert _alert(text) is None
