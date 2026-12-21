from promo_filter.commands import handle_command
from promo_filter.keywords import KeywordStore


def test_commands(tmp_path):
    store = KeywordStore(tmp_path / "keywords.txt")
    assert handle_command(store, "/list") == "lista vazia"
    assert handle_command(store, "/add@MeuBot ssd") == "✅ adicionado: ssd"
    assert handle_command(store, "/add ssd") == "já existe ou é inválido: ssd"
    assert handle_command(store, "/add iphone -capinha") == "✅ adicionado: iphone -capinha"
    assert handle_command(store, "/list") == "• ssd\n• iphone -capinha"
    assert handle_command(store, "/del nada") == "não encontrado: nada"
    assert handle_command(store, "/del SSD") == "🗑 removido: SSD"
    assert handle_command(store, "/add") == "uso: /add <termo> [-exclusão]"
    assert handle_command(store, "oi") is None
    assert handle_command(store, "/start") is None


def test_multiline_add_is_rejected(tmp_path):
    store = KeywordStore(tmp_path / "keywords.txt")
    assert handle_command(store, "/add ssd\nmonitor") == "um termo por /add"
    assert store.entries() == []
