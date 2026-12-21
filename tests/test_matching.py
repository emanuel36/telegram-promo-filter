from promo_filter.matching import find_match, normalize, parse_rule, parse_rules


def test_normalize_strips_accents_case_and_punctuation():
    assert normalize("  AÍR-Fryer!! ") == "air fryer"


def test_phrase_matches_case_insensitively():
    assert find_match(parse_rules(["air fryer"]), "Promo AIR FRYER Mondial") is not None


def test_phrase_does_not_match_glued_words():
    assert find_match(parse_rules(["air fryer"]), "airfryer barata") is None


def test_term_matches_from_word_start_only():
    rules = parse_rules(["ssd"])
    assert find_match(rules, "SSDs Kingston") is not None
    assert find_match(rules, "nossd") is None


def test_exclusion_blocks_match():
    rules = parse_rules(["iphone -capinha"])
    assert find_match(rules, "Capinha iPhone 15") is None
    assert find_match(rules, "iPhone 15 128GB") is not None


def test_invalid_lines_are_ignored():
    assert parse_rule("-capinha") is None
    assert parse_rule("   ") is None
    assert parse_rule("# comentário") is None


def test_empty_text_never_matches():
    assert find_match(parse_rules(["ssd"]), "") is None


def test_first_matching_rule_is_returned():
    rule = find_match(parse_rules(["monitor", "ssd"]), "SSD 1TB")
    assert rule is not None and rule.raw == "ssd"
