import os

from promo_filter.keywords import KeywordStore


def test_missing_file_is_created_empty(tmp_path):
    path = tmp_path / "keywords.txt"
    store = KeywordStore(path)
    assert path.exists()
    assert store.entries() == []


def test_add_rejects_duplicates_and_invalid_lines(tmp_path):
    store = KeywordStore(tmp_path / "keywords.txt")
    assert store.add("Air Fryer") is True
    assert store.add("air fryer") is False
    assert store.add("-x") is False
    assert store.entries() == ["Air Fryer"]


def test_remove_keeps_comments(tmp_path):
    path = tmp_path / "keywords.txt"
    path.write_text("# nota\nair fryer\nssd\n", encoding="utf-8")
    store = KeywordStore(path)
    assert store.remove("AIR FRYER") is True
    assert store.remove("nada") is False
    assert path.read_text(encoding="utf-8") == "# nota\nssd\n"


def test_rules_reload_after_external_edit(tmp_path):
    path = tmp_path / "keywords.txt"
    path.write_text("ssd\n", encoding="utf-8")
    store = KeywordStore(path)
    assert [r.term for r in store.rules()] == ["ssd"]
    path.write_text("monitor\n", encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    assert [r.term for r in store.rules()] == ["monitor"]


def test_deleted_file_is_recreated(tmp_path):
    path = tmp_path / "keywords.txt"
    store = KeywordStore(path)
    path.unlink()
    assert store.rules() == []
    assert store.entries() == []
    assert path.exists()
