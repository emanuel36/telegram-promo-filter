from promo_filter.coupons import find_coupons


def test_code_after_keyword():
    assert find_coupons("Use o cupom MELI20 no app") == ["MELI20"]
    assert find_coupons("CUPOM: BLACKFRIDAY") == ["BLACKFRIDAY"]
    assert find_coupons("código de desconto — PROMO-10") == ["PROMO-10"]


def test_code_a_few_words_after_keyword_needs_a_digit():
    assert find_coupons("Cupom extra: CORRE15 (limitado)") == ["CORRE15"]
    assert find_coupons("Cupom do MERCADO LIVRE hoje") == []


def test_monospace_spans_from_channel_come_first_and_dedupe():
    text = "Use o cupom MELI20 ou o VOLTA10"
    assert find_coupons(text, ["VOLTA10", "MELI20"]) == ["VOLTA10", "MELI20"]


def test_monospace_spans_that_are_not_codes_are_ignored():
    assert find_coupons("", ["R$ 189,90", "ab", "https://x.co/a"]) == []


def test_lowercase_and_short_tokens_are_not_codes():
    assert find_coupons("cupom aplicado no carrinho") == []
    assert find_coupons("cupom OFF") == []


def test_code_at_the_end_of_a_discount_line():
    text = "🔥 Cupom Mercado Livre\n20% OFF em R$ 99, limite R$ 50: OBRAPRO\nTotal: R$ 2000"
    assert find_coupons(text) == ["OBRAPRO"]
    assert find_coupons("Loja oficial: SAMSUNG") == []
    assert find_coupons("10% OFF acima de: 1000") == []
    assert find_coupons("R$ 299 na loja oficial: SAMSUNG") == []


def test_capitalised_names_after_the_keyword_are_not_codes():
    assert find_coupons("🚨 CUPOM PAGUE MENOS 🚨") == []
    assert find_coupons("CUPOM SHOPEE\nR$ 20 OFF em R$ 69") == []
    assert find_coupons("+ DE 45 cupons (DIVERSAS CATEGORIAS)") == []
    assert find_coupons("QUEM TIVER O CUPOM SPARCELADO FICA R$252,59") == ["SPARCELADO"]
    assert find_coupons("CUPOM NATAL VALE R$ 20") == ["NATAL"]
    assert find_coupons("CUPOM NATAL\n\nMERCADO LIVRE") == ["NATAL"]
    assert find_coupons("CUPOM: VOLTA PARA O APP") == ["VOLTA"]


def test_keyword_after_a_header_is_not_a_code():
    assert find_coupons("CUPONS\nCUPOM: CASA20 - 10% OFF") == ["CASA20"]
