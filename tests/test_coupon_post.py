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


def test_is_coupon_post_accepts_a_coupon_header_or_link_after_the_first_line():
    assert is_coupon_post("DIA DA MARCA\n🎁🎁CUPONS🎁🎁\nBDBR1 – R$ 13 off") is True
    assert is_coupon_post("Mercado Livre: Até 20% OFF às 15h!\nCupom na Mercado Livre") is True
    assert is_coupon_post("Na PneuStore tem desconto!\n➡ Pegar cupom: https://a.b/1") is True
    assert is_coupon_post("Fone Samsung\n🔥 R$ 159\n🏷 Cupom no APP: BUDS30") is False
    assert is_coupon_post("Tênis\n🔥 Por: R$ 193,00\n➡ Pegar cupom: https://a.b/1") is False
    assert is_coupon_post("CUPOM 12H! + Air Fryer\n\nPor R$ 33,09 na Promobit") is False
    assert is_coupon_post("Fone\nDe R$ 200 por R$ 159\nPegar cupom: https://a.b/1") is False
    assert is_coupon_post("Fone\n🔥 R$ 159 no PIX\nPegar cupom: https://a.b/1") is False
    assert is_coupon_post("Fone JBL R$ 159\nCupom na Shopee") is False
    assert is_coupon_post("Fone JBL\nCupom na descrição") is False
    assert is_coupon_post("Cupom Shopee\nPor R$ 100 em compras ganhe 10% OFF") is True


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


def test_only_code_takes_the_discount_of_the_title():
    text = "🔥 Cupom KaBuM 20% OFF em Selecionados\n🏷 Cupom: CASA20\n🔗 Lista: https://a.b/1"
    assert _alert(text) == (
        "🎟 <b>KaBuM</b>\n\n"
        '<code>CASA20</code> · 20% em Selecionados · <a href="https://a.b/1">Lista</a>\n\n'
        f'<a href="{LINK}">Post</a>'
    )


def test_title_discount_keeps_up_to_and_drops_filler():
    assert "<b>Shopee</b>\n\n<code>CASA20</code> · até R$50\n" in _alert(
        "Cupom Shopee até R$ 50 OFF\nUse o cupom: CASA20"
    )
    assert "<code>CASA20</code>\n" in _alert("Cupom Shopee acima de R$ 99\nCupom: CASA20")


def test_only_code_may_have_no_discount():
    text = "📦🔥 Cupom KaBuM! em Placas de Vídeo\n\n🎟️ CUPOM: NATALZF12"
    assert _alert(text) == (
        "🎟 <b>KaBuM em Placas de Vídeo</b>\n\n<code>NATALZF12</code>\n\n"
        f'<a href="{LINK}">Post</a>'
    )


def test_post_without_codes_keeps_its_order_and_drops_the_group_invite():
    text = (
        "🔥Chegaram novos cupons do Mercado Livre\n\n"
        "🛍️Cupom geral de R$40 OFF em compras acima de R$399 - Limite de R$40.\n\n"
        "👉Cupons para categorias:\n\n🐶12% OFF em pet\n\n⚽Esportes com até R$ 50 OFF\n \n"
        "➡ Pegar cupom: https://desc.vc/a\n\n➡ Entre no grupo: https://desc.vc/b"
    )
    assert _alert(text) == (
        "🎟 <b>Mercado Livre</b>\n\n"
        "Cupom geral de R$40 OFF em compras acima de R$399, até R$40.\n"
        "Cupons para categorias:\n12% OFF em pet\nEsportes com até R$50 OFF\n\n"
        f'<a href="https://desc.vc/a">Resgatar</a> · <a href="{LINK}">Post</a>'
    )


def test_steps_with_links_stay_in_order():
    text = (
        "🔥 APP - Cupom Mercado Livre 20% OFF\n\n1. Abra o link no APP: https://a.b/1\n\n"
        "2. Clique no Banner\n\n👀 Visto em https://t.me/promotop"
    )
    assert _alert(text) == (
        "🎟 <b>APP - Mercado Livre 20% OFF</b>\n\n"
        '1. Abra o link no APP: <a href="https://a.b/1">abrir</a>\n2. Clique no Banner\n\n'
        f'<a href="{LINK}">Post</a>'
    )


def test_store_line_is_dropped_only_when_the_title_names_the_store():
    footer = "\n\nVer oferta: https://a.b/1\n\n🔔 Ative as notificações para avisarmos"
    links = f'<a href="https://a.b/1">Resgatar</a> · <a href="{LINK}">Post</a>'
    named = "Cupom Mercado Livre: 25% OFF em Selecionados\n\nCupom na Mercado Livre"
    assert _alert(named + footer) == (
        f"🎟 <b>Mercado Livre: 25% OFF em Selecionados</b>\n\n{links}"
    )
    assert "\n\nCupom na Shopee\n\n" in _alert("Cupom de 25% OFF\n\nCupom na Shopee" + footer)


def test_codes_before_their_discount_under_a_coupon_header():
    text = (
        "DIA DA MARCA ALIEXPRESS \nRENOVAÇÃO DE ANO NOVO\n\n🎁🎁CUPONS🎁🎁\n\n"
        "BDBR1 – R$ 13 off (em compras acima de R$ 115+)\n"
        "BDBR2 – R$ 25 off (em compras acima de R$ 215+)"
    )
    assert format_coupon_alert(text, ["BDBR1", "BDBR2"], LINK) == (
        "🎟 <b>DIA DA MARCA ALIEXPRESS</b>\n\n"
        "<code>BDBR1</code> · R$13 (em compras acima de R$115+)\n"
        "<code>BDBR2</code> · R$25 (em compras acima de R$215+)\n\n"
        f'RENOVAÇÃO DE ANO NOVO\n\n<a href="{LINK}">Post</a>'
    )


@pytest.mark.parametrize(
    "text",
    [
        "Cupom Shopee\nCASA20\n10% OFF\nCASA30\n20% OFF\nCupom: CASA20",
        "Cupom Shopee 10% OFF\nCupom: CASA20\n20% OFF para novos clientes",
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
