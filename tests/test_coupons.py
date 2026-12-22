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
